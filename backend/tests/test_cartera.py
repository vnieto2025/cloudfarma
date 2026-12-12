""" Fase 3, bloque 4 (F3-01): cartera por pagar a proveedores, pagos con soporte y bancos (11-09, RN-CAR-01 y 02) """
import base64
import uuid
from datetime import timedelta
import pytest
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local

HOY = fecha_local()
PDF = base64.b64encode(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n").decode()


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def escribir(client, path, body, token, key=None, autorizacion=None):
    headers = {"accept": "application/json", "Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid.uuid4().hex}
    if autorizacion:
        headers["X-Autorizacion"] = autorizacion
    return client.post(path, json=body, headers=headers)


@pytest.fixture(scope="module")
def e():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    regente = token_de(client, "regente@lasalud.demo")
    bodega = token_de(client, "bodega@lasalud.demo")
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {c["grupo"]: c["id"] for c in opciones["categorias"]}
    sufijo = uuid.uuid4().hex[-6:]
    producto = datos(post(client, "/producto/save", {
        "nombre": f"Ibuprofeno cartera {sufijo}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta", "registro_invima": "INVIMA C",
        "principios": [{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}], "fraccionable": True, "unidad_minima": "tableta",
        "presentaciones": [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True, "es_compra": True, "generar_interno": True},
                           {"nombre": "Unidad", "factor": 1, "precio": 300}]}, token=regente))
    ubic = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    nit = str(800000000 + uuid.uuid4().int % 99999999)
    proveedor = datos(post(client, "/proveedor/save", {"nit": nit, "nombre": f"Distribuidora Cartera {sufijo}", "plazo_dias": 30,
                                                       "pronto_pago_pct": "2", "pronto_pago_dias": 10}, token=regente))
    return {"client": client, "regente": regente, "bodega": bodega, "producto": producto, "ubic": ubic, "proveedor": proveedor}


def comprar(e, forma_pago="credito", cantidad=10, costo=8700, retenciones=0):
    """ Confirma una compra y devuelve (compra, cuenta por pagar o None) """
    c, t = e["client"], e["regente"]
    p = e["producto"]
    b = datos(post(c, "/compra/guardar", {"datos": {
        "proveedor_id": e["proveedor"]["id"], "factura_numero": f"FE-{uuid.uuid4().hex[:6]}", "fecha_factura": str(HOY), "forma_pago": forma_pago,
        "retenciones": retenciones, "lineas": [{"producto_id": p["id"], "presentacion_id": p["presentaciones"][0]["id"], "cantidad": cantidad, "costo": costo,
                                                "lote": f"L{uuid.uuid4().hex[:5]}".upper(), "vence_en": str(HOY + timedelta(days=500)),
                                                "ubicacion_id": e["ubic"]["BOD"]["id"]}]}}, token=t))
    compra_id = datos(escribir(c, "/compra/confirmar", {"borrador_id": b["id"]}, t))["compra_id"]
    filas = datos(post(c, "/cartera/por_pagar", {"proveedor_id": e["proveedor"]["id"]}, token=t))["cuentas"]
    return compra_id, next((f for f in filas if f["compra_id"] == compra_id), None)


def banco(e, saldo, nombre=None):
    r = datos(escribir(e["client"], "/cartera/guardar_cuenta", {"nombre": nombre or f"Banco {uuid.uuid4().hex[:6]}", "banco": "Bancolombia",
                                                                "tipo": "corriente", "numero_final": "1234-5678", "saldo_inicial": saldo,
                                                                "motivo": "Saldo del extracto"}, e["regente"]))
    return r["id"]


def pagar(e, cuenta_id, banco_id, valor, token=None, **extra):
    return escribir(e["client"], "/cartera/pagar", {"cuenta_id": cuenta_id, "cuenta_bancaria_id": banco_id, "valor": valor,
                                                    "soporte": {"archivo": PDF, "nombre": "comprobante.pdf"}, **extra}, token or e["regente"])


def saldo_banco(e, banco_id):
    cuentas = datos(post(e["client"], "/cartera/bancos", token=e["regente"]))["cuentas"]
    return next(c["saldo"] for c in cuentas if c["id"] == banco_id)


def test_compra_a_credito_crea_su_cuenta_por_pagar(e):
    _, cuenta = comprar(e, retenciones=2000)
    assert cuenta["valor"] == 85000 and cuenta["total"] == 87000 and cuenta["saldo"] == 85000
    assert cuenta["vence_en"] == str(HOY + timedelta(days=30)) and cuenta["estado"] == "pendiente"
    # Contado no deja deuda
    _, contado = comprar(e, forma_pago="contado")
    assert contado is None


def test_dos_pagos_parciales_la_dejan_pagada_y_anular_reabre(e):
    c, t = e["client"], e["regente"]
    _, cuenta = comprar(e)
    banco_id = banco(e, 100000)
    # Sin permiso de pagar (bodega) y sin soporte, no
    assert pagar(e, cuenta["id"], banco_id, 10000, token=e["bodega"]).status_code == 403
    r = escribir(c, "/cartera/pagar", {"cuenta_id": cuenta["id"], "cuenta_bancaria_id": banco_id, "valor": 10000}, t)
    assert r.status_code == 400
    primero = datos(pagar(e, cuenta["id"], banco_id, 50000, referencia="TRF-1"))
    assert primero["saldo"] == 37000 and primero["aviso"] is None
    detalle = datos(post(c, "/cartera/cuenta", {"cuenta_id": cuenta["id"]}, token=t))
    assert detalle["estado"] == "abono_parcial" and detalle["pagado"] == 50000
    # No se paga más del saldo
    assert pagar(e, cuenta["id"], banco_id, 37001).status_code == 409
    segundo = datos(pagar(e, cuenta["id"], banco_id, 37000))
    assert segundo["saldo"] == 0
    assert datos(post(c, "/cartera/cuenta", {"cuenta_id": cuenta["id"]}, token=t))["estado"] == "pagada"
    # El saldo del banco es la suma de sus movimientos
    assert saldo_banco(e, banco_id) == 100000 - 87000
    with admin_engine.connect() as cx:
        assert cx.execute(text("SELECT sum(valor) FROM movimiento_bancario WHERE cuenta_bancaria_id = :b"), {"b": banco_id}).scalar() == 13000
    # Anular el segundo pago reabre el saldo y devuelve el dinero al banco; el pago no se borra
    r = escribir(c, "/cartera/anular_pago", {"pago_id": segundo["pago_id"], "motivo": "Se pagó dos veces"}, t)
    reabierta = datos(r)
    assert reabierta["saldo"] == 37000 and reabierta["estado"] == "abono_parcial"
    assert [p["anulado"] for p in reabierta["pagos"]] == [False, True]
    assert saldo_banco(e, banco_id) == 50000
    assert escribir(c, "/cartera/anular_pago", {"pago_id": segundo["pago_id"], "motivo": "Otra vez"}, t).status_code == 409
    with admin_engine.connect() as cx:
        assert cx.execute(text("SELECT count(*) FROM pago_proveedor WHERE cuenta_por_pagar_id = :c"), {"c": cuenta["id"]}).scalar() == 2


def test_pago_sin_saldo_en_el_banco_se_permite_con_aviso(e):
    _, cuenta = comprar(e)
    banco_id = banco(e, 10000)
    r = datos(pagar(e, cuenta["id"], banco_id, 50000))
    assert r["saldo_banco"] == -40000 and "sobregiro" in r["aviso"]
    assert saldo_banco(e, banco_id) == -40000


def test_pronto_pago_descuenta_si_se_paga_todo_en_el_plazo(e):
    _, cuenta = comprar(e)
    assert cuenta["pronto_pago"]["descuento"] == 1740 and cuenta["pronto_pago"]["pct"] == 2
    banco_id = banco(e, 200000)
    # Con pronto pago se paga todo el saldo menos el descuento
    assert pagar(e, cuenta["id"], banco_id, 50000, pronto_pago=True).status_code == 409
    r = datos(pagar(e, cuenta["id"], banco_id, 87000 - 1740, pronto_pago=True))
    assert r["saldo"] == 0 and saldo_banco(e, banco_id) == 200000 - 85260
    detalle = datos(post(e["client"], "/cartera/cuenta", {"cuenta_id": cuenta["id"]}, token=e["regente"]))
    assert detalle["estado"] == "pagada" and detalle["pagos"][0]["descuento"] == 1740


def test_devolucion_al_proveedor_baja_la_cuenta_por_pagar(e):
    c, t = e["client"], e["regente"]
    compra_id, cuenta = comprar(e)
    compra = datos(post(c, "/compra/get", {"compra_id": compra_id}, token=t))
    datos(escribir(c, "/compra/devolver", {"compra_id": compra_id, "motivo": "averiado",
                                           "lineas": [{"compra_linea_id": compra["lineas"][0]["id"], "unidades": 100}]}, t))
    detalle = datos(post(c, "/cartera/cuenta", {"cuenta_id": cuenta["id"]}, token=t))
    assert detalle["devuelto"] == 17400 and detalle["saldo"] == 87000 - 17400


def test_soporte_cifrado_y_auditado(e):
    c, t = e["client"], e["regente"]
    _, cuenta = comprar(e)
    banco_id = banco(e, 100000)
    pago = datos(pagar(e, cuenta["id"], banco_id, 1000))
    with admin_engine.connect() as cx:
        ruta = cx.execute(text("SELECT soporte FROM pago_proveedor WHERE id = :p"), {"p": pago["pago_id"]}).scalar()
    from Utils.formulas import PRIVADO_DIR
    assert ruta.startswith("soportes/") and b"%PDF" not in (PRIVADO_DIR / ruta).read_bytes()
    soporte = datos(post(c, "/cartera/soporte", {"pago_id": pago["pago_id"]}, token=t))
    assert soporte["tipo"] == "pdf" and base64.b64decode(soporte["archivo"].split(",", 1)[1]).startswith(b"%PDF")
    with admin_engine.connect() as cx:
        assert cx.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'cartera.soporte.ver' AND entidad_id = :p"),
                          {"p": pago["pago_id"]}).scalar() == 1
    # Un archivo que no es foto ni PDF no entra
    r = escribir(c, "/cartera/pagar", {"cuenta_id": cuenta["id"], "cuenta_bancaria_id": banco_id, "valor": 1000,
                                       "soporte": {"archivo": base64.b64encode(b"MZ" + b"x" * 64).decode(), "nombre": "virus.exe"}}, t)
    assert r.status_code == 400


def test_bancos_movimientos_y_exportar(e):
    c, t = e["client"], e["regente"]
    banco_id = banco(e, 0)
    datos(escribir(c, "/cartera/movimiento", {"cuenta_bancaria_id": banco_id, "tipo": "ingreso", "valor": 300000, "motivo": "Consignación de la caja"}, t))
    datos(escribir(c, "/cartera/movimiento", {"cuenta_bancaria_id": banco_id, "tipo": "egreso", "valor": 4500, "motivo": "Comisión del banco"}, t))
    movimientos = datos(post(c, "/cartera/movimientos", {"cuenta_bancaria_id": banco_id}, token=t))
    assert movimientos["cuenta"]["saldo"] == 295500 and [m["saldo"] for m in movimientos["movimientos"]] == [295500, 300000]
    cuentas = datos(post(c, "/cartera/bancos", token=t))["cuentas"]
    assert next(x for x in cuentas if x["id"] == banco_id)["numero_final"] == "5678"
    # Saldo inicial sin motivo no
    r = escribir(c, "/cartera/guardar_cuenta", {"nombre": f"Sin motivo {uuid.uuid4().hex[:4]}", "tipo": "ahorros", "saldo_inicial": 1000}, t)
    assert r.status_code == 400
    cobrar = datos(post(c, "/cartera/por_cobrar", token=t))
    assert sum(x["valor"] for x in cobrar["tramos"]) == cobrar["indicadores"]["por_cobrar"]
    for pestana in ("por_pagar", "por_cobrar", "bancos"):
        r = c.post("/cartera/exportar", json={"pestana": pestana}, headers={"accept": "application/json", "Authorization": f"Bearer {t}"})
        assert r.status_code == 200 and r.content[:2] == b"PK"
    # Bodega no ve la cartera
    assert post(c, "/cartera/por_pagar", token=e["bodega"]).status_code == 403
