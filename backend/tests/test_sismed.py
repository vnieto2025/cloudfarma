""" Fase 4, bloque 4 (F4-01): reporte SISMED (11-12) y precio máximo regulado (RN-PRM-09) """
import uuid
from datetime import date, timedelta
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from conftest import post
from Config.db import admin_engine
from Utils.tools import fecha_local
from Class.Sismed import formato_numero, nit_valido
from test_caja import caja, datos, error, codigo, post_idem, venta  # noqa: F401 (fixture compartida)
from test_caja_formulas import pago

HOY = fecha_local()
MES_PASADO = (HOY.replace(day=1) - timedelta(days=1)).replace(day=15)


def st(r):
    return r.status_code


@pytest.fixture(scope="module")
def sm(caja):
    c = caja
    client, regente = c["client"], c["regente"]
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {x["grupo"]: x["id"] for x in opciones["categorias"]}
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}

    def producto(nombre, cum, presentaciones, **extra):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {uuid.uuid4().hex[:5]}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta",
            "registro_invima": "INVIMA SIS", "principios": [{"nombre": nombre.split()[0], "valor": 5, "unidad": "mg"}], "cum": cum,
            "unidad_minima": "tableta", "presentaciones": presentaciones, **extra}, token=regente))

    con_cum = producto("Cetirizina sismed", "19931111-1", [
        {"nombre": "Caja x30", "factor": 30, "precio": 15000, "es_compra": True, "cerrada": True, "cum_reporte": True},
        {"nombre": "Tableta", "factor": 1, "precio": 600}], fraccionable=True)
    sin_cum = producto("Naproxeno sismed", None, [{"nombre": "Caja x10", "factor": 10, "precio": 8000, "es_compra": True}])
    regulado = producto("Losartán sismed", "19932222-1", [{"nombre": "Caja x30", "factor": 30, "precio": 20000, "precio_maximo": 22000,
                                                          "es_compra": True}])
    carga = {"lineas": [{"producto_id": p["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": f"SM-{i}", "vence_en": str(HOY + timedelta(days=300)),
                         "cantidad": 300, "costo": 100} for i, p in enumerate((con_cum, sin_cum, regulado))]}
    datos(post_idem(client, "/inventario/carga_inicial", carga, regente))
    if not datos(post(client, "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(client, "/turno/abrir", {"base": 0}, c["cajero"]))
    pres = lambda p, n: next(x["id"] for x in p["presentaciones"] if x["nombre"] == n)  # noqa: E731

    def vender(lineas):
        cot = datos(post(client, "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
        return datos(post_idem(client, "/venta/finalizar", venta(c, lineas, pago(c, cot["total"])), c["cajero"]))

    # Ventas del mes pasado: 3 tabletas sueltas (0,1 cajas), una caja del producto sin CUM y una del regulado
    hechas = [vender([{"presentacion_id": pres(con_cum, "Tableta"), "cantidad": 3}]),
              vender([{"presentacion_id": pres(sin_cum, "Caja x10"), "cantidad": 1}]),
              vender([{"presentacion_id": pres(regulado, "Caja x30"), "cantidad": 1}])]
    with admin_engine.begin() as cx:
        cx.execute(text("UPDATE venta SET finalizada_en = CAST(:f AS timestamptz) WHERE id = ANY(CAST(:ids AS uuid[]))"),
                   {"f": f"{MES_PASADO} 12:00-05", "ids": [h["venta_id"] for h in hechas]})
    return {**c, "con_cum": con_cum, "sin_cum": sin_cum, "regulado": regulado, "ventas": hechas, "pres": pres,
            "lista": next(x["id"] for x in opciones["listas"] if not x["defecto"]) if any(not x["defecto"] for x in opciones["listas"]) else None}


def resumen(c, token=None):
    return datos(post(c["client"], "/sismed/resumen", {"desde": str(MES_PASADO)}, token=token or c["regente"]))


def previa(c, tipo="ventas"):
    return datos(post(c["client"], "/sismed/vista_previa", {"desde": str(MES_PASADO), "tipo": tipo}, token=c["regente"]))


def fila_de(p, cum):
    return next((ln.split(",") for ln in p["lineas"][1:] if f",{cum}," in f",{ln},"), None)


def test_utilidades():
    assert formato_numero(0.1, 2) == "0.10" and formato_numero(1, 0) == "1"
    assert nit_valido("830512778", 7) and not nit_valido("222222222", 0) and not nit_valido("830512778", None)


def test_fraccion_se_convierte_a_la_presentacion_del_cum(sm):
    c = sm
    p = previa(c)
    assert p["columnas"][:3] == ["NIT", "Periodo", "CUM"]
    fila = fila_de(p, "19931111-1")
    assert fila and fila[5] == "0.10" and fila[6] == "1800"
    # Precio por caja: 1.800 / 0,1 = 18.000
    assert fila[7] == "18000.00" and fila[0] == "900123456" and fila[1] == MES_PASADO.strftime("%Y%m")


def test_validaciones_sin_cum_y_permisos(sm):
    c = sm
    r = resumen(c)
    validaciones = {v["clave"]: v for v in r["validaciones"]}
    assert any(f["producto_id"] == c["sin_cum"]["id"] for f in validaciones["sin_cum"]["filas"])
    assert validaciones["sin_cum"]["estado"] == "corregir" and r["indicadores"]["observaciones"] >= 1
    assert r["periodo"]["terminado"] and r["indicadores"]["ventas"] >= 3
    # Sin CUM no entra al archivo
    assert "Naproxeno sismed" not in "".join(previa(c)["lineas"])
    assert st(post(c["client"], "/sismed/resumen", {}, token=c["cajero"])) == 403


def test_documento_excluido_no_entra_y_guarda_su_motivo(sm):
    c = sm
    venta_id = c["ventas"][0]["venta_id"]
    cuerpo = {"documento_tipo": "venta", "documento_id": venta_id, "motivo": "Venta de prueba"}
    assert st(post(c["client"], "/sismed/excluir", {**cuerpo, "motivo": "no"}, token=c["regente"])) == 400
    assert st(post(c["client"], "/sismed/excluir", cuerpo, token=c["regente"])) == 200
    assert st(post(c["client"], "/sismed/excluir", cuerpo, token=c["regente"])) == 409
    assert fila_de(previa(c), "19931111-1") is None
    docs = datos(post(c["client"], "/sismed/documentos", {"desde": str(MES_PASADO), "solo_excluidos": True}, token=c["regente"]))
    excluido = next(d for d in docs["documentos"] if d["documento_id"] == venta_id)
    assert excluido["exclusion"]["motivo"] == "Venta de prueba"
    assert any(v["clave"] == "excluidas" and v["registros"] >= 1 for v in resumen(c)["validaciones"])
    # Se vuelve a incluir (otra fila: la exclusión no se borra)
    assert st(post(c["client"], "/sismed/excluir", {**cuerpo, "accion": "incluir", "motivo": "Era una venta real"}, token=c["regente"])) == 200
    assert fila_de(previa(c), "19931111-1") is not None
    with admin_engine.begin() as cx:
        assert cx.execute(text("SELECT count(*) FROM sismed_exclusion WHERE documento_id = :i"), {"i": venta_id}).scalar() == 2


def test_precio_sobre_el_maximo_regulado(sm):
    c = sm
    caja30 = c["pres"](c["regulado"], "Caja x30")
    # En la lista de precios
    if c["lista"]:
        r = post(c["client"], "/catalogo/precios", {"producto_id": c["regulado"]["id"], "precios": [
            {"presentacion_id": caja30, "precio": 20000, "listas": {c["lista"]: 23000}}]}, token=c["regente"])
        assert st(r) == 409 and codigo(r) == "precio_sobre_maximo"
    # El precio base
    r = post(c["client"], "/catalogo/precios", {"producto_id": c["regulado"]["id"], "precios": [{"presentacion_id": caja30, "precio": 22500}]},
             token=c["regente"])
    assert st(r) == 409 and "máximo regulado" in r.json()["message"]
    # En la caja: un precio manual por encima no se cobra
    r = post(c["client"], "/venta/cotizar", {"lineas": [{"presentacion_id": caja30, "cantidad": 1, "precio_manual": 23000}]}, token=c["cajero"])
    assert st(r) == 409 and codigo(r) == "precio_sobre_maximo"
    # Hasta el máximo sí
    assert st(post(c["client"], "/catalogo/precios", {"producto_id": c["regulado"]["id"], "precios": [{"presentacion_id": caja30, "precio": 22000}]},
                   token=c["regente"])) == 200
    # Una venta ya registrada por encima (sin conexión) queda en las validaciones
    with admin_engine.begin() as cx:
        cx.execute(text("ALTER TABLE venta_linea DISABLE TRIGGER USER"))
        try:
            cx.execute(text("UPDATE venta_linea SET precio_unitario = 25000 WHERE venta_id = :v"), {"v": c["ventas"][2]["venta_id"]})
        finally:
            cx.execute(text("ALTER TABLE venta_linea ENABLE TRIGGER USER"))
    validaciones = {v["clave"]: v for v in resumen(c)["validaciones"]}
    assert any(f["producto_id"] == c["regulado"]["id"] and f["maximo"] == 22000 for f in validaciones["sobre_maximo"]["filas"])


def test_generar_archivos_con_la_misma_huella(sm):
    c = sm
    # El periodo en curso no se genera
    r = post_idem(c["client"], "/sismed/generar", {"desde": str(HOY.replace(day=1))}, c["regente"])
    assert st(r) == 409 and codigo(r) == "periodo_abierto"
    # Con observaciones pide confirmar
    r = post_idem(c["client"], "/sismed/generar", {"desde": str(MES_PASADO)}, c["regente"])
    assert st(r) == 409 and codigo(r) == "hay_observaciones"
    primero = datos(post_idem(c["client"], "/sismed/generar", {"desde": str(MES_PASADO), "con_observaciones": True}, c["regente"]))
    segundo = datos(post_idem(c["client"], "/sismed/generar", {"desde": str(MES_PASADO), "con_observaciones": True}, c["regente"]))
    assert {a["tipo"] for a in primero} == {"ventas", "compras"}
    assert [a["huella"] for a in primero] == [a["huella"] for a in segundo] and primero[0]["id"] != segundo[0]["id"]
    # Lo descargado es lo de la vista previa
    ventas = next(a for a in primero if a["tipo"] == "ventas")
    r = post(c["client"], "/sismed/descargar", {"archivo_id": ventas["id"]}, token=c["regente"])
    assert r.status_code == 200 and r.content.decode("utf-8").splitlines() == previa(c)["lineas"]
    assert ventas["nombre"] == f"SISMED_ventas_900123456_{MES_PASADO:%Y%m}.csv"
    estado = {a["tipo"]: a for a in resumen(c)["archivos"]}
    assert estado["ventas"]["estado"] == "generado" and resumen(c)["historial"][0]["usuario"]
    # Solo inserción
    with admin_engine.connect() as cx:
        with pytest.raises(DBAPIError):
            cx.execute(text("UPDATE sismed_archivo SET registros = 0 WHERE id = :i"), {"i": ventas["id"]})
        cx.rollback()


def test_plantilla_cambia_el_formato(sm):
    c = sm
    actual = datos(post(c["client"], "/empresa/get", token=c["admin"]))
    plantilla = next(p["valor"] for p in actual["parametros"] if p["clave"] == "sismed_plantilla")
    r = post(c["client"], "/empresa/guardar_parametro", {"clave": "sismed_plantilla", "valor": {**plantilla, "columnas_ventas": ["producto"]}},
             token=c["admin"])
    assert st(r) == 400 and "CUM" in r.json()["message"]
    datos(post(c["client"], "/empresa/guardar_parametro", {"clave": "sismed_plantilla", "valor": {**plantilla, "separador": "|", "decimales": 3}},
               token=c["admin"]))
    try:
        p = previa(c)
        assert p["separador"] == "|" and any("|19931111-1|" in ln and "|0.100|" in ln for ln in p["lineas"])
    finally:
        datos(post(c["client"], "/empresa/guardar_parametro", {"clave": "sismed_plantilla", "valor": plantilla}, token=c["admin"]))


def test_cum_en_el_producto(sm):
    c = sm
    ficha = datos(post(c["client"], "/producto/get", {"producto_id": c["con_cum"]["id"]}, token=c["regente"]))
    assert ficha["cum"] == "19931111-1" and ficha["cum_presentacion_id"] == c["pres"](c["con_cum"], "Caja x30")
    r = post(c["client"], "/producto/save", {"nombre": f"Mal CUM {uuid.uuid4().hex[:4]}", "categoria_id": ficha["categoria_id"],
                                             "forma_farmaceutica": "tableta", "registro_invima": "INVIMA X", "cum": "abc",
                                             "principios": [{"nombre": "Cetirizina", "valor": 5, "unidad": "mg"}],
                                             "presentaciones": [{"nombre": "Caja", "factor": 10, "precio": 1000}]}, token=c["regente"])
    assert st(r) == 400 and "expediente" in r.json()["message"]
