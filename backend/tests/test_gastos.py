""" Fase 3, bloque 5 (F3-01): gastos, caja menor, anular un cierre de turno y descuento al total (11-08, RN-GAS-01/02, RN-TUR-06) """
import base64
import uuid
from sqlalchemy import text
from conftest import post, codigo_totp
from Config.db import admin_engine
from test_caja import caja, datos, error, codigo, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)

PDF = base64.b64encode(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n").decode()


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def cerrar_cuadrado(c, token=None, turno_id=None):
    """ Cierra contando exactamente lo esperado de cada método """
    cuerpo = {"turno_id": turno_id} if turno_id else {}
    resumen = datos(post(c["client"], "/turno/resumen", cuerpo, token=token or c["cajero"]))
    conteos = [{"metodo_pago_id": m["metodo_pago_id"], "contado": m["esperado"]} for m in resumen["metodos"] if m["esperado"]]
    return datos(post(c["client"], "/turno/cerrar", {**cuerpo, "conteos": conteos}, token=token or c["cajero"]))


def categoria(c, nombre="Transporte"):
    filas = datos(post(c["client"], "/gasto/categorias", token=c["regente"]))
    return next(f["id"] for f in filas if f["nombre"] == nombre)


def efectivo_esperado(c):
    resumen = datos(post(c["client"], "/turno/resumen", token=c["cajero"]))
    return next(m for m in resumen["metodos"] if m["nombre"] == "Efectivo")


def test_gasto_desde_la_caja_baja_el_esperado_del_cierre(caja):
    c = caja
    abrir(c)
    m = c["metodos"]
    datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Blíster x10"], "cantidad": 2}],
                                                           [{"metodo_pago_id": m["Efectivo"], "valor": 5600}]), c["cajero"]))
    antes = efectivo_esperado(c)["esperado"]
    cuerpo = {"categoria_id": categoria(c), "concepto": "Domicilio de pedido urgente", "valor": 3000, "origen": "caja"}
    # El cajero no paga desde el banco ni desde la caja menor
    assert error(post_idem(c["client"], "/gasto/registrar", {**cuerpo, "origen": "caja_menor"}, c["cajero"]), 403)
    # Más de lo que hay en el cajón no sale
    assert "no alcanza" in error(post_idem(c["client"], "/gasto/registrar", {**cuerpo, "valor": antes + 1, "soporte": {"archivo": PDF}},
                                         c["cajero"]), 409)
    gasto = datos(post_idem(c["client"], "/gasto/registrar", cuerpo, c["cajero"]))
    assert gasto["sin_soporte"] is True  # bajo el umbral el soporte es solo recomendado
    efectivo = efectivo_esperado(c)
    assert efectivo["esperado"] == antes - 3000 and efectivo["gastos"] == 3000
    # El cierre cuadra contando lo que de verdad quedó en el cajón (RN-GAS-01)
    cerrado = cerrar_cuadrado(c)
    efectivo = next(x for x in cerrado["metodos"] if x["nombre"] == "Efectivo")
    assert efectivo["contado"] == antes - 3000 and efectivo["diferencia"] == 0
    # Con el turno cerrado el gasto ya no se anula: el cierre no se edita
    r = post(c["client"], "/gasto/anular", {"gasto_id": gasto["id"], "motivo": "Se registró dos veces"}, token=c["regente"])
    assert "ya se cerró" in error(r, 409)
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT valor FROM movimiento_caja WHERE gasto_id = :g"), {"g": gasto["id"]}).scalar() == -3000


def test_soporte_obligatorio_sobre_el_valor_configurado(caja):
    c = caja
    banco = datos(post_idem(c["client"], "/cartera/guardar_cuenta", {"nombre": f"Banco gastos {uuid.uuid4().hex[:5]}", "tipo": "corriente",
                                                                     "saldo_inicial": 1_000_000, "motivo": "Saldo del extracto"}, c["regente"]))["id"]
    concepto = f"Arriendo local {uuid.uuid4().hex[:5]}"
    cuerpo = {"categoria_id": categoria(c, "Arriendo"), "concepto": concepto, "valor": 150_000, "origen": "banco", "cuenta_bancaria_id": banco}
    r = post_idem(c["client"], "/gasto/registrar", cuerpo, c["regente"])
    assert r.status_code == 400 and r.json()["data"]["codigo"] == "soporte_obligatorio" and r.json()["data"]["desde"] == 100_000
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM gasto WHERE concepto = :c"), {"c": concepto}).scalar() == 0
    gasto = datos(post_idem(c["client"], "/gasto/registrar", {**cuerpo, "soporte": {"archivo": PDF, "nombre": "factura.pdf"}}, c["regente"]))
    assert gasto["sin_soporte"] is False
    assert datos(post(c["client"], "/gasto/soporte", {"gasto_id": gasto["id"]}, token=c["regente"]))["tipo"] == "pdf"
    cuentas = datos(post(c["client"], "/cartera/bancos", token=c["regente"]))["cuentas"]
    assert next(x for x in cuentas if x["id"] == banco)["saldo"] == 850_000
    filas = datos(post(c["client"], "/gasto/list", {"filtro": "banco", "q": concepto}, token=c["regente"]))["gastos"]
    assert len(filas) == 1 and filas[0]["soporte"] == "pdf" and filas[0]["pagado_desde"].startswith("Banco gastos")
    # Anular devuelve el dinero al banco
    datos(post(c["client"], "/gasto/anular", {"gasto_id": gasto["id"], "motivo": "Pago duplicado"}, token=c["regente"]))
    cuentas = datos(post(c["client"], "/cartera/bancos", token=c["regente"]))["cuentas"]
    assert next(x for x in cuentas if x["id"] == banco)["saldo"] == 1_000_000
    assert "ya está anulado" in error(post(c["client"], "/gasto/anular", {"gasto_id": gasto["id"], "motivo": "Otra vez"}, token=c["regente"]), 409)


def test_caja_menor_fondo_igual_a_gastado_mas_saldo(caja):
    c = caja
    t = c["regente"]
    panel = datos(post(c["client"], "/gasto/guardar_caja_menor", {"fondo": 500_000}, token=t))
    base = panel["saldo"]
    assert panel["fondo"] == 500_000 and panel["fondo"] == panel["gastado"] + panel["saldo"]
    aseo = categoria(c, "Aseo y cafetería")
    uno = datos(post_idem(c["client"], "/gasto/registrar", {"categoria_id": aseo, "concepto": "Café y azúcar", "valor": 40_000,
                                                            "origen": "caja_menor"}, t))
    dos = datos(post_idem(c["client"], "/gasto/registrar", {"categoria_id": aseo, "concepto": "Bolsas de basura", "valor": 25_000,
                                                            "origen": "caja_menor"}, t))
    # El cajero necesita supervisor para anular; el regente lo hace directo
    r = post(c["client"], "/gasto/anular", {"gasto_id": dos["id"], "motivo": "No se compró"}, token=c["cajero"])
    assert r.status_code == 403
    datos(post(c["client"], "/gasto/anular", {"gasto_id": dos["id"], "motivo": "No se compró"}, token=t))
    resumen = datos(post(c["client"], "/gasto/resumen", token=t))
    menor = resumen["caja_menor"]
    assert menor["saldo"] == base - 40_000 and menor["fondo"] == menor["gastado"] + menor["saldo"]
    assert any(x["categoria"] == "Aseo y cafetería" and x["valor"] >= 40_000 for x in resumen["por_categoria"])
    # No se gasta más de lo que tiene
    r = post_idem(c["client"], "/gasto/registrar", {"categoria_id": aseo, "concepto": "Cafetera", "valor": menor["saldo"] + 1, "origen": "caja_menor",
                                                     "soporte": {"archivo": PDF}}, t)
    assert "no alcanza" in error(r, 409)
    # Reembolsar desde el banco: vuelve a su fondo y sale del banco lo gastado
    banco = datos(post_idem(c["client"], "/cartera/guardar_cuenta", {"nombre": f"Banco menor {uuid.uuid4().hex[:5]}", "tipo": "ahorros",
                                                                     "saldo_inicial": 300_000, "motivo": "Saldo"}, t))["id"]
    lleno = datos(post_idem(c["client"], "/gasto/reembolsar", {"origen": "banco", "cuenta_bancaria_id": banco}, t))
    assert lleno["saldo"] == lleno["fondo"] == 500_000 and lleno["gastado"] == 0 and lleno["ultimo_reembolso"]["valor"] == menor["gastado"]
    cuentas = datos(post(c["client"], "/cartera/bancos", token=t))["cuentas"]
    assert next(x for x in cuentas if x["id"] == banco)["saldo"] == 300_000 - menor["gastado"]
    assert "completa" in error(post_idem(c["client"], "/gasto/reembolsar", {"origen": "banco", "cuenta_bancaria_id": banco}, t), 409)
    assert uno["id"]


def test_anular_un_cierre_solo_el_administrador_con_doble_factor(caja):
    c = caja
    abrir(c)
    cerrado = cerrar_cuadrado(c)
    cuerpo = {"turno_id": cerrado["id"], "motivo": "Se contó mal el datáfono"}
    # El regente no puede (RN-TUR-06)
    r = post(c["client"], "/turno/anular_cierre", {**cuerpo, "codigo": "123456"}, token=c["regente"])
    assert r.status_code == 403
    # El administrador, solo con un código válido
    r = post(c["client"], "/turno/anular_cierre", {**cuerpo, "codigo": "000000"}, token=c["admin"])
    assert r.status_code == 401 and r.json()["data"]["codigo"] == "codigo_2fa"
    anulado = datos(post(c["client"], "/turno/anular_cierre", {**cuerpo, "codigo": codigo_totp("admin@lasalud.demo")}, token=c["admin"]))
    assert anulado["estado"] == "por_cerrar" and anulado["cerrado_en"] is None
    assert len(anulado["anulaciones"]) == 1 and anulado["anulaciones"][0]["motivo"] == cuerpo["motivo"]
    assert all(m["contado"] is None for m in anulado["metodos"])
    # Se vuelve a cerrar; el cierre anulado queda en el historial
    otra_vez = cerrar_cuadrado(c, token=c["admin"], turno_id=cerrado["id"])
    assert otra_vez["estado"] == "cerrado" and len(otra_vez["anulaciones"]) == 1
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT count(*) FROM arqueo WHERE turno_id = :t"), {"t": cerrado["id"]}).scalar()
    assert filas == 2 * len([m for m in otra_vez["metodos"] if m["contado"] is not None])
    # Un turno abierto no tiene cierre que anular
    abierto = datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))
    r = post(c["client"], "/turno/anular_cierre", {"turno_id": abierto["id"], "motivo": "Todavía abierto",
                                                   "codigo": codigo_totp("admin@lasalud.demo")}, token=c["admin"])
    assert "turno cerrado" in error(r, 409)


def test_descuento_al_total_se_reparte_sin_perder_pesos_y_se_devuelve_proporcional(caja):
    c = caja
    abrir(c)
    m = c["metodos"]
    lineas = [{"presentacion_id": c["pres"]["Blíster x10"], "cantidad": 1}, {"presentacion_id": c["tubo"], "cantidad": 1}]
    # $1.001 sobre $41.300: 2800 → 67,86 y 38500 → 933,14; el peso que falta va al residuo mayor
    cot = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas, "descuento_total": {"tipo": "valor", "valor": 1001}}, token=c["cajero"]))
    assert [l["descuento_total"] for l in cot["lineas"]] == [68, 933]
    assert cot["descuento_total"] == 1001 and cot["total"] == 41300 - 1001 == sum(l["total"] for l in cot["lineas"])
    assert cot["requiere"] == []
    # Sobre el umbral (10 %) pide el mismo supervisor que el descuento por línea
    alto = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas, "descuento_total": {"tipo": "porcentaje", "valor": 15}}, token=c["cajero"]))
    assert alto["requiere"] == ["caja.descuento_manual"] and sum(l["descuento_total"] for l in alto["lineas"]) == alto["descuento_total"] == 6195
    # Sin motivo no se cobra
    cuerpo = venta(c, lineas, [{"metodo_pago_id": m["Efectivo"], "valor": 40299}], descuento_total={"tipo": "valor", "valor": 1001},
                   total_esperado=40299)
    r = post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"])
    assert r.status_code == 400 and r.json()["data"]["codigo"] == "motivo_descuento"
    cuerpo["descuento_total"]["motivo"] = "Cliente frecuente"
    v = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"]))
    assert v["total"] == 40299
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT descuento, total FROM venta_linea WHERE venta_id = :v ORDER BY numero"), {"v": v["venta_id"]}).all()
    assert [tuple(f) for f in filas] == [(68, 2732), (933, 37567)] and sum(f[1] for f in filas) == 40299
    # Devolver el tubo reembolsa lo que se pagó por él, con su parte del descuento
    detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
    tubo = next(l for l in detalle["lineas"] if l["presentacion"] == "Tubo")
    cuerpo = {"venta_id": v["venta_id"], "motivo": "desistio", "lineas": [{"venta_linea_id": tubo["id"], "unidades": 1, "apto": True}]}
    token = autorizar(c["client"], c["cajero"], "caja.devolucion", "venta", v["venta_id"])
    d = datos(post_idem(c["client"], "/devolucion/confirmar", cuerpo, c["cajero"], autorizacion=token))
    assert d["total"] == 37567 and sum(x["valor"] for x in d["reembolsos"]) == 37567
