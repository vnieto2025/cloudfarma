""" Fase 2 · bloque 5: facturación electrónica con el proveedor simulado (F2-00 §5, §6, §8, §9, §10 y pruebas §14).
    Las pruebas van en orden: configurar, cambiar a POS electrónico, contingencia, rechazo, demora, rangos, y volver a Básico """
import json
import threading
import uuid
from datetime import timedelta
import pytest
from sqlalchemy import text
from conftest import post, token_de, codigo_totp
from Config.db import admin_engine, SessionLocal
from Utils.contexto import fijar_empresa
from Utils.tools import fecha_local, nuevo_id
from Utils.parametros import invalidar
from Utils import emision
from Utils.facturacion import siguiente_numero
from Utils.conectores import simulado
from test_caja import caja, datos, error, codigo, post_idem, venta  # noqa: F401 (fixture compartida)

HOY = fecha_local()
CLAVE_API = "secreta-" + uuid.uuid4().hex[:8]
ESTADO = {}


def empresa(c):
    with admin_engine.begin() as con:
        return con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()


def procesar(c, todos=True):
    db = SessionLocal()
    try:
        fijar_empresa(db, empresa(c))
        return emision.procesar_pendientes(db, empresa(c), todos=todos)
    finally:
        db.close()


def conector(c, comportamiento="validado", clave=CLAVE_API):
    return post(c["client"], "/facturacion/conector", {"conector": "simulado", "credenciales": {"clave_api": clave, "comportamiento": comportamiento}},
                token=c["admin"])


def documento_de(venta_id):
    with admin_engine.begin() as con:
        return con.execute(text("SELECT id, tipo, estado, numero, cufe_cude, en_contingencia_desde, ultimo_mensaje, prefijo, intentos, "
                                "proximo_intento_en, modo FROM documento_venta WHERE venta_id = :v AND documento_origen_id IS NULL"),
                           {"v": venta_id}).mappings().one()


def vender(c, cantidad=1, **extra):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))
    return datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": cantidad}],
                                                                  [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300 * cantidad}], **extra),
                           c["cajero"]))


def numeracion(c, sede_id, tipo, prefijo, desde, hasta, **extra):
    cuerpo = {"sede_id": sede_id, "tipo": tipo, "prefijo": prefijo, "desde": desde, "hasta": hasta, "resolucion_numero": "18764000000001",
              "resolucion_fecha": str(HOY - timedelta(days=10)), "vigente_desde": str(HOY - timedelta(days=10)),
              "vigente_hasta": str(HOY + timedelta(days=365)), **extra}
    return post(c["client"], "/facturacion/numeracion_save", cuerpo, token=c["admin"])


# ---------- Configurar y cambiar de modo (§9, §14.11, §14.14) ----------

def test_configurar_proveedor_y_cambiar_a_pos(caja):
    c = caja
    sede_id = datos(post(c["client"], "/sede/list", token=c["admin"]))[0]["id"]
    ESTADO["sede_id"] = sede_id
    # Solo el administrador cambia el modo
    assert post(c["client"], "/facturacion/modo", {"modo": "pos_electronico"}, token=c["regente"]).status_code == 403
    cfg = datos(post(c["client"], "/facturacion/config", token=c["admin"]))
    pos = next(m for m in cfg["modos"] if m["codigo"] == "pos_electronico")
    assert any("proveedor" in r for r in pos["requisitos"]) and any("numeración" in r for r in pos["requisitos"])

    # Credenciales: se guardan cifradas y nunca vuelven
    assert datos(conector(c, clave="incorrecta"))["credenciales_configuradas"]
    r = post(c["client"], "/facturacion/probar", token=c["admin"])
    assert r.status_code == 409 and codigo(r) == "credenciales_invalidas"
    datos(conector(c))
    datos(post(c["client"], "/facturacion/probar", token=c["admin"]))
    respuesta = post(c["client"], "/facturacion/config", token=c["admin"]).text
    assert CLAVE_API not in respuesta
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM auditoria WHERE despues::text LIKE :c OR antes::text LIKE :c"), {"c": f"%{CLAVE_API}%"}).scalar() == 0
        cifradas = con.execute(text("SELECT credenciales_cifradas FROM config_facturacion WHERE empresa_id = :e"), {"e": empresa(c)}).scalar()
        assert CLAVE_API.encode() not in bytes(cifradas)

    # Numeraciones DIAN: completas y sin cruzarse
    assert "resolución" in error(numeracion(c, sede_id, "factura", "FE", 1, 100, resolucion_numero=None))
    datos(numeracion(c, sede_id, "tiquete_pos", "POS", 1, 5000))
    datos(numeracion(c, sede_id, "factura", "FE", 1, 4))
    assert "cruza" in error(numeracion(c, sede_id, "factura", "FE", 3, 50), 409)

    # Documentos que otras pruebas dejaron sin enviar: se transmiten antes de cambiar el modo
    procesar(c)
    sin_enviar = [r for r in datos(post(c["client"], "/facturacion/config", token=c["admin"]))["modos"] if r["codigo"] == "pos_electronico"][0]["requisitos"]
    assert not any("sin transmitir" in r for r in sin_enviar), sin_enviar

    cambio = {"modo": "pos_electronico", "motivo": "Pasamos a facturación electrónica"}
    assert error(post(c["client"], "/facturacion/modo", {**cambio, "codigo": "000000"}, token=c["admin"]), 401)
    assert "motivo" in error(post(c["client"], "/facturacion/modo", {**cambio, "motivo": "x", "codigo": codigo_totp("admin@lasalud.demo")}, token=c["admin"]))
    datos(post(c["client"], "/facturacion/modo", {**cambio, "codigo": codigo_totp("admin@lasalud.demo")}, token=c["admin"]))
    cfg = datos(post(c["client"], "/facturacion/config", token=c["admin"]))
    assert cfg["modo"] == "pos_electronico" and cfg["historial"][0]["modo_nuevo"] == "pos_electronico"
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'facturacion.modo.cambiar'")).scalar() >= 1


def test_venta_validada_y_comprobante_con_cufe(caja):
    c = caja
    v = vender(c)
    doc = documento_de(v["venta_id"])
    assert doc["tipo"] == "tiquete_pos" and doc["estado"] == "pendiente" and doc["prefijo"] == "POS" and doc["numero"]
    procesar(c)
    doc = documento_de(v["venta_id"])
    assert doc["estado"] == "validado" and len(doc["cufe_cude"]) == 96
    comp = datos(post(c["client"], "/venta/comprobante", {"venta_id": v["venta_id"]}, token=c["cajero"]))
    assert comp["documento"]["cufe"] == doc["cufe_cude"] and comp["documento"]["qr_dian"]
    ESTADO["validada"] = v["venta_id"]


def test_proveedor_caido_contingencia_y_reintento(caja):
    """ §14.4 y §14.5: la venta se completa, el documento queda en contingencia, alerta, y al volver el servicio se valida """
    c = caja
    datos(conector(c, "caido"))
    v = vender(c, 2)
    assert v["venta_id"]
    procesar(c)
    doc = documento_de(v["venta_id"])
    assert doc["estado"] == "contingencia" and doc["en_contingencia_desde"] and doc["intentos"] == 1
    assert doc["proximo_intento_en"] is not None
    alertas = datos(post(c["client"], "/facturacion/alertas", token=c["cajero"]))
    assert alertas["contingencia"]["documentos"] >= 1 and 47 < alertas["contingencia"]["horas_restantes"] <= 48
    assert not alertas["contingencia"]["alarma"]
    # Faltan menos de 6 horas: alarma fuerte
    with admin_engine.begin() as con:
        con.execute(text("UPDATE documento_venta SET en_contingencia_desde = now() - interval '43 hours' WHERE id = :d"), {"d": doc["id"]})
    alertas = datos(post(c["client"], "/facturacion/alertas", token=c["cajero"]))
    assert alertas["contingencia"]["alarma"]
    # El contexto de la caja trae la contingencia para la barra superior
    assert datos(post(c["client"], "/caja/contexto", token=c["cajero"]))["facturacion"]["contingencia"]["documentos"] >= 1
    # Sin esperar el reintento no se vuelve a llamar
    procesar(c, todos=False)
    assert documento_de(v["venta_id"])["intentos"] == 1
    # Vuelve el servicio
    datos(conector(c, "validado"))
    procesar(c)
    doc = documento_de(v["venta_id"])
    assert doc["estado"] == "validado" and doc["intentos"] == 2
    with admin_engine.begin() as con:
        envios = [f[0] for f in con.execute(text("SELECT resultado FROM envio_documento WHERE documento_id = :d ORDER BY creado_en"),
                                            {"d": doc["id"]}).all()]
    assert envios == ["caido", "validado"]


def test_rechazo_reenvio_e_idempotencia(caja):
    """ §14.6 y §14.7 """
    c = caja
    datos(conector(c, "rechazado"))
    v = vender(c)
    with admin_engine.begin() as con:
        inventario = con.execute(text("SELECT count(*) FROM movimiento_inventario WHERE documento_id = :v"), {"v": v["venta_id"]}).scalar()
    procesar(c)
    doc = documento_de(v["venta_id"])
    assert doc["estado"] == "rechazado" and "corrija" in doc["ultimo_mensaje"]
    bandeja = datos(post(c["client"], "/facturacion/documentos", token=c["admin"]))
    assert any(d["id"] == str(doc["id"]) and d["estado"] == "rechazado" for d in bandeja)
    # La venta y el inventario no cambian por el rechazo
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT estado FROM venta WHERE id = :v"), {"v": v["venta_id"]}).scalar() == "finalizada"
        assert con.execute(text("SELECT count(*) FROM movimiento_inventario WHERE documento_id = :v"), {"v": v["venta_id"]}).scalar() == inventario
    # El cajero no reenvía
    assert post(c["client"], "/facturacion/reenviar", {"documento_id": str(doc["id"])}, token=c["cajero"]).status_code == 403
    datos(conector(c, "validado"))
    antes = simulado.CREADOS["total"]
    r = datos(post(c["client"], "/facturacion/reenviar", {"documento_id": str(doc["id"])}, token=c["admin"]))
    assert r["estado"] == "validado" and simulado.CREADOS["total"] == antes + 1
    assert error(post(c["client"], "/facturacion/reenviar", {"documento_id": str(doc["id"])}, token=c["admin"]), 409)
    # Enviar dos veces el mismo documento al proveedor no crea otro
    db = SessionLocal()
    try:
        fijar_empresa(db, empresa(c))
        from Models.documento_venta_model import DocumentoVentaModel
        documento = db.get(DocumentoVentaModel, doc["id"])
        cuerpo = emision.normalizar(db, documento)
        primero = emision.conector_de(db, empresa(c)).emitir(cuerpo)
        segundo = emision.conector_de(db, empresa(c)).emitir(cuerpo)
        assert primero.cufe_cude == segundo.cufe_cude and simulado.CREADOS["total"] == antes + 1
    finally:
        db.close()


def test_demora_reintenta_con_espera(caja):
    c = caja
    datos(conector(c, "demora"))
    v = vender(c)
    procesar(c)
    doc = documento_de(v["venta_id"])
    assert doc["estado"] == "error_temporal" and "procesando" in doc["ultimo_mensaje"]
    procesar(c)
    assert documento_de(v["venta_id"])["estado"] == "validado"
    datos(conector(c, "validado"))


def test_numeracion_concurrente():
    """ §14.8: dos (o diez) cajas a la vez nunca repiten número """
    with admin_engine.begin() as con:
        fila = con.execute(text("SELECT empresa_id, sede_id FROM numeracion WHERE tipo = 'tiquete_pos' AND prefijo = 'POS' LIMIT 1")).one()
    numeros, errores = [], []

    def tomar():
        db = SessionLocal()
        try:
            fijar_empresa(db, fila[0])
            n = siguiente_numero(db, fila[0], fila[1], "tiquete_pos")
            db.commit()
            numeros.append(n["numero"])
        except Exception as e:  # pragma: no cover
            errores.append(e)
        finally:
            db.close()
    hilos = [threading.Thread(target=tomar) for _ in range(10)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores and len(numeros) == 10 and len(set(numeros)) == 10


def test_rango_agotado_no_bloquea_la_caja(caja):
    """ §14.9: la factura sale sin número, queda pendiente y hay alerta; al cargar un rango nuevo se numera y envía """
    c = caja
    cliente = datos(post(c["client"], "/cliente/save", {"tipo_persona": "natural", "tipo_documento": "CC", "documento": str(uuid.uuid4().int)[:9],
                                                        "nombre": "Cliente Factura", "correo": "factura@cliente.co", "direccion": "Calle 1",
                                                        "municipio": "Medellín", "responsabilidad_fiscal": "R-99-PN"}, token=c["cajero"]))
    ventas = [vender(c, cliente_id=cliente["id"], pide_factura=True) for _ in range(5)]
    docs = [documento_de(v["venta_id"]) for v in ventas]
    assert [d["tipo"] for d in docs] == ["factura"] * 5
    # Otras pruebas pueden haber usado parte del rango 1–4: lo que se numeró es consecutivo hasta 4 y el resto quedó sin número
    numerados = [d["numero"] for d in docs if d["numero"] is not None]
    assert numerados == list(range(numerados[0], 5)) if numerados else True
    assert docs[4]["numero"] is None
    alertas = datos(post(c["client"], "/facturacion/alertas", token=c["admin"]))
    assert any("Agotado" in r["alerta"] for r in alertas["rangos"])
    procesar(c)
    doc = documento_de(ventas[4]["venta_id"])
    assert doc["estado"] == "pendiente" and "numeración" in doc["ultimo_mensaje"]
    datos(numeracion(c, ESTADO["sede_id"], "factura", "FE", 5, 1000))
    procesar(c)
    doc = documento_de(ventas[4]["venta_id"])
    assert doc["estado"] == "validado" and doc["numero"] >= 5
    assert all(documento_de(v["venta_id"])["estado"] == "validado" for v in ventas)


def test_rls_facturacion(caja):
    """ §14.13 """
    c = caja
    otra = token_de(c["client"], "admin@sanjorge.demo")
    cfg = datos(post(c["client"], "/facturacion/config", token=otra))
    assert all(n["prefijo"] not in ("POS", "FE") for n in cfg["numeraciones"]) and cfg["modo"] == "basico"
    doc = documento_de(ESTADO["validada"])
    assert post(c["client"], "/facturacion/reenviar", {"documento_id": str(doc["id"])}, token=otra).status_code == 404
    assert all(d["id"] != str(doc["id"]) for d in datos(post(c["client"], "/facturacion/documentos", {"estado": "validado"}, token=otra)))


def test_volver_a_basico_con_declaracion_y_tope(caja):
    """ §14.11 (documentos anteriores no cambian, numeraciones separadas) y §14.12 (alerta de tope sin bloquear) """
    c = caja
    procesar(c)
    cambio = {"modo": "basico", "motivo": "No estamos obligados a facturar", "codigo": codigo_totp("admin@lasalud.demo")}
    assert codigo(post(c["client"], "/facturacion/modo", cambio, token=c["admin"])) == "declaracion"
    datos(post(c["client"], "/facturacion/modo", {**cambio, "acepta_declaracion": True, "codigo": codigo_totp("admin@lasalud.demo")}, token=c["admin"]))
    anterior = documento_de(ESTADO["validada"])
    assert anterior["estado"] == "validado" and anterior["modo"] == "pos_electronico"
    v = vender(c)
    doc = documento_de(v["venta_id"])
    assert doc["tipo"] == "comprobante_interno" and doc["estado"] == "emitido" and doc["prefijo"] != "POS"
    tope = datos(post(c["client"], "/facturacion/tope", token=c["admin"]))
    assert tope["declaracion_vigente"] and tope["acumulado"] > 0
    # Con un tope pequeño se supera: la alerta sale y la venta igual se registra
    datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 2}],
                                                           [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 77000}]), c["cajero"]))
    tope = datos(post(c["client"], "/facturacion/tope", token=c["admin"]))
    e = empresa(c)
    with admin_engine.begin() as con:
        uvt = con.execute(text("SELECT (valor->>'valor')::int FROM parametro WHERE clave = 'uvt' AND empresa_id IS NULL LIMIT 1")).scalar()
        tope_uvt = max(1, int(tope["acumulado"] / uvt / 0.9))  # ≈ 90 %
        con.execute(text("INSERT INTO parametro (id, empresa_id, clave, valor, vigente_desde) VALUES (:i, :e, 'tope_no_obligado_uvt', "
                         "CAST(:v AS jsonb), :d)"), {"i": nuevo_id(), "e": e, "v": json.dumps({"valor": tope_uvt}), "d": HOY})
    invalidar(e)
    try:
        aviso = datos(post(c["client"], "/facturacion/alertas", token=c["admin"]))["tope"]
        assert aviso["nivel"] in ("aviso", "superado") and aviso["pct"] >= 80
        vender(c, 40)
        superado = datos(post(c["client"], "/facturacion/tope", token=c["admin"]))
        assert superado["pct"] > aviso["pct"]
    finally:
        with admin_engine.begin() as con:
            # Los parámetros no se borran: una vigencia nueva del mismo día deja el tope normal
            con.execute(text("INSERT INTO parametro (id, empresa_id, clave, valor, vigente_desde) VALUES (:i, :e, 'tope_no_obligado_uvt', "
                             "CAST(:v AS jsonb), :d)"), {"i": nuevo_id(), "e": e, "v": json.dumps({"valor": 3500}), "d": HOY})
        invalidar(e)


@pytest.fixture(scope="module", autouse=True)
def volver_a_basico(caja):
    """ Si algo falla a mitad, la empresa demo no queda en POS para los demás módulos """
    yield
    with admin_engine.begin() as con:
        con.execute(text("UPDATE config_facturacion SET modo = 'basico' WHERE empresa_id = :e"), {"e": empresa(caja)})
