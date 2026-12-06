""" Fase 2 · bloque 1: turnos, precios, venta en una transacción, documento por modo y comprobante (F2-00, F2-01) """
import uuid
from datetime import timedelta
import pytest
from hypothesis import given, strategies as st
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils.facturacion import elegir_tipo_documento, Modo, TipoDocumento, LEYENDA_BASICO
from Utils.precios import bruto_de, impuesto_de, calcular_linea

HOY = fecha_local()
UVT, TOPE = 52374, 5


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def error(r, status=400):
    assert r.status_code == status, r.text
    cuerpo = r.json()
    return cuerpo.get("message") or cuerpo.get("detail", {}).get("mensaje")


def codigo(r):
    cuerpo = r.json()
    return (cuerpo.get("detail") or {}).get("codigo") or (cuerpo.get("data") or {}).get("codigo")


def post_idem(client, path, body, token, key=None, autorizacion=None):
    headers = {"accept": "application/json", "Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid.uuid4().hex}
    if autorizacion:
        headers["X-Autorizacion"] = autorizacion
    return client.post(path, json=body, headers=headers)


def autorizar(client, token, permiso, entidad=None, entidad_id=None):
    return datos(post(client, "/autorizacion/crear", {"permiso": permiso, "motivo": "Prueba de caja", "correo": "regente@lasalud.demo",
                                                      "clave": "farmacia2026", "entidad": entidad, "entidad_id": entidad_id}, token=token))["autorizacion"]


# ---------- Reglas puras ----------

def test_tipo_de_documento_en_el_tope():
    tope = UVT * TOPE
    casos = [(Modo.BASICO, tope + 1, True, TipoDocumento.COMPROBANTE_INTERNO),
             (Modo.POS_ELECTRONICO, tope - 1, False, TipoDocumento.TIQUETE_POS),
             (Modo.POS_ELECTRONICO, tope, False, TipoDocumento.TIQUETE_POS),
             (Modo.POS_ELECTRONICO, tope + 1, False, TipoDocumento.FACTURA),
             (Modo.POS_ELECTRONICO, tope - 1, True, TipoDocumento.FACTURA),
             (Modo.FACTURA_ELECTRONICA, 1, False, TipoDocumento.FACTURA)]
    for modo, total, pide, esperado in casos:
        assert elegir_tipo_documento(modo, total, UVT, TOPE, pide) is esperado, (modo, total, pide)


@given(modo=st.sampled_from(list(Modo)), total=st.integers(0, 10_000_000), uvt=st.integers(1, 200_000), tope=st.integers(1, 20),
       pide=st.booleans())
def test_tipo_de_documento_propiedades(modo, total, uvt, tope, pide):
    tipo = elegir_tipo_documento(modo, total, uvt, tope, pide)
    if modo is Modo.BASICO:
        assert tipo is TipoDocumento.COMPROBANTE_INTERNO  # Básico nunca emite documentos DIAN
    elif modo is Modo.FACTURA_ELECTRONICA:
        assert tipo is TipoDocumento.FACTURA
    else:
        assert tipo is (TipoDocumento.FACTURA if pide or total > uvt * tope else TipoDocumento.TIQUETE_POS)


def test_cantidades_mixtas_e_impuestos():
    opciones = [(50, 12500), (10, 2800), (1, 300)]
    # 15 tabletas: optimizar = 1 blíster + 5 unidades; todo a unidad = 15 × 300
    assert bruto_de(15, 1, 300, opciones, "optimizar") == 2800 + 5 * 300
    assert bruto_de(15, 1, 300, opciones, "unidad") == 4500
    # 60 tabletas = 1 caja + 1 blíster; nunca "caja y media a precio de caja"
    assert bruto_de(60, 1, 300, opciones, "optimizar") == 12500 + 2800
    assert bruto_de(50, 10, 2800, opciones, "optimizar") == 12500  # 5 blísteres = 1 caja
    # Si optimizar saliera más caro, se cobra la línea tal cual
    assert bruto_de(2, 1, 300, [(2, 900), (1, 300)], "optimizar") == 600
    # IVA 19 % incluido en $38.500: se extrae; sin incluir: se suma
    assert impuesto_de(38500, 1900, True) == (6147, 38500)
    assert impuesto_de(10000, 1900, False) == (1900, 11900)
    linea = calcular_linea(2, 1, 38500, [], "unidad", {"tipo": "porcentaje", "valor": 10}, 1900, True)
    assert (linea["bruto"], linea["descuento"], linea["total"]) == (77000, 7700, 69300)


# ---------- Caja en el servidor ----------

@pytest.fixture(scope="module")
def caja():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    admin = token_de(client, "admin@lasalud.demo")
    regente = token_de(client, "regente@lasalud.demo")
    cajero = token_de(client, "cajero@lasalud.demo")
    sedes = datos(post(client, "/sede/list", token=admin))
    caja_id = sedes[0]["cajas"][0]["id"]
    creada = datos(post(client, "/terminal/create", {"nombre": f"Caja pruebas {uuid.uuid4().hex[:4]}", "tipo": "pc", "caja_id": caja_id}, token=admin))
    terminal = datos(post(client, "/terminal/emparejar", {"codigo": creada["codigo"]}, token=admin))
    for token in (cajero, regente):
        datos(post(client, "/terminal/verificar", {"terminal_id": terminal["terminal_id"], "token": terminal["token"]}, token=token))

    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {c["grupo"]: c["id"] for c in opciones["categorias"]}
    impuestos = {i["nombre"]: i["id"] for i in opciones["impuestos"]}
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}

    def producto(nombre, presentaciones, impuesto="Excluido", **extra):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {uuid.uuid4().hex[:5]}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta",
            "registro_invima": "INVIMA CAJA", "impuesto_id": impuestos[impuesto], "presentaciones": presentaciones, **extra}, token=regente))

    ibu = producto("Ibuprofeno caja", [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True, "es_compra": True},
                                       {"nombre": "Blíster x10", "factor": 10, "precio": 2800}, {"nombre": "Unidad", "factor": 1, "precio": 300}],
                   fraccionable=True, unidad_minima="tableta", principios=[{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}])
    solar = producto("Protector caja", [{"nombre": "Tubo", "factor": 1, "precio": 38500, "es_compra": True}], impuesto="IVA 19 %",
                     forma_farmaceutica=None, registro_invima=None, categoria_id=categorias["cuidado_personal"])
    caja50 = next(p for p in ibu["presentaciones"] if p["factor"] == 50)
    carga = {"lineas": [
        {"producto_id": ibu["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": "CJ-A", "vence_en": str(HOY + timedelta(days=100)),
         "cajas": 2, "sueltas": 10, "costo": 9000, "costo_presentacion_id": caja50["id"]},
        {"producto_id": ibu["id"], "ubicacion_id": ubicaciones["BOD"]["id"], "lote": "CJ-B", "vence_en": str(HOY + timedelta(days=400)),
         "cajas": 4, "sueltas": 0, "costo": 9000, "costo_presentacion_id": caja50["id"]},
        {"producto_id": solar["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": "PS-1", "vence_en": str(HOY + timedelta(days=500)),
         "cantidad": 30, "costo": 26000}]}
    datos(post_idem(client, "/inventario/carga_inicial", carga, regente))
    metodos = {m["nombre"]: m["id"] for m in datos(post(client, "/metodo_pago/list", token=cajero))}
    pres = {p["nombre"]: p["id"] for p in ibu["presentaciones"]}
    return {"client": client, "admin": admin, "regente": regente, "cajero": cajero, "caja_id": caja_id, "ibu": ibu, "solar": solar,
            "pres": pres, "tubo": solar["presentaciones"][0]["id"], "metodos": metodos}


def total_unidades(c, producto_id):
    filas = datos(post(c["client"], "/inventario/existencias", {"producto_id": producto_id}, token=c["regente"]))["existencias"]
    return sum(f["unidades"] for f in filas)


def venta(c, lineas, pagos, **extra):
    return {"venta_id": str(uuid.uuid4()), "lineas": lineas, "pagos": pagos, **extra}


def test_sin_turno_no_se_cobra_y_abrir_con_otra_base_pide_supervisor(caja):
    c = caja
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}],
                                                         [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300}]), c["cajero"])
    assert r.status_code == 409 and codigo(r) == "sin_turno"
    # Sin terminal verificada no se abre turno
    otro = token_de(c["client"], "bodega@lasalud.demo")
    assert post(c["client"], "/turno/abrir", {"base": 0}, token=otro).status_code == 403
    # La caja tiene base 0: abrir con $200.000 es editar la base (supervisor)
    r = post(c["client"], "/turno/abrir", {"base": 200000}, token=c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    token_aut = autorizar(c["client"], c["cajero"], "caja.editar_base", "turno")
    r = c["client"].post("/turno/abrir", json={"base": 200000}, headers={"accept": "application/json", "Authorization": f"Bearer {c['cajero']}",
                                                                         "X-Autorizacion": token_aut})
    turno = datos(r)
    assert turno["estado"] == "abierto" and turno["base"] == 200000
    efectivo = next(m for m in turno["metodos"] if m["nombre"] == "Efectivo")
    assert efectivo["esperado"] == 200000
    assert "abierto" in error(post(c["client"], "/turno/abrir", {"base": 0}, token=c["cajero"]), 409)
    # El regente no puede abrir otro turno en la misma caja
    assert "turno abierto de" in error(post(c["client"], "/turno/abrir", {"base": 0}, token=c["regente"]), 409)


def test_venta_completa_en_modo_basico(caja):
    c = caja
    antes = total_unidades(c, c["ibu"]["id"])
    cotizada = datos(post(c["client"], "/venta/cotizar", {"lineas": [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 15},
                                                                       {"presentacion_id": c["tubo"], "cantidad": 1}]}, token=c["cajero"]))
    assert cotizada["total"] == 2800 + 1500 + 38500 and cotizada["impuestos"] == 6147
    assert cotizada["documento"]["tipo"] == "comprobante_interno" and cotizada["documento"]["puede_pedir_factura"] is False

    cuerpo = venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 15}, {"presentacion_id": c["tubo"], "cantidad": 1}],
                   [{"metodo_pago_id": c["metodos"]["Nequi"], "valor": 20000, "referencia": "1234"},
                    {"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 50000}], total_esperado=42800,
                   comprobante={"canal": "qr"})
    # Sin Idempotency-Key no se registra
    assert post(c["client"], "/venta/finalizar", cuerpo, token=c["cajero"]).status_code == 428
    key = uuid.uuid4().hex
    hecha = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"], key))
    assert hecha["total"] == 42800 and hecha["cambio"] == 50000 - 22800 and hecha["abrir_cajon"] is True
    assert hecha["documento"]["tipo"] == "comprobante_interno" and hecha["documento"]["estado"] == "emitido"
    assert hecha["documento"]["numero"].startswith("CV-01-")
    # Reintento con la misma llave: misma respuesta, nada se duplica
    assert datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"], key)) == hecha
    assert total_unidades(c, c["ibu"]["id"]) == antes - 15
    # Las 15 sueltas salen de la caja abierta del lote que vence primero (10 sueltas) y abren una caja del mismo lote
    with admin_engine.begin() as con:
        salidas = con.execute(text("SELECT l.numero, -m.unidades FROM movimiento_inventario m JOIN lote l ON l.id = m.lote_id "
                                   "WHERE m.documento_id = :v AND m.producto_id = :p"), {"v": hecha["venta_id"], "p": c["ibu"]["id"]}).all()
        assert [tuple(s) for s in salidas] == [("CJ-A", 15)]
        pagos = con.execute(text("SELECT tipo, valor FROM movimiento_caja WHERE venta_id = :v ORDER BY valor"), {"v": hecha["venta_id"]}).all()
        assert [tuple(p) for p in pagos] == [("venta", 20000), ("venta", 22800)]
        assert con.execute(text("SELECT count(*) FROM venta_linea_lote vll JOIN venta_linea vl ON vl.id = vll.venta_linea_id "
                                "WHERE vl.venta_id = :v"), {"v": hecha["venta_id"]}).scalar() == 2

    # Comprobante: impreso (Ctrl+R) y público por el token, sin sesión
    reimpreso = datos(post(c["client"], "/venta/ultima", token=c["cajero"]))
    assert reimpreso["venta_id"] == hecha["venta_id"]
    texto = reimpreso["texto"]
    assert "Comprobante de venta" in texto and "Lote CJ-A" in texto
    # En Básico la palabra "factura" solo aparece en la leyenda que la niega (F2-00 §3.1 y §14.3)
    assert LEYENDA_BASICO in reimpreso["leyendas"]
    sin_leyenda = " ".join(texto.split()).replace(LEYENDA_BASICO, "")
    assert "factura" not in sin_leyenda.lower()
    publico = c["client"].post("/comprobante/ver", json={"token": hecha["token"]}, headers={"accept": "application/json"})
    pub = datos(publico)
    assert pub["total"] == 42800 and "cajero" not in pub and all("referencia" not in p for p in pub["pagos"])
    assert "factura" not in str({k: v for k, v in pub.items() if k not in ("leyendas", "texto")}).lower()
    assert error(c["client"].post("/comprobante/ver", json={"token": "x" * 24}, headers={"accept": "application/json"}), 404)


def test_validaciones_del_cobro(caja):
    c = caja
    unidad = [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}]
    efectivo, nequi = c["metodos"]["Efectivo"], c["metodos"]["Nequi"]
    # Falta dinero
    r = post_idem(c["client"], "/venta/finalizar", venta(c, unidad, [{"metodo_pago_id": efectivo, "valor": 500}]), c["cajero"])
    assert r.status_code == 400 and "Falta $100" in r.json()["message"]
    # Un pago electrónico nunca excede lo que falta
    assert "electrónico" in error(post_idem(c["client"], "/venta/finalizar", venta(c, unidad, [{"metodo_pago_id": nequi, "valor": 1000}]), c["cajero"]))
    # Los precios cambiaron: no se cobra distinto de lo mostrado
    r = post_idem(c["client"], "/venta/finalizar", venta(c, unidad, [{"metodo_pago_id": efectivo, "valor": 600}], total_esperado=500), c["cajero"])
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "precios_cambiaron" and r.json()["data"]["total"] == 600
    # Descuento por encima del umbral (10 %): supervisor
    con_descuento = [{"presentacion_id": c["tubo"], "cantidad": 1, "descuento": {"tipo": "porcentaje", "valor": 15}}]
    cuerpo = venta(c, con_descuento, [{"metodo_pago_id": efectivo, "valor": 40000}])
    r = post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    token_aut = autorizar(c["client"], c["cajero"], "caja.descuento_manual", "venta", cuerpo["venta_id"])
    hecha = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"], autorizacion=token_aut))
    assert hecha["total"] == 38500 - 5775 and hecha["cambio"] == 40000 - 32725
    # Existencia insuficiente: dice qué línea y no cobra nada
    antes = total_unidades(c, c["solar"]["id"])
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1},
                                                             {"presentacion_id": c["tubo"], "cantidad": 500}],
                                                         [{"metodo_pago_id": efectivo, "valor": 20_000_000}]), c["cajero"])
    assert r.status_code == 409 and r.json()["message"].startswith("Línea 2:") and r.json()["data"]["linea"] == 2
    assert total_unidades(c, c["solar"]["id"]) == antes


def test_caja_completa_y_lote_elegido(caja):
    c = caja
    with admin_engine.begin() as con:
        lote_b = con.execute(text("SELECT id FROM lote WHERE numero = 'CJ-B' AND producto_id = :p"), {"p": c["ibu"]["id"]}).scalar()
    cuerpo = venta(c, [{"presentacion_id": c["pres"]["Caja x50"], "cantidad": 1, "lote_id": str(lote_b)}],
                   [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 12500}])
    hecha = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"]))
    assert hecha["cambio"] == 0
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT l.numero, m.unidades, m.delta_caja_abierta FROM movimiento_inventario m JOIN lote l ON l.id = m.lote_id "
                                 "WHERE m.documento_id = :v"), {"v": hecha["venta_id"]}).all()
    # El lote elegido manda y la caja completa sale de las cerradas (no toca sueltas)
    assert [tuple(f) for f in filas] == [("CJ-B", -50, 0)]


def test_movimientos_de_efectivo(caja):
    c = caja
    efectivo_antes = next(m for m in datos(post(c["client"], "/turno/resumen", token=c["cajero"]))["metodos"] if m["nombre"] == "Efectivo")["esperado"]
    datos(post(c["client"], "/turno/movimiento", {"tipo": "retiro", "valor": 100000, "motivo": "Consignación al banco"}, token=c["cajero"]))
    datos(post(c["client"], "/turno/movimiento", {"tipo": "ingreso", "valor": 5000, "motivo": "Sencillo"}, token=c["cajero"]))
    assert "más efectivo" in error(post(c["client"], "/turno/movimiento", {"tipo": "retiro", "valor": 10_000_000, "motivo": "Todo"}, token=c["cajero"]))
    r = post(c["client"], "/turno/movimiento", {"tipo": "apertura_cajon", "motivo": "Revisar billete"}, token=c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    resumen = datos(post(c["client"], "/turno/resumen", token=c["cajero"]))
    efectivo = next(m for m in resumen["metodos"] if m["nombre"] == "Efectivo")
    assert efectivo["esperado"] == efectivo_antes - 95000 and efectivo["retiros"] == 100000 and efectivo["ingresos"] == 5000


def test_ventas_abiertas_en_espera(caja):
    c = caja
    vid = str(uuid.uuid4())
    carrito = {"lineas": [{"presentacion_id": c["tubo"], "cantidad": 1}], "total": 38500}
    datos(post(c["client"], "/venta/guardar_abierta", {"venta_id": vid, "estado": "en_espera", "nombre": "Señora de azul", "carrito": carrito},
               token=c["cajero"]))
    lista = datos(post(c["client"], "/venta/abiertas", {"estado": "en_espera"}, token=c["cajero"]))
    assert any(v["id"] == vid and v["nombre"] == "Señora de azul" and v["items"] == 1 for v in lista)
    # Con ventas abiertas no se cierra el turno
    r = post(c["client"], "/turno/cerrar", {"conteos": []}, token=c["cajero"])
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "ventas_abiertas"
    retomada = datos(post(c["client"], "/venta/retomar", {"venta_id": vid}, token=c["cajero"]))
    assert retomada["carrito"]["total"] == 38500
    # Se finaliza la misma venta (pasa de borrador a finalizada)
    hecha = datos(post_idem(c["client"], "/venta/finalizar", venta(c, carrito["lineas"], [{"metodo_pago_id": c["metodos"]["Daviplata"], "valor": 38500}],
                                                                   venta_id=vid), c["cajero"]))
    assert hecha["venta_id"] == vid
    assert "ya no está abierta" in error(post(c["client"], "/venta/descartar", {"venta_id": vid}, token=c["cajero"]), 409)
    otra = str(uuid.uuid4())
    datos(post(c["client"], "/venta/guardar_abierta", {"venta_id": otra, "estado": "en_espera", "carrito": carrito}, token=c["cajero"]))
    datos(post(c["client"], "/venta/descartar", {"venta_id": otra, "motivo": "Se fue"}, token=c["cajero"]))
    assert all(v["id"] != otra for v in datos(post(c["client"], "/venta/abiertas", token=c["cajero"])))


def huella_venta(con, venta_id):
    inventario = con.execute(text("SELECT l.numero, u.codigo, m.tipo, m.unidades, m.delta_caja_abierta FROM movimiento_inventario m "
                                  "JOIN lote l ON l.id = m.lote_id JOIN ubicacion u ON u.id = m.ubicacion_id WHERE m.documento_id = :v "
                                  "ORDER BY l.numero, u.codigo"), {"v": venta_id}).all()
    dinero = con.execute(text("SELECT mp.nombre, mc.tipo, mc.valor FROM movimiento_caja mc JOIN metodo_pago mp ON mp.id = mc.metodo_pago_id "
                              "WHERE mc.venta_id = :v ORDER BY mp.nombre"), {"v": venta_id}).all()
    return [tuple(f) for f in inventario], [tuple(f) for f in dinero]


def test_mismos_efectos_en_los_tres_modos(caja):
    """ F2-00 §14.1: la misma venta (cajas abiertas, FEFO, pago mixto) mueve lo mismo en inventario y caja en los 3 modos """
    c = caja
    with admin_engine.begin() as con:
        empresa_id = con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()
    resultados = {}
    try:
        for modo, conector in [("basico", None), ("pos_electronico", "simulado"), ("factura_electronica", "simulado")]:
            with admin_engine.begin() as con:
                con.execute(text("UPDATE config_facturacion SET modo = :m, conector = :c WHERE empresa_id = :e"), {"m": modo, "c": conector, "e": empresa_id})
            # Se repone lo que sale para que las tres ventas encuentren la misma existencia
            cuerpo = venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 3}, {"presentacion_id": c["pres"]["Blíster x10"], "cantidad": 1}],
                           [{"metodo_pago_id": c["metodos"]["Nequi"], "valor": 1000}, {"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 5000}])
            hecha = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"]))
            with admin_engine.begin() as con:
                inventario, dinero = huella_venta(con, hecha["venta_id"])
                doc = con.execute(text("SELECT tipo, estado, numero FROM documento_venta WHERE venta_id = :v"), {"v": hecha["venta_id"]}).first()
            resultados[modo] = (inventario, dinero, tuple(doc))
            # Devuelve las unidades al mismo lote con un ajuste positivo para repetir la venta en igualdad de condiciones
            for numero, codigo_ubic, _, unidades, _ in inventario:
                with admin_engine.begin() as con:
                    lote_id, ubicacion_id = con.execute(text("SELECT l.id, u.id FROM lote l, ubicacion u WHERE l.numero = :n AND l.producto_id = :p "
                                                             "AND u.codigo = :u"), {"n": numero, "p": c["ibu"]["id"], "u": codigo_ubic}).first()
                datos(post_idem(c["client"], "/inventario/ajuste", {"motivo_codigo": "encontrado", "observacion": "Reponer prueba de modos",
                                                                    "lineas": [{"producto_id": c["ibu"]["id"], "lote_id": str(lote_id), "sentido": "+",
                                                                                "ubicacion_id": str(ubicacion_id), "sueltas": -unidades}]}, c["regente"]))
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE config_facturacion SET modo = 'basico', conector = NULL WHERE empresa_id = :e"), {"e": empresa_id})
    b, p, f = resultados["basico"], resultados["pos_electronico"], resultados["factura_electronica"]
    assert b[0] == p[0] == f[0] and b[1] == p[1] == f[1]
    assert b[0] and b[1] == [("Efectivo", "venta", 2700), ("Nequi", "venta", 1000)]  # 3 u + 1 blíster = $3.700
    assert b[2][:2] == ("comprobante_interno", "emitido") and b[2][2] is not None
    assert p[2] == ("tiquete_pos", "pendiente", None) and f[2] == ("factura", "pendiente", None)


def test_cerrar_turno_con_arqueo(caja):
    c = caja
    resumen = datos(post(c["client"], "/turno/resumen", token=c["cajero"]))
    esperado = {m["nombre"]: m["esperado"] for m in resumen["metodos"]}
    ids = {m["nombre"]: m["metodo_pago_id"] for m in resumen["metodos"]}
    conteos = [{"metodo_pago_id": ids[n], "contado": v} for n, v in esperado.items() if v]
    # Falta contar un método con dinero
    assert "Falta el conteo" in error(post(c["client"], "/turno/cerrar", {"conteos": conteos[1:]}, token=c["cajero"]))
    # Faltante de $20.000 en efectivo (umbral $5.000): nota y supervisor
    con_faltante = [{**x, "contado": x["contado"] - 20000} if x["metodo_pago_id"] == ids["Efectivo"] else x for x in conteos]
    r = post(c["client"], "/turno/cerrar", {"conteos": con_faltante}, token=c["cajero"])
    assert r.status_code == 400 and r.json()["data"]["codigo"] == "nota_requerida"
    r = post(c["client"], "/turno/cerrar", {"conteos": con_faltante, "nota": "Faltó un billete"}, token=c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    # Cuadra exacto: se cierra sin supervisor; el billetero debe sumar lo contado
    efectivo = esperado["Efectivo"]
    malos = [{**x, "billetes": {"50000": 1}} if x["metodo_pago_id"] == ids["Efectivo"] else x for x in conteos]
    assert "billetes" in error(post(c["client"], "/turno/cerrar", {"conteos": malos}, token=c["cajero"]))
    cerrado = datos(post(c["client"], "/turno/cerrar", {"conteos": conteos}, token=c["cajero"]))
    assert cerrado["estado"] == "cerrado" and all(m["diferencia"] in (0, None) for m in cerrado["metodos"])
    assert next(m for m in cerrado["metodos"] if m["nombre"] == "Efectivo")["contado"] == efectivo
    with admin_engine.begin() as con:
        # El arqueo no se edita (RN-TUR-06)
        with pytest.raises(Exception):
            con.execute(text("UPDATE arqueo SET contado = 0 WHERE turno_id = :t"), {"t": cerrado["id"]})
    assert post(c["client"], "/turno/actual", token=c["cajero"]).json()["data"]["turno"] is None


def test_metodos_de_pago_y_permisos(caja):
    c = caja
    nuevo = datos(post(c["client"], "/metodo_pago/save", {"nombre": f"Addi {uuid.uuid4().hex[:4]}", "tipo": "financiera",
                                                          "requiere_referencia": True}, token=c["admin"]))
    assert nuevo["requiere_referencia"] is True
    assert "Efectivo" in error(post(c["client"], "/metodo_pago/change_status", {"metodo_pago_id": c["metodos"]["Efectivo"], "activo": False},
                                    token=c["admin"]))
    assert post(c["client"], "/metodo_pago/save", {"nombre": "Otro", "tipo": "otro"}, token=c["cajero"]).status_code == 403
    config = datos(post(c["client"], "/facturacion/config", token=c["admin"]))
    assert config["modo"] == "basico" and config["tope_pos"] == UVT * TOPE and "credenciales_cifradas" not in config
    assert any(n["tipo"] == "comprobante_interno" and n["prefijo"] == "CV-01" for n in config["numeraciones"])
    assert post(c["client"], "/facturacion/config", token=c["cajero"]).status_code == 403


def test_numeracion_concurrente_nunca_repite(caja):
    """ F2-00 §14.8: varias cajas pidiendo número a la vez nunca repiten (SELECT … FOR UPDATE sobre el rango) """
    import threading
    from sqlalchemy.orm import sessionmaker
    from Utils.facturacion import siguiente_numero
    with admin_engine.begin() as con:
        empresa_id, sede_id = con.execute(text("SELECT empresa_id, sede_id FROM numeracion WHERE prefijo = 'CV-01' AND empresa_id = "
                                               "(SELECT empresa_id FROM metodo_pago WHERE id = :m)"), {"m": caja["metodos"]["Efectivo"]}).first()
    Sesion = sessionmaker(bind=admin_engine)
    numeros, errores = [], []

    def pedir():
        db = Sesion()
        try:
            for _ in range(5):
                numeros.append(siguiente_numero(db, empresa_id, sede_id, "comprobante_interno")["numero"])
                db.commit()
        except Exception as e:  # pragma: no cover
            errores.append(e)
        finally:
            db.close()

    hilos = [threading.Thread(target=pedir) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores and len(numeros) == 40 and len(set(numeros)) == 40
