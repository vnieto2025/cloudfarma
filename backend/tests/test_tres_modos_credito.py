""" Fase 3, bloque 3: la venta a crédito mueve lo mismo en los 3 modos (F3-01 pruebas). Va en un archivo que corre después de
    test_facturacion: en modo factura electrónica deja documentos que usan su rango de numeración """
from sqlalchemy import text
from Config.db import admin_engine
from test_caja import caja, datos, huella_venta  # noqa: F401 (fixture compartida)
from test_creditos import abrir, cliente, a_credito


def test_venta_a_credito_mismos_movimientos_en_los_tres_modos(caja):
    c = caja
    abrir(c)
    m = cliente(c, cupo=1_000_000, correo="cliente@credito.co", direccion="Calle 1 # 2-3", municipio="Medellín", responsabilidad_fiscal="R-99-PN")
    with admin_engine.begin() as con:
        empresa_id = con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()
    huellas = {}
    try:
        for modo, conector in [("basico", None), ("pos_electronico", "simulado"), ("factura_electronica", "simulado")]:
            with admin_engine.begin() as con:
                con.execute(text("UPDATE config_facturacion SET modo = :m, conector = :c WHERE empresa_id = :e"), {"m": modo, "c": conector, "e": empresa_id})
            hecha = datos(a_credito(c, m["id"], [{"presentacion_id": c["tubo"], "cantidad": 1}], 38500))
            with admin_engine.begin() as con:
                inventario, dinero = huella_venta(con, hecha["venta_id"])
            huellas[modo] = ([(i[2], i[3]) for i in inventario], dinero, hecha["credito"]["total"])
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE config_facturacion SET modo = 'basico', conector = NULL WHERE empresa_id = :e"), {"e": empresa_id})
    assert huellas["basico"] == huellas["pos_electronico"] == huellas["factura_electronica"]
    assert huellas["basico"][0] and huellas["basico"][1] == [] and huellas["basico"][2] == 38500
