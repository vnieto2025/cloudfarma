""" Fase 2 · bloque 3: módulo Turnos y arqueos (11-07, boceto 17): cierres, indicadores, faltantes repetidos, ventas del
    turno y exportación; el cajero solo ve sus turnos """
from conftest import post, token_de, empresa_de
from test_caja import caja, datos, post_idem, venta  # noqa: F401 (fixture compartida)


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))
    return datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]


def cerrar_con_faltante(c, faltante):
    """ Cierra el turno abierto del cajero: todo cuadra salvo el efectivo, al que le faltan `faltante` pesos """
    for v in datos(post(c["client"], "/venta/abiertas", token=c["cajero"])):
        datos(post(c["client"], "/venta/descartar", {"venta_id": v["id"], "motivo": "Limpieza de prueba"}, token=c["cajero"]))
    turno = datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]
    # Quien administra turnos ve el esperado aunque el arqueo sea ciego
    resumen = datos(post(c["client"], "/turno/resumen", {"turno_id": turno["id"]}, token=c["regente"]))
    conteos = []
    for m in resumen["metodos"]:
        contado = m["esperado"] - (faltante if m["tipo"] == "efectivo" else 0)
        conteo = {"metodo_pago_id": m["metodo_pago_id"], "contado": contado}
        if m["tipo"] == "efectivo" and contado > 0:
            conteo["billetes"] = {"50": contado // 50} if contado % 50 == 0 else None
            if conteo["billetes"] is None:
                conteo.pop("billetes")
        conteos.append(conteo)
    return datos(post(c["client"], "/turno/cerrar", {"conteos": conteos, "nota": "Prueba de cierre"}, token=c["cajero"]))


def test_cierres_indicadores_y_faltantes_repetidos(caja):
    c = caja
    efectivo = c["metodos"]["Efectivo"]
    for _ in range(3):
        abrir(c)
        datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}],
                                                               [{"metodo_pago_id": efectivo, "valor": 600}]), c["cajero"]))
        cerrado = cerrar_con_faltante(c, 100)
        assert cerrado["estado"] == "cerrado"
    lista = datos(post(c["client"], "/turno/list", token=c["regente"]))
    assert lista["todos"] and len(lista["turnos"]) >= 3
    ultimo = lista["turnos"][0]
    assert ultimo["estado"] == "cerrado" and ultimo["diferencia"] == -100 and ultimo["ventas"] >= 600
    assert ultimo["efectivo_contado"] == ultimo["efectivo_esperado"] - 100 and ultimo["franja"] in ("Mañana", "Tarde", "Noche")
    assert "Efectivo" in ultimo["metodos_con_diferencia"]
    ind = datos(post(c["client"], "/turno/indicadores", token=c["regente"]))
    assert ind["cierres_con_diferencia"] >= 3 and ind["descuadre_mes"] <= -300
    assert ind["repetidos"]["seguidos"] >= 3 and ind["repetidos"]["caja"] == ultimo["caja"]
    # Solo con diferencia
    con_diferencia = datos(post(c["client"], "/turno/list", {"solo_diferencia": True}, token=c["regente"]))["turnos"]
    assert all(t["diferencia"] for t in con_diferencia)
    # Ventas del turno
    ventas = datos(post(c["client"], "/turno/ventas", {"turno_id": ultimo["id"]}, token=c["regente"]))
    assert ventas and ventas[-1]["total"] == 600 and ventas[-1]["documento"].startswith("Comprobante de venta") and "Efectivo" in ventas[-1]["metodos"]
    # Detalle del cierre con el contador de billetes
    detalle = datos(post(c["client"], "/turno/resumen", {"turno_id": ultimo["id"]}, token=c["regente"]))
    fila_efectivo = next(m for m in detalle["metodos"] if m["tipo"] == "efectivo")
    assert fila_efectivo["diferencia"] == -100 and detalle["nota"] == "Prueba de cierre"


def test_turno_abierto_y_permisos(caja):
    c = caja
    abrir(c)
    # El cajero ve sus turnos (y en arqueo ciego no ve el esperado del abierto)
    propios = datos(post(c["client"], "/turno/list", token=c["cajero"]))
    assert not propios["todos"] and all(t["cajero"] == propios["turnos"][0]["cajero"] for t in propios["turnos"])
    abierto = next(t for t in propios["turnos"] if t["estado"] == "abierto")
    if abierto["ciego"]:
        assert abierto["efectivo_esperado"] is None
    ind = datos(post(c["client"], "/turno/indicadores", token=c["regente"]))
    assert ind["cajas_abiertas"] >= 1 and any(":" in x for x in ind["abiertas_detalle"])
    # El contador (reportes) ve todo pero no cierra turnos ajenos
    la_salud = empresa_de("admin@lasalud.demo")[0]
    contador = token_de(c["client"], "contador@demo.co", empresa_id=la_salud)
    assert datos(post(c["client"], "/turno/list", token=contador))["todos"]
    # Bodega no entra
    bodega = token_de(c["client"], "bodega@lasalud.demo")
    assert post(c["client"], "/turno/list", token=bodega).status_code == 403
    # Una sede que no es del usuario
    otra = datos(post(c["client"], "/sede/list", token=token_de(c["client"], "admin@sanjorge.demo")))[0]["id"]
    assert post(c["client"], "/turno/list", {"sede_id": otra}, token=c["regente"]).status_code == 403


def test_exportar_turnos(caja):
    c = caja
    r = c["client"].post("/turno/exportar", json={}, headers={"accept": "application/json", "Authorization": f"Bearer {c['regente']}"})
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert r.content[:2] == b"PK"
