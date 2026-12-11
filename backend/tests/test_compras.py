""" Fase 3, bloque 1 (F3-01): proveedores, compras por factura directa y devolución al proveedor (11-04, RN-COM-01 a 05) """
import uuid
from datetime import timedelta
import pytest
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils.nit import digito_verificacion

HOY = fecha_local()


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def escribir(client, path, body, token, key=None, autorizacion=None):
    headers = {"accept": "application/json", "Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid.uuid4().hex}
    if autorizacion:
        headers["X-Autorizacion"] = autorizacion
    return client.post(path, json=body, headers=headers)


def nit_nuevo():
    return str(800000000 + uuid.uuid4().int % 99999999)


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

    def producto(nombre, **extra):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {sufijo}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta", "registro_invima": "INVIMA C",
            "principios": [{"nombre": nombre.split()[0], "valor": 400, "unidad": "mg"}], "fraccionable": True, "unidad_minima": "tableta",
            "presentaciones": [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True, "es_compra": True, "generar_interno": True},
                               {"nombre": "Unidad", "factor": 1, "precio": 300}], **extra}, token=regente))

    ibuprofeno = producto("Ibuprofeno compra")
    naproxeno = producto("Naproxeno compra")
    ubic = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    nit = nit_nuevo()
    proveedor = datos(post(client, "/proveedor/save", {"nit": nit, "nombre": f"Distribuidora Prueba {sufijo}", "plazo_dias": 30}, token=regente))
    return {"client": client, "regente": regente, "bodega": bodega, "ibuprofeno": ibuprofeno, "naproxeno": naproxeno, "ubic": ubic,
            "proveedor": proveedor, "sufijo": sufijo}


def existencia(e, producto, lote, ubicacion_id=None):
    filas = datos(post(e["client"], "/inventario/existencias", {"producto_id": producto["id"]}, token=e["regente"]))["existencias"]
    return sum(f["unidades"] for f in filas if f["lote"] == lote and (ubicacion_id is None or f["ubicacion_id"] == ubicacion_id))


def borrador(e, lineas, token=None, factura=None, **encabezado):
    cuerpo = {"datos": {"proveedor_id": e["proveedor"]["id"], "factura_numero": factura or f"FE-{uuid.uuid4().hex[:6]}",
                        "fecha_factura": str(HOY), "forma_pago": "contado", **encabezado, "lineas": lineas}}
    return datos(post(e["client"], "/compra/guardar", cuerpo, token=token or e["regente"]))


def linea(e, producto, cantidad=10, costo=8700, lote=None, dias=500, ubicacion="BOD", **extra):
    return {"producto_id": producto["id"], "presentacion_id": producto["presentaciones"][0]["id"], "cantidad": cantidad, "costo": costo,
            "lote": lote or f"L{uuid.uuid4().hex[:5]}", "vence_en": str(HOY + timedelta(days=dias)), "ubicacion_id": e["ubic"][ubicacion]["id"], **extra}


# ---------- Proveedores ----------

def test_proveedor_nit_con_digito_de_verificacion(e):
    c, t = e["client"], e["regente"]
    nit = nit_nuevo()
    malo = (digito_verificacion(nit) + 1) % 10
    r = post(c, "/proveedor/save", {"nit": nit, "dv": malo, "nombre": "Mal digitado"}, token=t)
    assert r.status_code == 400 and "dígito de verificación" in r.json()["message"]
    creado = datos(post(c, "/proveedor/save", {"nit": f"{nit[:3]}.{nit[3:6]}.{nit[6:]}", "nombre": "Laboratorios Uno", "pronto_pago_pct": "2,5",
                                               "pronto_pago_dias": 8}, token=t))
    assert creado["nit"] == nit and creado["dv"] == digito_verificacion(nit) and creado["pronto_pago_pct"] == 2.5
    r = post(c, "/proveedor/save", {"nit": nit, "nombre": "Repetido"}, token=t)
    assert r.status_code == 409 and "Laboratorios Uno" in r.json()["message"]
    datos(post(c, "/proveedor/change_status", {"proveedor_id": creado["id"], "activo": False}, token=t))
    activos = datos(post(c, "/proveedor/list", {"q": "Laboratorios Uno"}, token=t))
    assert all(p["id"] != creado["id"] for p in activos)
    assert any(p["id"] == creado["id"] for p in datos(post(c, "/proveedor/list", {"q": nit, "todos": True}, token=t)))
    # Un proveedor no se borra
    with admin_engine.begin() as cx, pytest.raises(Exception):
        cx.execute(text("DELETE FROM proveedor WHERE id = :i"), {"i": creado["id"]})


def test_el_cajero_no_ve_compras(e):
    cajero = token_de(e["client"], "cajero@lasalud.demo")
    assert post(e["client"], "/compra/list", token=cajero).status_code == 403
    assert post(e["client"], "/proveedor/save", {"nit": nit_nuevo(), "nombre": "X"}, token=cajero).status_code == 403


# ---------- Compra por factura directa ----------

def test_compra_completa_entra_al_inventario(e):
    c, t = e["client"], e["regente"]
    incompleta = borrador(e, [{"producto_id": e["ibuprofeno"]["id"], "cantidad": 10, "costo": 8700}], forma_pago="credito")
    assert not incompleta["puede_confirmar"]
    textos = [a["texto"] for a in incompleta["avisos"] if a["nivel"] == "bloquea"]
    assert "1 producto sin lote ni vencimiento" in textos and "1 producto sin ubicación" in textos
    l = incompleta["lineas"][0]
    # La presentación de compra se elige sola: 10 cajas x50 = 500 tabletas (RN-COM-01)
    assert l["presentacion"] == "Caja x50" and l["unidades"] == 500 and set(l["faltan"]) == {"lote", "vence", "ubicacion"}
    # Crédito: el plazo sale del proveedor y el vencimiento de la fecha de la factura
    assert incompleta["plazo_dias"] == 30 and incompleta["vence_en"] == str(HOY + timedelta(days=30))
    r = escribir(c, "/compra/confirmar", {"borrador_id": incompleta["id"]}, t)
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "compra_incompleta"

    lote = f"IB{e['sufijo']}".upper()
    completa = datos(post(c, "/compra/guardar", {"borrador_id": incompleta["id"], "datos": {
        "proveedor_id": e["proveedor"]["id"], "factura_numero": incompleta["factura_numero"], "fecha_factura": str(HOY), "forma_pago": "credito",
        "lineas": [{**{k: l[k] for k in ("clave", "producto_id", "presentacion_id", "cantidad")}, "costo": 8700, "lote": lote,
                    "vence_en": str(HOY + timedelta(days=500)), "ubicacion_id": e["ubic"]["BOD"]["id"]}]}}, token=t))
    assert completa["puede_confirmar"], completa["avisos"]
    assert completa["totales"]["subtotal"] == 87000 and completa["totales"]["total"] == 87000
    assert completa["lineas"][0]["margen"] == 30.4  # (12.500 − 8.700) / 12.500

    clave = uuid.uuid4().hex
    hecho = datos(escribir(c, "/compra/confirmar", {"borrador_id": completa["id"]}, t, key=clave))
    # La misma clave devuelve la misma respuesta sin duplicar; otra clave encuentra la compra ya confirmada
    assert datos(escribir(c, "/compra/confirmar", {"borrador_id": completa["id"]}, t, key=clave))["compra_id"] == hecho["compra_id"]
    assert escribir(c, "/compra/confirmar", {"borrador_id": completa["id"]}, t).status_code == 409
    assert existencia(e, e["ibuprofeno"], lote, e["ubic"]["BOD"]["id"]) == 500

    compra = datos(post(c, "/compra/get", {"compra_id": hecho["compra_id"]}, token=t))
    assert compra["forma_pago"] == "credito" and compra["vence_en"] == str(HOY + timedelta(days=30))
    assert compra["lineas"][0]["lote"] == lote and compra["lineas"][0]["unidades"] == 500
    ficha = datos(post(c, "/inventario/existencias", {"producto_id": e["ibuprofeno"]["id"]}, token=t))
    assert ficha["costo_promedio"] == 174.0  # 8.700 / 50
    kardex = datos(post(c, "/inventario/kardex", {"producto_id": e["ibuprofeno"]["id"]}, token=t))["movimientos"]
    assert kardex[-1]["tipo"] == "compra" and kardex[-1]["entrada"] == 500 and "factura" in kardex[-1]["motivo"]
    lista = datos(post(c, "/compra/list", token=t))
    assert any(x["id"] == hecho["compra_id"] and x["lineas"] == 1 for x in lista["compras"])
    assert all(b["id"] != completa["id"] for b in lista["borradores"])
    e["compra"] = compra
    e["lote"] = lote


def test_la_compra_confirmada_no_se_modifica(e):
    compra_id = e["compra"]["id"]
    for sql in ("UPDATE compra SET total = 1 WHERE id = :i", "DELETE FROM compra WHERE id = :i",
                "UPDATE compra_linea SET unidades = 1 WHERE compra_id = :i"):
        with admin_engine.begin() as cx, pytest.raises(Exception):
            cx.execute(text(sql), {"i": compra_id})


def test_factura_repetida_no_se_registra_dos_veces(e):
    repetida = borrador(e, [linea(e, e["naproxeno"])], factura=e["compra"]["factura_numero"].lower())
    assert any("ya se registró" in a["texto"] for a in repetida["avisos"])
    assert escribir(e["client"], "/compra/confirmar", {"borrador_id": repetida["id"]}, e["regente"]).status_code == 409
    datos(post(e["client"], "/compra/descartar", {"borrador_id": repetida["id"]}, token=e["regente"]))


def test_lote_vencido_y_ubicacion_que_no_corresponde(e):
    vencido = borrador(e, [linea(e, e["naproxeno"], dias=-3)])
    assert any("ya venció" in a["texto"] for a in vencido["avisos"])
    assert not vencido["puede_confirmar"]
    cerca = borrador(e, [linea(e, e["naproxeno"], dias=12)])
    assert cerca["puede_confirmar"] and cerca["lineas"][0]["avisos"] == ["Vence en 12 días"]
    for b in (vencido, cerca):
        datos(post(e["client"], "/compra/descartar", {"borrador_id": b["id"]}, token=e["regente"]))


def test_variacion_de_costo_y_cambio_de_precio(e):
    c, t = e["client"], e["regente"]
    b = borrador(e, [linea(e, e["ibuprofeno"], cantidad=2, costo=9100, precio_venta=13000)])
    aviso = next(a for a in b["avisos"] if a["tipo"] == "costo")
    assert aviso["texto"].endswith("subió 4,6 % de costo") and aviso["accion"] == "Revisar precio"
    assert b["lineas"][0]["costo_anterior"] == 8700 and b["lineas"][0]["precio_cambia"]
    datos(escribir(c, "/compra/confirmar", {"borrador_id": b["id"]}, t))
    ficha = datos(post(c, "/producto/get", {"producto_id": e["ibuprofeno"]["id"]}, token=t))
    assert ficha["presentaciones"][0]["precio"] == 13000
    # Costo promedio ponderado: (500 × 174 + 100 × 182) / 600
    assert datos(post(c, "/inventario/existencias", {"producto_id": e["ibuprofeno"]["id"]}, token=t))["costo_promedio"] == pytest.approx(175.33, abs=0.01)
    with admin_engine.connect() as cx:
        assert cx.execute(text("SELECT count(*) FROM historial_precio WHERE presentacion_id = :p AND precio_nuevo = 13000"),
                          {"p": e["ibuprofeno"]["presentaciones"][0]["id"]}).scalar() == 1


def test_bodega_registra_sin_ver_costos_ni_cambiar_precios(e):
    c, t = e["client"], e["bodega"]
    b = borrador(e, [linea(e, e["naproxeno"], cantidad=1, costo=5000)], token=t)
    l = b["lineas"][0]
    assert l["costo_factura"] == 5000 and "margen" not in l and "costo_anterior" not in l and "variacion_costo" not in l
    con_precio = datos(post(c, "/compra/guardar", {"borrador_id": b["id"], "datos": {
        "proveedor_id": e["proveedor"]["id"], "factura_numero": b["factura_numero"], "fecha_factura": str(HOY),
        "lineas": [{**linea(e, e["naproxeno"], cantidad=1, costo=5000), "clave": l["clave"], "precio_venta": 99000}]}}, token=t))
    r = escribir(c, "/compra/confirmar", {"borrador_id": con_precio["id"]}, t)
    assert r.status_code == 403 and "cambiar precios" in r.json()["message"]
    sin_precio = datos(post(c, "/compra/guardar", {"borrador_id": b["id"], "datos": {
        "proveedor_id": e["proveedor"]["id"], "factura_numero": b["factura_numero"], "fecha_factura": str(HOY),
        "lineas": [{**linea(e, e["naproxeno"], cantidad=1, costo=5000), "clave": l["clave"]}]}}, token=t))
    datos(escribir(c, "/compra/confirmar", {"borrador_id": sin_precio["id"]}, t))


def test_devolucion_al_proveedor(e):
    c = e["client"]
    compra = e["compra"]
    linea_id = compra["lineas"][0]["id"]
    # Bodega devuelve con supervisor
    r = escribir(c, "/compra/devolver", {"compra_id": compra["id"], "motivo": "averiado", "lineas": [{"compra_linea_id": linea_id, "unidades": 100}]},
                 e["bodega"])
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "REQUIERE_SUPERVISOR"
    hecha = datos(escribir(c, "/compra/devolver", {"compra_id": compra["id"], "motivo": "averiado",
                                                   "lineas": [{"compra_linea_id": linea_id, "unidades": 100}]}, e["regente"]))
    assert hecha["total"] == 17400  # 100 / 500 de $87.000
    assert existencia(e, e["ibuprofeno"], e["lote"], e["ubic"]["BOD"]["id"]) == 400
    detalle = datos(post(c, "/compra/get", {"compra_id": compra["id"]}, token=e["regente"]))
    assert detalle["lineas"][0]["devuelto"] == 100 and detalle["totales"]["devuelto"] == 17400
    # No se devuelve más de lo comprado
    r = escribir(c, "/compra/devolver", {"compra_id": compra["id"], "motivo": "otro", "observacion": "Sobrante",
                                         "lineas": [{"compra_linea_id": linea_id, "unidades": 401}]}, e["regente"])
    assert r.status_code == 409
    # Ni más de lo que hay en esa ubicación (no queda existencia negativa)
    r = escribir(c, "/compra/devolver", {"compra_id": compra["id"], "motivo": "vencido", "lineas": [
        {"compra_linea_id": linea_id, "unidades": 10, "ubicacion_id": e["ubic"]["GEN"]["id"]}]}, e["regente"])
    assert r.status_code == 409 and "solo hay" in r.json()["message"]
    kardex = datos(post(c, "/inventario/kardex", {"producto_id": e["ibuprofeno"]["id"]}, token=e["regente"]))["movimientos"]
    assert any(m["tipo"] == "devolucion_proveedor" and m["salida"] == 100 for m in kardex)


def test_etiquetas_de_lo_recibido(e):
    etiquetas = datos(post(e["client"], "/compra/etiquetas", {"compra_id": e["compra"]["id"]}, token=e["regente"]))
    assert [x["presentacion"] for x in etiquetas] == ["Caja x50", "Unidad"]
    assert etiquetas[0]["codigo"] and etiquetas[0]["precio"] == 13000
