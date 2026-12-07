""" Fase 2 · bloque 4: devoluciones y anulaciones (F2-01 §7 y §8, F2-00 §7, F2-01 §12 pruebas 9 y 10) """
import uuid
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from test_caja import caja, datos, error, codigo, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def vender(c, lineas, pagos):
    abrir(c)
    return datos(post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pagos), c["cajero"]))


def unidades_lote(producto_id, lote):
    with admin_engine.begin() as con:
        return con.execute(text("SELECT coalesce(sum(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id "
                                "WHERE e.producto_id = :p AND l.numero = :n"), {"p": producto_id, "n": lote}).scalar()


def devolver(c, cuerpo, permiso="caja.devolucion", ruta="/devolucion/confirmar", key=None):
    token = autorizar(c["client"], c["cajero"], permiso, "venta", cuerpo["venta_id"])
    return post_idem(c["client"], ruta, cuerpo, c["cajero"], key=key, autorizacion=token)


def test_devolucion_parcial_apto_y_no_apto(caja):
    c = caja
    m = c["metodos"]
    blister, tubo = c["pres"]["Blíster x10"], c["tubo"]
    v = vender(c, [{"presentacion_id": blister, "cantidad": 1}, {"presentacion_id": tubo, "cantidad": 1}],
               [{"metodo_pago_id": m["Nequi"], "valor": 20000}, {"metodo_pago_id": m["Efectivo"], "valor": 21300}])
    # Buscar por el enlace del QR y por el número del comprobante
    por_qr = datos(post(c["client"], "/devolucion/buscar", {"texto": v["enlace"]}, token=c["cajero"]))
    por_numero = datos(post(c["client"], "/devolucion/buscar", {"texto": v["documento"]["numero"]}, token=c["cajero"]))
    assert por_qr["id"] == por_numero["id"] == v["venta_id"] and por_qr["plazo"]["dentro"] and por_qr["anulable"]
    assert por_qr["documento_devolucion"]["tipo"] == "devolucion_interna"
    lineas = {l["presentacion"]: l for l in por_qr["lineas"]}
    assert lineas["Blíster x10"]["disponible"] == 10 and lineas["Blíster x10"]["lotes"][0]["lote"] == "CJ-A"

    cuerpo = {"venta_id": v["venta_id"], "motivo": "desistio", "lineas": [
        {"venta_linea_id": lineas["Blíster x10"]["id"], "unidades": 4, "apto": True},
        {"venta_linea_id": lineas["Tubo"]["id"], "unidades": 1, "apto": False}]}
    # El cajero necesita supervisor
    r = post_idem(c["client"], "/devolucion/confirmar", cuerpo, c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    cja, ps = unidades_lote(c["ibu"]["id"], "CJ-A"), unidades_lote(c["solar"]["id"], "PS-1")
    key = uuid.uuid4().hex
    d = datos(devolver(c, cuerpo, key=key))
    assert d["total"] == 1120 + 38500 and d["estado_venta"] == "con_devolucion"
    assert d["documento"]["nombre"] == "Comprobante de devolución" and d["documento"]["numero"].startswith("DV-")
    # Proporcional a lo pagado y sin perder un peso
    assert sum(x["valor"] for x in d["reembolsos"]) == d["total"]
    nequi = next(x for x in d["reembolsos"] if x["nombre"] == "Nequi")["valor"]
    assert abs(nequi - round(d["total"] * 20000 / 41300)) <= 1
    # Apto vuelve al mismo lote; no apto entra y sale como merma
    assert unidades_lote(c["ibu"]["id"], "CJ-A") == cja + 4 and unidades_lote(c["solar"]["id"], "PS-1") == ps
    with admin_engine.begin() as con:
        tipos = [f[0] for f in con.execute(text("SELECT tipo FROM movimiento_inventario WHERE documento_id = :d ORDER BY ocurrido_en, tipo"),
                                           {"d": d["devolucion_id"]}).all()]
        assert sorted(tipos) == ["devolucion_venta", "devolucion_venta", "merma"]
        caja_mov = con.execute(text("SELECT sum(valor) FROM movimiento_caja WHERE venta_id = :v AND tipo = 'devolucion'"), {"v": v["venta_id"]}).scalar()
        assert caja_mov == -d["total"]
        origen = con.execute(text("SELECT o.venta_id FROM documento_venta n JOIN documento_venta o ON o.id = n.documento_origen_id "
                                  "WHERE n.tipo = 'devolucion_interna' AND n.venta_id = :v"), {"v": v["venta_id"]}).scalar()
        assert str(origen) == v["venta_id"]
    # Reintento con la misma llave: misma respuesta, nada se repite
    otra = devolver(c, cuerpo, key=key)
    assert datos(otra)["devolucion_id"] == d["devolucion_id"]
    assert unidades_lote(c["ibu"]["id"], "CJ-A") == cja + 4

    # No se devuelve más de lo que queda; la última devolución se lleva el valor exacto que falta
    detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
    l_blister = next(l for l in detalle["lineas"] if l["presentacion"] == "Blíster x10")
    assert l_blister["disponible"] == 6 and not detalle["anulable"]
    resto = {"venta_id": v["venta_id"], "motivo": "otro", "observacion": "Se equivocó de producto", "medio": "efectivo",
             "lineas": [{"venta_linea_id": l_blister["id"], "unidades": 7}]}
    assert "solo quedan 6" in error(devolver(c, resto), 409)
    resto["lineas"][0]["unidades"] = 6
    d2 = datos(devolver(c, resto))
    assert d2["total"] == 2800 - 1120 and d2["reembolsos"] == [{"metodo_pago_id": m["Efectivo"], "nombre": "Efectivo", "tipo": "efectivo", "valor": 1680}]
    # Comprobante de la devolución
    comp = datos(post(c["client"], "/devolucion/comprobante", {"devolucion_id": d2["devolucion_id"]}, token=c["cajero"]))
    assert comp["original"]["numero"] == v["documento"]["numero"] and comp["motivo"] == "Otro" and comp["lineas"][0]["unidades"] == 6


def test_motivo_otro_exige_texto_y_venta_ajena(caja):
    c = caja
    v = vender(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}], [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 600}])
    linea = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))["lineas"][0]
    r = devolver(c, {"venta_id": v["venta_id"], "motivo": "otro", "lineas": [{"venta_linea_id": linea["id"], "unidades": 1}]})
    assert "motivo" in error(r)
    assert post(c["client"], "/devolucion/buscar", {"texto": "ZZ-99-999999"}, token=c["cajero"]).status_code == 404


def test_anulacion_con_supervisor(caja):
    """ F2-01 §12 prueba 10: anulación con supervisor; devuelve todo al lote y el dinero por los mismos medios """
    c = caja
    m = c["metodos"]
    cja = unidades_lote(c["ibu"]["id"], "CJ-A")
    v = vender(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 3}], [{"metodo_pago_id": m["Daviplata"], "valor": 900}])
    assert unidades_lote(c["ibu"]["id"], "CJ-A") == cja - 3
    assert datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))["anulable"]
    cuerpo = {"venta_id": v["venta_id"], "motivo": "error_precio"}
    r = post_idem(c["client"], "/devolucion/anular", cuerpo, c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    # El supervisor no se autoriza a sí mismo
    r = post(c["client"], "/autorizacion/crear", {"permiso": "caja.anular_venta", "motivo": "x", "correo": "cajero@lasalud.demo",
                                                  "clave": "farmacia2026", "entidad": "venta", "entidad_id": v["venta_id"]}, token=c["cajero"])
    assert r.status_code in (400, 403)
    a = datos(devolver(c, cuerpo, permiso="caja.anular_venta", ruta="/devolucion/anular"))
    assert a["estado_venta"] == "anulada" and a["total"] == 900 and a["reembolsos"][0]["nombre"] == "Daviplata"
    assert unidades_lote(c["ibu"]["id"], "CJ-A") == cja
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT estado FROM venta WHERE id = :v"), {"v": v["venta_id"]}).scalar() == "anulada"
        assert con.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'caja.venta.anulacion' AND entidad_id = :v "
                                "AND autorizacion_id IS NOT NULL"), {"v": v["venta_id"]}).scalar() == 1
    # Una anulada no se anula ni se devuelve otra vez
    assert error(devolver(c, cuerpo, permiso="caja.anular_venta", ruta="/devolucion/anular"), 409)
    # Con devoluciones ya no se anula
    v2 = vender(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}], [{"metodo_pago_id": m["Efectivo"], "valor": 600}])
    linea = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v2["venta_id"]}, token=c["cajero"]))["lineas"][0]
    datos(devolver(c, {"venta_id": v2["venta_id"], "motivo": "desistio", "lineas": [{"venta_linea_id": linea["id"], "unidades": 1}]}))
    assert "devoluciones" in error(devolver(c, {"venta_id": v2["venta_id"], "motivo": "desistio"}, permiso="caja.anular_venta",
                                            ruta="/devolucion/anular"), 409)
    # El turno ve las devoluciones en su dinero
    turno = datos(post(c["client"], "/turno/actual", token=c["regente"]))
    resumen = datos(post(c["client"], "/turno/resumen", {"turno_id": datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]["id"]},
                         token=c["regente"]))
    assert any(f["devoluciones"] for f in resumen["metodos"]) and turno is not None


def test_documento_segun_el_modo(caja):
    """ En POS electrónico la devolución de un tiquete POS genera la nota de ajuste, pendiente y referenciada (F2-00 §7) """
    c = caja
    with admin_engine.begin() as con:
        empresa = con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()
        con.execute(text("UPDATE config_facturacion SET modo = 'pos_electronico', conector = 'simulado' WHERE empresa_id = :e"), {"e": empresa})
    try:
        v = vender(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}], [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300}])
        assert v["documento"]["tipo"] == "tiquete_pos"
        detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
        assert detalle["documento_devolucion"]["tipo"] == "nota_ajuste_pos"
        d = datos(devolver(c, {"venta_id": v["venta_id"], "motivo": "defectuoso",
                               "lineas": [{"venta_linea_id": detalle["lineas"][0]["id"], "unidades": 1, "apto": False}]}))
        assert d["documento"]["tipo"] == "nota_ajuste_pos" and d["documento"]["estado"] == "pendiente" and d["documento"]["numero"] is None
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE config_facturacion SET modo = 'basico', conector = NULL WHERE empresa_id = :e"), {"e": empresa})
