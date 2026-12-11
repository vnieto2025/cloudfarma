""" Fase 3, bloque 3 (F3-01): clientes, ventas a crédito, abonos y saldo a favor (11-01, 11-02, RN-CRE-01 a 04, RN-CLI-03) """
import base64
import uuid
from datetime import date, timedelta
from types import SimpleNamespace
import pytest
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from Utils.creditos import estado, sumar_meses
from Utils.tools import fecha_local
from test_caja import caja, datos, error, codigo, post_idem, autorizar, venta, huella_venta  # noqa: F401 (fixture compartida)

HOY = fecha_local()


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def cliente(c, cupo=0, **extra):
    doc = str(10_000_000 + uuid.uuid4().int % 89_999_999)
    creado = datos(post(c["client"], "/cliente/save", {"tipo_documento": "CC", "documento": doc, "nombre": f"Cliente crédito {doc}",
                                                       "telefono": "3001234567", "cupo_credito": cupo, **extra}, token=c["regente"]))
    return creado


def a_credito(c, cliente_id, lineas, valor, plan=None, token=None, autorizacion=None, otros=()):
    cuerpo = venta(c, lineas, [*otros, {"metodo_pago_id": c["metodos"]["Crédito a cliente"], "valor": valor}], cliente_id=cliente_id,
                   credito=plan or {"plan": "cuotas", "cuotas": 3, "periodicidad": "mensual"})
    return post_idem(c["client"], "/venta/finalizar", cuerpo, token or c["cajero"], autorizacion=autorizacion)


def credito_de(c, cliente_id):
    return datos(post(c["client"], "/credito/de_cliente", {"cliente_id": cliente_id}, token=c["cajero"]))


# ---------- Estado calculado ----------

def test_estado_del_credito_por_cuotas():
    c = SimpleNamespace(total=30000)
    hoy = date(2026, 12, 11)
    cuotas = [SimpleNamespace(numero=i, valor=10000, vence_en=d) for i, d in
              ((1, hoy - timedelta(days=5)), (2, hoy + timedelta(days=3)), (3, hoy + timedelta(days=33)))]
    assert estado(c, cuotas, 0, hoy)["estado"] == "en_mora" and estado(c, cuotas, 0, hoy)["dias_mora"] == 5
    # Lo abonado cubre las cuotas en orden: la vencida queda pagada y la próxima vence esta semana
    e = estado(c, cuotas, 12000, hoy)
    assert e["estado"] == "vence_semana" and e["saldo"] == 18000 and e["proxima"]["numero"] == 2 and e["proxima"]["pendiente"] == 8000
    assert [q["estado"] for q in e["cuotas"]] == ["pagada", "parcial", "pendiente"]
    assert estado(c, cuotas, 20000, hoy)["estado"] == "al_dia"
    assert estado(c, cuotas, 30000, hoy)["estado"] == "pagado" and estado(c, cuotas, 30000, hoy)["proxima"] is None
    assert sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)


# ---------- Venta a crédito ----------

def test_venta_a_credito_con_cupo_y_supervisor(caja):
    c = caja
    abrir(c)
    tubo = [{"presentacion_id": c["tubo"], "cantidad": 1}]
    # El cajero no asigna cupos
    r = post(c["client"], "/cliente/save", {"tipo_documento": "CC", "documento": "71234999", "nombre": "Sin permiso", "cupo_credito": 10},
             token=c["cajero"])
    assert r.status_code == 403
    m = cliente(c, cupo=50000)
    # Sin cliente no hay crédito
    r = post_idem(c["client"], "/venta/finalizar", venta(c, tubo, [{"metodo_pago_id": c["metodos"]["Crédito a cliente"], "valor": 38500}]),
                  c["cajero"])
    assert r.status_code == 409 and codigo(r) == "falta_cliente"
    # Sin conexión tampoco (el cupo se valida en el servidor)
    r = post_idem(c["client"], "/venta/finalizar", venta(c, tubo, [{"metodo_pago_id": c["metodos"]["Crédito a cliente"], "valor": 38500}],
                                                         cliente_id=m["id"], sin_conexion=True, vendida_en=f"{HOY}T10:00:00-05:00"), c["cajero"])
    assert r.status_code == 409 and "sin conexión" in r.json()["message"]

    hecha = datos(a_credito(c, m["id"], tubo, 38500))
    assert hecha["credito"]["total"] == 38500 and hecha["credito"]["plan"] == "3 cuotas mensual" and hecha["credito"]["cuotas"] == 3
    with admin_engine.begin() as con:
        cuotas = con.execute(text("SELECT q.numero, q.valor, q.vence_en FROM cuota q JOIN credito c ON c.id = q.credito_id "
                                  "WHERE c.venta_id = :v ORDER BY q.numero"), {"v": hecha["venta_id"]}).all()
        dinero = con.execute(text("SELECT count(*) FROM movimiento_caja WHERE venta_id = :v"), {"v": hecha["venta_id"]}).scalar()
        # El crédito no se edita (RN-CRE-01)
        with pytest.raises(Exception):
            con.execute(text("UPDATE credito SET total = 1 WHERE venta_id = :v"), {"v": hecha["venta_id"]})
    assert [q.valor for q in cuotas] == [12833, 12833, 12834] and cuotas[0].vence_en == sumar_meses(HOY, 1)
    # El crédito no es dinero de la caja
    assert dinero == 0
    info = credito_de(c, m["id"])
    assert info["usado"] == 38500 and info["disponible"] == 11500 and len(info["creditos"]) == 1

    # Pasarse del cupo pide supervisor (RN-CRE-04)
    r = a_credito(c, m["id"], tubo, 38500)
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    token = autorizar(c["client"], c["cajero"], "creditos.exceder_cupo")
    datos(a_credito(c, m["id"], tubo, 38500, autorizacion=token))
    assert credito_de(c, m["id"])["usado"] == 77000

    # Abonos libres con fecha límite y pago mixto (una parte en efectivo)
    otra = cliente(c, cupo=100000)
    hecha = datos(a_credito(c, otra["id"], tubo, 30000, plan={"plan": "libre", "vence_en": str(HOY + timedelta(days=15))},
                            otros=[{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 8500}]))
    assert hecha["credito"]["plan"] == "Abonos libres" and hecha["credito"]["vence_en"] == str(HOY + timedelta(days=15))
    # El interés está apagado por defecto
    r = a_credito(c, otra["id"], tubo, 38500, plan={"plan": "cuotas", "cuotas": 2, "periodicidad": "quincenal", "interes_pct": "2,5"})
    assert r.status_code == 400 and "interés" in r.json()["message"]


def test_abonos_en_caja_cuadran_y_se_anulan_sin_borrarse(caja):
    c = caja
    abrir(c)
    m = cliente(c, cupo=100000)
    hecha = datos(a_credito(c, m["id"], [{"presentacion_id": c["tubo"], "cantidad": 1}], 38500))
    credito_id = credito_de(c, m["id"])["creditos"][0]["id"]
    antes = {x["nombre"]: x for x in datos(post(c["client"], "/turno/resumen", token=c["cajero"]))["metodos"]}
    assert "Crédito a cliente" not in antes and "Saldo a favor" not in antes  # no se cuentan en el arqueo

    # Más que el saldo: no
    r = post_idem(c["client"], "/credito/abonar", {"credito_id": credito_id, "valor": 40000, "metodo_pago_id": c["metodos"]["Efectivo"],
                                                   "desde_caja": True}, c["cajero"])
    assert r.status_code == 409
    abono = datos(post_idem(c["client"], "/credito/abonar", {"credito_id": credito_id, "valor": 10000, "metodo_pago_id": c["metodos"]["Efectivo"],
                                                             "desde_caja": True}, c["cajero"]))
    assert abono["saldo"] == 28500 and abono["abrir_cajon"] and "/a/" in abono["enlace"] and "COMPROBANTE DE ABONO" in abono["comprobante"]["texto"]
    despues = {x["nombre"]: x for x in datos(post(c["client"], "/turno/resumen", token=c["cajero"]))["metodos"]}
    # El abono en caja cuadra en el arqueo: el efectivo esperado sube lo abonado
    assert despues["Efectivo"]["esperado"] - antes["Efectivo"]["esperado"] == 10000 and despues["Efectivo"]["abonos"] == 10000
    # Comprobante público del abono
    token_publico = abono["enlace"].rsplit("/a/", 1)[1]
    publico = datos(c["client"].post("/comprobante/abono", json={"token": token_publico}, headers={"accept": "application/json"}))
    assert publico["valor"] == 10000 and publico["saldo"] == 28500

    # Anular: el cajero necesita supervisor; el abono no se borra y el dinero sale del turno abierto (RN-CRE-03)
    r = post(c["client"], "/credito/anular_abono", {"abono_id": abono["abono_id"], "motivo": "Se registró dos veces"}, token=c["cajero"])
    assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
    token = autorizar(c["client"], c["cajero"], "creditos.anular_abono", "abono", abono["abono_id"])
    r = c["client"].post("/credito/anular_abono", json={"abono_id": abono["abono_id"], "motivo": "Se registró dos veces"},
                         headers={"accept": "application/json", "Authorization": f"Bearer {c['cajero']}", "X-Autorizacion": token})
    detalle = datos(r)
    assert detalle["saldo"] == 38500 and detalle["abonos"][0]["anulado"] and detalle["abonos"][0]["anulacion"]["motivo"] == "Se registró dos veces"
    final = {x["nombre"]: x for x in datos(post(c["client"], "/turno/resumen", token=c["cajero"]))["metodos"]}
    assert final["Efectivo"]["esperado"] == antes["Efectivo"]["esperado"]
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM abono WHERE id = :a"), {"a": abono["abono_id"]}).scalar() == 1
        with pytest.raises(Exception):
            con.execute(text("DELETE FROM abono WHERE id = :a"), {"a": abono["abono_id"]})
    # Dos veces no
    r = post(c["client"], "/credito/anular_abono", {"abono_id": abono["abono_id"], "motivo": "Otra vez"}, token=c["regente"])
    assert r.status_code == 409

    # Desde el módulo: queda el abono sin tocar la caja. El saldo es siempre la venta menos los abonos válidos
    datos(post_idem(c["client"], "/credito/abonar", {"credito_id": credito_id, "valor": 38500, "metodo_pago_id": c["metodos"]["Nequi"]},
                    c["regente"]))
    lista = datos(post(c["client"], "/credito/list", {"cliente_id": m["id"]}, token=c["regente"]))
    assert lista["creditos"][0]["estado"] == "pagado" and lista["creditos"][0]["saldo"] == 0 and lista["creditos"][0]["venta"]
    assert datos(post(c["client"], "/credito/list", {"filtro": "pagados"}, token=c["regente"]))["total"] >= 1
    assert hecha["venta_id"] == lista["creditos"][0]["venta_id"]
    r = post(c["client"], "/credito/exportar", {}, token=c["regente"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")


# ---------- Saldo a favor y devoluciones ----------

def devolver(c, cuerpo):
    token = autorizar(c["client"], c["cajero"], "caja.devolucion", "venta", cuerpo["venta_id"])
    return post_idem(c["client"], "/devolucion/confirmar", cuerpo, c["cajero"], autorizacion=token)


def test_devolucion_a_saldo_a_favor_y_venta_con_el_saldo(caja):
    c = caja
    abrir(c)
    m = cliente(c)
    blister = [{"presentacion_id": c["pres"]["Blíster x10"], "cantidad": 1}]
    v = datos(post_idem(c["client"], "/venta/finalizar", venta(c, blister, [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 2800}],
                                                               cliente_id=m["id"]), c["cajero"]))
    detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
    linea = detalle["lineas"][0]
    hecha = datos(devolver(c, {"venta_id": v["venta_id"], "motivo": "desistio", "medio": "saldo_favor",
                               "lineas": [{"venta_linea_id": linea["id"], "unidades": 10, "apto": True}]}))
    assert hecha["reembolsos"][0]["tipo"] == "saldo_favor" and not hecha["abrir_cajon"]
    assert credito_de(c, m["id"])["saldo_favor"] == 2800
    # Más saldo del que tiene: no
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 1}], [
        {"metodo_pago_id": c["metodos"]["Saldo a favor"], "valor": 5000}, {"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 33500}],
        cliente_id=m["id"]), c["cajero"])
    assert r.status_code == 409 and codigo(r) == "saldo_insuficiente"
    # Hacer venta con el saldo: queda en cero
    datos(post_idem(c["client"], "/venta/finalizar", venta(c, blister, [{"metodo_pago_id": c["metodos"]["Saldo a favor"], "valor": 2800}],
                                                           cliente_id=m["id"]), c["cajero"]))
    assert credito_de(c, m["id"])["saldo_favor"] == 0
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM saldo_favor WHERE cliente_id = :c"), {"c": m["id"]}).scalar() == 2
    # Sin cliente no hay saldo a favor
    v2 = datos(post_idem(c["client"], "/venta/finalizar", venta(c, blister, [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 2800}]),
                         c["cajero"]))
    d2 = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v2["venta_id"]}, token=c["cajero"]))
    r = devolver(c, {"venta_id": v2["venta_id"], "motivo": "desistio", "medio": "saldo_favor",
                     "lineas": [{"venta_linea_id": d2["lineas"][0]["id"], "unidades": 1, "apto": True}]})
    assert r.status_code == 409


def test_devolucion_de_venta_a_credito_baja_el_saldo(caja):
    c = caja
    abrir(c)
    m = cliente(c, cupo=100000)
    v = datos(a_credito(c, m["id"], [{"presentacion_id": c["pres"]["Blíster x10"], "cantidad": 2}], 5600))
    detalle = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v["venta_id"]}, token=c["cajero"]))
    assert detalle["credito_venta"]["saldo"] == 5600
    linea = detalle["lineas"][0]
    # Se debe: no se devuelve en efectivo
    r = devolver(c, {"venta_id": v["venta_id"], "motivo": "desistio", "medio": "efectivo",
                     "lineas": [{"venta_linea_id": linea["id"], "unidades": 10, "apto": True}]})
    assert r.status_code == 409
    datos(devolver(c, {"venta_id": v["venta_id"], "motivo": "desistio", "lineas": [{"venta_linea_id": linea["id"], "unidades": 10, "apto": True}]}))
    info = credito_de(c, m["id"])
    assert info["usado"] == 2800 and info["saldo_favor"] == 0
    # Otra compra en efectivo que se devuelve como abono a ese crédito
    v2 = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}],
                                                                [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 600}], cliente_id=m["id"]),
                         c["cajero"]))
    d2 = datos(post(c["client"], "/devolucion/buscar", {"venta_id": v2["venta_id"]}, token=c["cajero"]))
    assert d2["creditos_cliente"][0]["saldo"] == 2800
    datos(devolver(c, {"venta_id": v2["venta_id"], "motivo": "desistio", "medio": "abono_credito", "credito_id": d2["creditos_cliente"][0]["id"],
                       "lineas": [{"venta_linea_id": d2["lineas"][0]["id"], "unidades": 2, "apto": True}]}))
    assert credito_de(c, m["id"])["usado"] == 2200


# ---------- Clientes ----------

def test_historial_de_formulas_restringido_y_auditado(caja):
    c = caja
    m = cliente(c)
    assert post(c["client"], "/cliente/formulas", {"cliente_id": m["id"]}, token=c["cajero"]).status_code == 403
    assert datos(post(c["client"], "/cliente/formulas", {"cliente_id": m["id"]}, token=c["regente"])) == []
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'cliente.formulas.consultar' AND entidad_id = :c"),
                           {"c": m["id"]}).scalar() == 1
    panel = datos(post(c["client"], "/cliente/detalle", {"cliente_id": m["id"]}, token=c["cajero"]))
    assert panel["puede_ver_formulas"] is False and "compras_anio" in panel


def test_lista_de_clientes_enmascarada_y_tipos(caja):
    c = caja
    m = cliente(c, cupo=10000)
    lista = datos(post(c["client"], "/cliente/list", {"q": m["documento"]}, token=c["cajero"]))
    fila = next(f for f in lista["clientes"] if f["id"] == m["id"])
    assert fila["documento"] == f"{m['documento'][:2]}•••{m['documento'][-3:]}" and fila["telefono"] == "300•••4567"
    assert fila["lista"] == "Público general" and fila["datos"] == "sin_autorizacion"
    assert {"registrados", "con_autorizacion", "activos_mes", "con_credito", "saldo_favor", "promociones_pct"} <= set(lista["indicadores"])
    # Los tipos de cliente son listas de precios (RN-CLI-04)
    listas = {l["nombre"] for l in datos(post(c["client"], "/cliente/opciones", token=c["cajero"]))["listas"]}
    assert {"Público general", "Adulto mayor", "Convenio empresa", "Mayorista"} <= listas
    convenio = datos(post(c["client"], "/cliente/list", {"filtro": "convenio"}, token=c["regente"]))
    assert all(f["lista"] == "Convenio empresa" for f in convenio["clientes"])


def test_importar_clientes_con_reporte_de_errores(caja):
    c = caja
    doc1, doc2 = (str(20_000_000 + uuid.uuid4().int % 9_999_999) for _ in range(2))
    csv = ("Tipo de documento;Documento;Nombre;Teléfono;Correo;Tipo de cliente;Cupo de crédito;Autoriza comprobante digital\n"
           f"CC;{doc1};Ana Importada;3005550000;ana@correo.co;Adulto mayor;50000;Sí\n"
           f"CC;{doc2};;3005550001;no-es-correo;Inventado;;tal vez\n"
           f"CC;{doc1};Ana Repetida;;;;;\n")
    cuerpo = {"archivo": base64.b64encode(csv.encode("utf-8")).decode(), "nombre": "clientes.csv"}
    assert post(c["client"], "/cliente/importar_revisar", cuerpo, token=c["cajero"]).status_code == 403
    revision = datos(post(c["client"], "/cliente/importar_revisar", cuerpo, token=c["regente"]))
    assert revision["filas"] == 3 and revision["correctas"] == 1 and revision["con_error"] == 2
    columnas = {e["columna"] for e in revision["errores"] if e["fila"] == 3}
    assert {"Nombre", "Correo", "Tipo de cliente", "Autoriza comprobante digital"} <= columnas
    assert any("repetido" in e["motivo"] for e in revision["errores"] if e["fila"] == 4)
    hecho = datos(post(c["client"], "/cliente/importar", cuerpo, token=c["regente"]))
    assert hecho["creados"] == 1
    ana = datos(post(c["client"], "/cliente/buscar", {"documento": doc1}, token=c["regente"]))["clientes"][0]
    assert ana["lista"] == "Adulto mayor" and ana["cupo_credito"] == 50000 and ana["autoriza_comprobante"]
    # Volver a importar no duplica
    otra = datos(post(c["client"], "/cliente/importar_revisar", cuerpo, token=c["regente"]))
    assert otra["correctas"] == 0
