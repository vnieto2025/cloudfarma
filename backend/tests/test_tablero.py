""" Fase 3, bloque 7 (F3-01): tablero, alertas operativas e inteligentes ("Para revisar esta semana") e inicio por rol.
    Las reglas de las alertas son funciones puras: cada una se prueba justo encima y justo debajo de su umbral """
import uuid
from datetime import timedelta
import pytest
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import now
from Utils import alertas as reglas
from Utils.catalogo import PARAMETROS_EMPRESA
from test_caja import caja, datos, error, post_idem, venta  # noqa: F401 (fixture compartida)

UMBRALES = PARAMETROS_EMPRESA["alertas_inteligentes"]


# ---------- Reglas (puras) ----------

def test_mermas_suben_sobre_el_porcentaje():
    # Promedio 10, umbral 30 %: 13 no avisa (es justo el 30 %), 14 sí
    assert not reglas.sube(13, 10, 30)
    assert reglas.sube(14, 10, 30)
    assert not reglas.sube(5, 0, 30)  # sin historia no hay contra qué comparar


def test_descuadres_repetidos():
    assert reglas.descuadre_repetido([-500, 200, -1000], 3)
    assert not reglas.descuadre_repetido([-500, 0, -1000], 3)  # la racha se corta
    assert not reglas.descuadre_repetido([-500, -200], 3)  # aún no hay tres cierres
    assert reglas.descuadre_repetido([-500, -200, -100, 0], 3)  # lo viejo no cuenta


def test_dejo_de_venderse():
    # Vendía 10 por semana, umbral 20 % → menos de 2 avisa; 2 no
    assert reglas.dejo_de_venderse(1, 10, 30, 20, 5)
    assert not reglas.dejo_de_venderse(2, 10, 30, 20, 5)
    assert not reglas.dejo_de_venderse(0, 10, 0, 20, 5)  # sin existencia es un agotado, no un producto que dejó de venderse
    assert not reglas.dejo_de_venderse(0, 4.75, 30, 20, 5)  # se vendía muy poco


def test_descuentos_y_anulaciones_anormales():
    assert reglas.anormal(9, 4, 2) and not reglas.anormal(8, 4, 2)
    # Sin historia se compara contra una por semana
    assert reglas.anormal(3, 0, 2) and not reglas.anormal(2, 0, 2)


def test_ventas_perdidas_crecen():
    assert reglas.perdidas_crecen(5, 2, 5)
    assert not reglas.perdidas_crecen(4, 2, 5)  # bajo el mínimo
    assert not reglas.perdidas_crecen(6, 6, 5)  # igual que siempre


# ---------- Tablero en el servidor ----------

@pytest.fixture(scope="module")
def t(caja):
    c = caja
    sede = datos(post(c["client"], "/sede/list", token=c["admin"]))[0]
    with admin_engine.begin() as con:
        empresa = con.execute(text("SELECT empresa_id FROM sede WHERE id = :s"), {"s": sede["id"]}).scalar()
        cajero = con.execute(text("SELECT id FROM usuario WHERE correo = 'cajero@lasalud.demo'")).scalar()
    yield {**c, "sede": sede, "empresa": empresa, "cajero_id": cajero}
    datos(post(c["client"], "/empresa/guardar_parametro", {"clave": "alertas_inteligentes", "valor": UMBRALES}, token=c["admin"]))


def resumen(t, token=None):
    return datos(post(t["client"], "/tablero/resumen", {"sede_id": t["sede"]["id"], "recalcular": True}, token=token or t["admin"]))


def turno_abierto(t):
    if not datos(post(t["client"], "/turno/actual", token=t["cajero"]))["turno"]:
        datos(post_idem(t["client"], "/turno/abrir", {"base": 0}, t["cajero"]))


def test_indicadores_cuadran_con_las_ventas(t):
    turno_abierto(t)
    antes = resumen(t)
    hora = antes["ventas_por_hora"]["hora_actual"]
    # 5 tabletas sueltas a $300 (Excluido): $1.500; costo $9.000 la caja de 50 → $180 c/u → utilidad $600
    cuerpo = venta(t, [{"presentacion_id": t["pres"]["Unidad"], "cantidad": 5}], [{"metodo_pago_id": t["metodos"]["Efectivo"], "valor": 1500}])
    datos(post_idem(t["client"], "/venta/finalizar", cuerpo, t["cajero"]))
    despues = resumen(t)
    a, d = antes["indicadores"], despues["indicadores"]
    assert d["ventas_hoy"] - a["ventas_hoy"] == 1500
    assert d["ventas_registradas"] - a["ventas_registradas"] == 1
    assert d["ticket_promedio"] == round(d["ventas_hoy"] / d["ventas_registradas"])
    assert d["rentabilidad"]["utilidad_bruta"] - a["rentabilidad"]["utilidad_bruta"] == 600
    assert d["rentabilidad"]["lineas"] - a["rentabilidad"]["lineas"] == 1
    assert d["efectivo_esperado"] - a["efectivo_esperado"] == 1500 and d["cajas_abiertas"] >= 1
    por_hora = {h["hora"]: h for h in despues["ventas_por_hora"]["horas"]}
    assert por_hora[hora]["total"] - {h["hora"]: h for h in antes["ventas_por_hora"]["horas"]}.get(hora, {"total": 0})["total"] == 1500
    assert not por_hora[hora]["futura"] and despues["primeros_pasos"] is False
    # Lo que el tablero muestra en sus tarjetas
    assert {"kpis", "lotes", "semaforo"} <= set(despues["vencimientos"])
    assert {"agotados", "bajo_minimo", "productos", "ventas_perdidas"} <= set(despues["inventario"])
    # La demo lleva el registro de temperatura activo (F4-01 bloque 3) y el estado del reporte SISMED (bloque 4)
    assert despues["farmacia"]["temperatura"]["areas"] >= 2 and despues["farmacia"]["sismed"]["periodo"]


def test_sin_ver_costos_no_viaja_la_utilidad(t):
    """ El rol Bodega con tablero.ver (y sin ver.costos): la API no manda utilidad, margen ni valor a costo """
    c = t
    roles = {r["plantilla"] or r["nombre"]: r for r in datos(post(c["client"], "/rol/list", token=c["admin"]))["roles"]}
    bodega = roles["bodega"]
    original = dict(bodega["permisos"])
    try:
        datos(post(c["client"], "/rol/update_permisos", {"rol_id": bodega["id"], "permisos": {**original, "tablero.ver": "directo"}}, token=c["admin"]))
        token = token_de(c["client"], "bodega@lasalud.demo")
        r = post(c["client"], "/tablero/resumen", {"sede_id": c["sede"]["id"]}, token=token)
        cuerpo = r.text
        assert r.status_code == 200 and datos(r)["indicadores"]["rentabilidad"] is None
        for campo in ("utilidad_bruta", "margen_utilidad", "valor_costo", '"costo"'):
            assert campo not in cuerpo
    finally:
        datos(post(c["client"], "/rol/update_permisos", {"rol_id": bodega["id"], "permisos": original}, token=c["admin"]))
    # Sin tablero.ver no entra
    assert post(c["client"], "/tablero/resumen", {}, token=token_de(c["client"], "bodega@lasalud.demo")).status_code == 403
    assert post(c["client"], "/tablero/resumen", {}, token=c["cajero"]).status_code == 403


def perdidas(t, producto_id, veces, dias_atras=1):
    with admin_engine.begin() as con:
        for _ in range(veces):
            con.execute(text("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id, creado_en)
                                VALUES (:i, :e, :s, :p, 1, 'nada', :u, :c)"""),
                        {"i": uuid.uuid4(), "e": t["empresa"], "s": t["sede"]["id"], "p": producto_id, "u": t["cajero_id"],
                         "c": now() - timedelta(days=dias_atras)})


def de_tipo(resultado, tipo, texto):
    return [a for a in resultado["revisar"] if a["tipo"] == tipo and texto in a["titulo"]]


def umbral(t, **cambios):
    datos(post(t["client"], "/empresa/guardar_parametro", {"clave": "alertas_inteligentes", "valor": {**UMBRALES, **cambios}}, token=t["admin"]))


def test_ventas_perdidas_avisa_sobre_el_umbral_y_lleva_su_estado(t):
    nombre = t["solar"]["nombre"]
    umbral(t, ventas_perdidas_minimo=5)
    perdidas(t, t["solar"]["id"], 4)
    assert not de_tipo(resumen(t), "ventas_perdidas", nombre)  # 4: bajo el mínimo
    perdidas(t, t["solar"]["id"], 1)
    alerta = de_tipo(resumen(t), "ventas_perdidas", nombre)
    assert len(alerta) == 1 and alerta[0]["estado"] == "nueva" and alerta[0]["accion"] == "Armar pedido"
    alerta = alerta[0]
    # Vista; resuelta a mano no vuelve mientras no cambie lo que avisa
    assert datos(post(t["client"], "/tablero/alerta_estado", {"alerta_id": alerta["id"], "estado": "vista"}, token=t["admin"]))["estado"] == "vista"
    datos(post(t["client"], "/tablero/alerta_estado", {"alerta_id": alerta["id"], "estado": "resuelta"}, token=t["admin"]))
    assert error(post(t["client"], "/tablero/alerta_estado", {"alerta_id": alerta["id"], "estado": "vista"}, token=t["admin"]), 409)
    assert not de_tipo(resumen(t), "ventas_perdidas", nombre)
    perdidas(t, t["solar"]["id"], 1)  # crece: vuelve a avisar
    otra = de_tipo(resumen(t), "ventas_perdidas", nombre)
    assert [a["id"] for a in otra] == [alerta["id"]] and otra[0]["estado"] == "nueva"
    # Si sube el umbral deja de aplicar: la resuelve el sistema; al bajarlo vuelve
    umbral(t, ventas_perdidas_minimo=50)
    assert not de_tipo(resumen(t), "ventas_perdidas", nombre)
    with admin_engine.begin() as con:
        fila = con.execute(text("SELECT estado, resuelta_por FROM alerta WHERE id = :i"), {"i": alerta["id"]}).first()
    assert fila[0] == "resuelta" and fila[1] is None
    umbral(t, ventas_perdidas_minimo=5)
    assert de_tipo(resumen(t), "ventas_perdidas", nombre)[0]["estado"] == "nueva"
    # Auditado y con permisos
    assert post(t["client"], "/tablero/alerta_estado", {"alerta_id": alerta["id"], "estado": "vista"}, token=t["cajero"]).status_code == 403
    assert error(post(t["client"], "/tablero/alerta_estado", {"alerta_id": alerta["id"], "estado": "borrada"}, token=t["admin"]))


def ventas_pasadas(t, presentacion_id, producto_id, unidades, dias_atras):
    """ Una venta finalizada hace `dias_atras` días (para tener historia de 4 semanas sin esperar 4 semanas) """
    with admin_engine.begin() as con:
        venta_id = uuid.uuid4()
        momento = now() - timedelta(days=dias_atras)
        con.execute(text("""INSERT INTO venta (id, empresa_id, sede_id, caja_id, usuario_id, estado, subtotal, descuentos, impuestos, total,
                                               finalizada_en, creado_en, actualizado_en)
                            VALUES (:i, :e, :s, :c, :u, 'finalizada', :t, 0, 0, :t, :m, :m, :m)"""),
                    {"i": venta_id, "e": t["empresa"], "s": t["sede"]["id"], "c": t["caja_id"], "u": t["cajero_id"], "t": unidades * 100, "m": momento})
        con.execute(text("""INSERT INTO venta_linea (id, empresa_id, venta_id, numero, producto_id, presentacion_id, descripcion, cantidad, unidades,
                                                     precio_unitario, bruto, total, creado_en)
                            VALUES (:i, :e, :v, 1, :p, :pr, 'Prueba', :n, :n, 100, :t, :t, :m)"""),
                    {"i": uuid.uuid4(), "e": t["empresa"], "v": venta_id, "p": producto_id, "pr": presentacion_id, "n": unidades, "t": unidades * 100,
                     "m": momento})


def test_producto_que_dejo_de_venderse(t):
    nombre = t["solar"]["nombre"]
    umbral(t, dejo_de_venderse_minimo=5, dejo_de_venderse_pct=20)
    # 4 semanas previas: 16 unidades → 4 por semana, bajo el mínimo de 5: no avisa
    ventas_pasadas(t, t["tubo"], t["solar"]["id"], 16, 10)
    assert not de_tipo(resumen(t), "dejo_de_venderse", nombre)
    # 40 → 10 por semana; esta semana 0 con existencia: avisa
    ventas_pasadas(t, t["tubo"], t["solar"]["id"], 24, 20)
    alerta = de_tipo(resumen(t), "dejo_de_venderse", nombre)
    assert len(alerta) == 1 and alerta[0]["ruta"] == "productos" and alerta[0]["consulta"]["p"] == t["solar"]["id"]
    # Esta semana vende 2 (el 20 %, justo en el umbral): ya no avisa
    ventas_pasadas(t, t["tubo"], t["solar"]["id"], 2, 1)
    assert not de_tipo(resumen(t), "dejo_de_venderse", nombre)


def test_inicio_por_rol(t):
    c = t
    bodega = token_de(c["client"], "bodega@lasalud.demo")
    inicio = datos(post(c["client"], "/tablero/inicio", {"sede_id": c["sede"]["id"]}, token=bodega))
    assert {"por_recibir", "por_ubicar", "conteos"} <= set(inicio)
    # El contador no ve compras por recibir pero sí lo de inventario (sus exportes los arma la pantalla según sus permisos)


def test_pedido_sugerido_en_pdf(t):
    """ 7.8: el pedido sugerido también sale en PDF (para mandárselo al proveedor), sin costos """
    import re
    from Utils.pdf import generar_pdf
    r = post(t["client"], "/compra/sugerencia_exportar", {"sede_id": t["sede"]["id"], "formato": "pdf"}, token=t["admin"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-1.4") and r.content.rstrip().endswith(b"%%EOF")
    assert b"Pedido sugerido" in r.content and b"Proveedor habitual" in r.content and b"Costo" not in r.content
    # Varias páginas, tildes en WinAnsi y paréntesis escapados
    filas = [[f"Acetaminofén (500 mg) {i}", "Lab", "Caja", i, i, 0, 1, 0, "Proveedor"] for i in range(60)]
    pdf = generar_pdf("Pedido", "Sede · prueba", ["Producto", "Lab", "Pres.", "Cant.", "Und.", "Exist.", "Mín.", "Perd.", "Proveedor"], filas,
                      anchos=[30, 14, 13, 8, 8, 8, 7, 9, 16])
    assert pdf.count(b"/Type /Page ") == 3 and "Acetaminofén".encode("cp1252") in pdf and b"\\(500 mg\\)" in pdf
    # La tabla de referencias apunta a cada objeto
    inicio = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
    assert pdf[inicio:inicio + 4] == b"xref"
    assert error(post(t["client"], "/compra/sugerencia_exportar", {"formato": "doc"}, token=t["admin"]))
