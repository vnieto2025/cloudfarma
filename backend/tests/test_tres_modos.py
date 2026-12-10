""" Fase 2 · bloque 6: F2-01 §12 prueba 14 y RG-19. Las pruebas 1 (venta con lector y FEFO), 3 (pago mixto), 9 (devolución apta y no
    apta) y 11 (venta sin conexión) en los 3 modos de facturación: los movimientos de inventario y de caja son idénticos y solo cambia
    el documento. Cada modo usa un producto nuevo con los mismos lotes, así todos parten de la misma existencia """
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from Utils.tools import fecha_local
from test_caja import caja, datos, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)

MODOS = [("basico", None), ("pos_electronico", "simulado"), ("factura_electronica", "simulado")]


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def producto_con_lotes(c):
    opciones = datos(post(c["client"], "/catalogo/opciones", token=c["regente"]))
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(c["client"], "/ubicacion/list", token=c["regente"]))["ubicaciones"]}
    p = datos(post(c["client"], "/producto/save", {
        "nombre": f"Producto tres modos {uuid.uuid4().hex[:6]}", "categoria_id": next(x["id"] for x in opciones["categorias"] if x["grupo"] == "popular"),
        "forma_farmaceutica": "tableta", "registro_invima": "INVIMA 3M", "fraccionable": True, "unidad_minima": "tableta",
        "principios": [{"nombre": "Prueba", "valor": 1, "unidad": "mg"}],
        "presentaciones": [{"nombre": "Caja x20", "factor": 20, "precio": 10000, "cerrada": True, "es_compra": True},
                           {"nombre": "Blíster x10", "factor": 10, "precio": 5500}, {"nombre": "Unidad", "factor": 1, "precio": 600}]},
        token=c["regente"]))
    hoy = fecha_local()
    carga = {"lineas": [
        {"producto_id": p["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": "TM-A", "vence_en": str(hoy + timedelta(days=90)),
         "cajas": 1, "sueltas": 5, "costo": 6000, "costo_presentacion_id": next(x["id"] for x in p["presentaciones"] if x["factor"] == 20)},
        {"producto_id": p["id"], "ubicacion_id": ubicaciones["BOD"]["id"], "lote": "TM-B", "vence_en": str(hoy + timedelta(days=400)),
         "cajas": 3, "sueltas": 0, "costo": 6000, "costo_presentacion_id": next(x["id"] for x in p["presentaciones"] if x["factor"] == 20)}]}
    datos(post_idem(c["client"], "/inventario/carga_inicial", carga, c["regente"]))
    return p, {x["nombre"]: x["id"] for x in p["presentaciones"]}


def huella(documentos: list, ventas: list):
    with admin_engine.begin() as con:
        inventario = con.execute(text(
            "SELECT m.tipo, l.numero, u.codigo, m.unidades FROM movimiento_inventario m JOIN lote l ON l.id = m.lote_id "
            "JOIN ubicacion u ON u.id = m.ubicacion_id WHERE m.documento_id = ANY(:d) ORDER BY m.tipo, l.numero, m.unidades"), {"d": documentos}).all()
        dinero = con.execute(text(
            "SELECT mp.nombre, mc.tipo, mc.valor FROM movimiento_caja mc JOIN metodo_pago mp ON mp.id = mc.metodo_pago_id "
            "WHERE mc.venta_id = ANY(:v) ORDER BY mc.tipo, mp.nombre, mc.valor"), {"v": ventas}).all()
        documentos_venta = con.execute(text(
            "SELECT tipo FROM documento_venta WHERE venta_id = ANY(:v) ORDER BY creado_en"), {"v": ventas}).all()
    return [tuple(f) for f in inventario], [tuple(f) for f in dinero], [f[0] for f in documentos_venta]


def test_venta_devolucion_y_sin_conexion_iguales_en_los_tres_modos(caja):
    c = caja
    m = c["metodos"]
    with admin_engine.begin() as con:
        empresa_id = con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :x"), {"x": m["Efectivo"]}).scalar()
    resultados = {}
    try:
        for modo, conector in MODOS:
            with admin_engine.begin() as con:
                con.execute(text("UPDATE config_facturacion SET modo = :m, conector = :c WHERE empresa_id = :e"), {"m": modo, "c": conector, "e": empresa_id})
            abrir(c)
            _, pres = producto_con_lotes(c)
            # Pruebas 1 y 3: 7 unidades (5 sueltas + abre una caja) y un blíster, pago mixto con cambio
            v = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": pres["Unidad"], "cantidad": 7},
                                                                           {"presentacion_id": pres["Blíster x10"], "cantidad": 1}],
                                                                      [{"metodo_pago_id": m["Nequi"], "valor": 5000}, {"metodo_pago_id": m["Efectivo"], "valor": 10000}]),
                                c["cajero"]))
            # Prueba 9: devuelve 2 unidades aptas (al mismo lote) y el blíster no apto (merma), por los mismos medios
            detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
            lineas = {l["presentacion"]: l["id"] for l in detalle["lineas"]}
            cuerpo = {"venta_id": v["venta_id"], "motivo": "desistio", "lineas": [
                {"venta_linea_id": lineas["Unidad"], "unidades": 2, "apto": True}, {"venta_linea_id": lineas["Blíster x10"], "unidades": 10, "apto": False}]}
            token = autorizar(c["client"], c["cajero"], "caja.devolucion", "venta", v["venta_id"])
            d = datos(post_idem(c["client"], "/devolucion/confirmar", cuerpo, c["cajero"], autorizacion=token))
            # Prueba 11: una venta hecha sin conexión que llega de la cola
            offline = venta(c, [{"presentacion_id": pres["Unidad"], "cantidad": 3, "precio_offline": 600}],
                            [{"metodo_pago_id": m["Efectivo"], "valor": 1800}], sin_conexion=True, total_esperado=1800,
                            vendida_en=(datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat())
            o = datos(post_idem(c["client"], "/venta/finalizar", offline, c["cajero"]))
            resultados[modo] = huella([v["venta_id"], d["devolucion_id"], o["venta_id"]], [v["venta_id"], o["venta_id"]])
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE config_facturacion SET modo = 'basico', conector = NULL WHERE empresa_id = :e"), {"e": empresa_id})
    b, p, f = resultados["basico"], resultados["pos_electronico"], resultados["factura_electronica"]
    # Inventario y caja idénticos en los tres modos (RG-19)
    assert b[0] == p[0] == f[0] and b[1] == p[1] == f[1]
    # 7 u + 1 blíster (10 u) + 3 u sin conexión = 20 unidades vendidas; FEFO: primero del lote que vence antes
    assert sum(x for t, _, _, x in b[0] if t == "venta") == -20 and any(n == "TM-A" for t, n, _, _ in b[0] if t == "venta")
    assert sum(x for t, _, _, x in b[0] if t == "devolucion_venta") == 12 and sum(x for t, _, _, x in b[0] if t == "merma") == -10
    assert sum(v for _, t, v in b[1] if t == "devolucion") == -(2 * 600 + 5500)
    # Solo cambia el documento
    assert b[2] == ["comprobante_interno", "devolucion_interna", "comprobante_interno"]
    assert p[2] == ["tiquete_pos", "nota_ajuste_pos", "tiquete_pos"]
    assert f[2] == ["factura", "nota_credito", "factura"]
