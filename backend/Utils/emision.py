"""
Emisión de documentos electrónicos (F2-00 §5 y §6). Es un paso POSTERIOR a la venta (RG-19): la venta crea el documento
"pendiente" en su transacción y aquí se envía al proveedor, fuera de la petición de la caja.

- Cola: la tabla documento_venta es la fuente de verdad (estado + proximo_intento_en). Un hilo del servidor la recorre cada
  pocos segundos empresa por empresa (RLS) y cada venta nueva dispara además un envío inmediato en segundo plano.
- Reintentos con espera creciente: 30 s, 2 min, 10 min, 30 min y luego cada hora.
- Proveedor caído: el documento pasa a "contingencia" (desde cuándo) y se sigue intentando; hay 48 h para transmitirlo.
- Rechazo: no toca la venta ni el inventario; el mensaje se traduce y se reenvía a mano tras corregir.
- Notas (devoluciones): se envían después de que su documento origen quede validado.
"""
import json
import os
import threading
import time as reloj
from datetime import timedelta
from sqlalchemy import text
from Config.db import SessionLocal
from Utils.contexto import fijar_empresa
from Utils.tools import now, nuevo_id
from Utils.cifrado import descifrar
from Utils.facturacion import siguiente_numero, NOMBRES
from Utils import conectores
from Models.config_facturacion_model import ConfigFacturacionModel
from Models.documento_venta_model import DocumentoVentaModel
from Models.envio_documento_model import EnvioDocumentoModel

ESPERAS = [30, 120, 600, 1800, 3600]
POR_ENVIAR = ("pendiente", "error_temporal", "contingencia")
TIPOS_NOTA = ("nota_ajuste_pos", "nota_credito")
MENSAJES = {
    "nit_adquirente": "El NIT o documento del cliente no es válido: corrija los datos del cliente y reenvíe.",
    "referencia": "La venta original todavía no está validada: la nota sale cuando lo esté.",
    "en_proceso": "La DIAN todavía está procesando el documento: se consulta de nuevo en unos minutos.",
}


def espera(intentos: int) -> int:
    return ESPERAS[min(max(intentos, 1), len(ESPERAS)) - 1]


def conector_de(db, empresa_id):
    config = db.get(ConfigFacturacionModel, empresa_id)
    if not config or not config.conector:
        return None
    credenciales = json.loads(descifrar(config.credenciales_cifradas) or "{}")
    return conectores.crear(config.conector, credenciales)


# ---------- Documento normalizado (propio de CloudFarma, F2-00 §5.1) ----------

def normalizar(db, documento) -> dict:
    """ Emisor, adquirente, líneas, impuestos, pagos, numeración y tipo. Cada conector lo traduce a su proveedor """
    venta = db.execute(text("SELECT v.*, e.nit, e.dv, e.razon_social FROM venta v JOIN empresa e ON e.id = v.empresa_id WHERE v.id = :v"),
                       {"v": documento.venta_id}).mappings().one()
    adquirente = {"consumidor_final": True}
    if venta["cliente_id"]:
        c = db.execute(text("SELECT tipo_persona, tipo_documento, documento, dv, nombre, correo, direccion, municipio, responsabilidad_fiscal "
                            "FROM cliente WHERE id = :c"), {"c": venta["cliente_id"]}).mappings().one()
        adquirente = {"consumidor_final": False, **dict(c)}
    lineas = [dict(l) for l in db.execute(text(
        "SELECT numero, descripcion, cantidad, unidades, precio_unitario, bruto, descuento, impuesto_nombre, impuesto_valor, total "
        "FROM venta_linea WHERE venta_id = :v ORDER BY numero"), {"v": documento.venta_id}).mappings().all()]
    pagos = [dict(p) for p in db.execute(text(
        "SELECT m.nombre, m.tipo, p.valor FROM pago p JOIN metodo_pago m ON m.id = p.metodo_pago_id WHERE p.venta_id = :v"),
        {"v": documento.venta_id}).mappings().all()]
    referencia = None
    if documento.documento_origen_id:
        origen = db.get(DocumentoVentaModel, documento.documento_origen_id)
        referencia = {"tipo": origen.tipo, "prefijo": origen.prefijo, "numero": origen.numero, "cufe_cude": origen.cufe_cude}
        # La nota lleva lo devuelto: la devolución que generó este documento
        dev = db.execute(text("SELECT id, total FROM devolucion WHERE documento_id = :d"), {"d": documento.id}).mappings().first()
        if dev:
            lineas = [dict(l) for l in db.execute(text(
                "SELECT vl.numero, vl.descripcion, sum(dl.unidades) AS unidades, sum(dl.valor) AS total FROM devolucion_linea dl "
                "JOIN venta_linea vl ON vl.id = dl.venta_linea_id WHERE dl.devolucion_id = :d GROUP BY vl.numero, vl.descripcion ORDER BY vl.numero"),
                {"d": dev["id"]}).mappings().all()]
    numeracion = None
    if documento.numeracion_id:
        numeracion = dict(db.execute(text("SELECT resolucion_numero, resolucion_fecha, desde, hasta FROM numeracion WHERE id = :n"),
                                     {"n": documento.numeracion_id}).mappings().one())
    return {
        "id": str(documento.id), "tipo": documento.tipo, "nombre": NOMBRES.get(documento.tipo), "prefijo": documento.prefijo,
        "numero": documento.numero, "numeracion": numeracion, "fecha": str(venta["finalizada_en"]),
        "emisor": {"nit": venta["nit"], "dv": venta["dv"], "razon_social": venta["razon_social"]},
        "adquirente": adquirente, "lineas": lineas, "pagos": pagos, "referencia": referencia,
        "totales": {"subtotal": venta["subtotal"], "descuentos": venta["descuentos"], "impuestos": venta["impuestos"], "total": venta["total"]},
    }


# ---------- Procesar un documento ----------

def procesar(db, documento, conector=None) -> str:
    """ Intenta enviar un documento. Devuelve su estado. Escribe el intento en envio_documento (solo inserción) """
    if documento.estado not in POR_ENVIAR and documento.estado != "rechazado":
        return documento.estado
    ahora = now()
    if documento.documento_origen_id:
        origen = db.get(DocumentoVentaModel, documento.documento_origen_id)
        if origen.estado != "validado":
            documento.ultimo_mensaje = MENSAJES["referencia"]
            documento.proximo_intento_en = ahora + timedelta(seconds=ESPERAS[0])
            return documento.estado
    if documento.numero is None and documento.tipo not in TIPOS_NOTA:
        numero = siguiente_numero(db, documento.empresa_id, documento.sede_id, documento.tipo)
        if not numero:
            # Rango agotado o vencido: la caja no se bloquea; el documento espera un rango nuevo y cuenta en la contingencia (F2-00 §8)
            documento.en_contingencia_desde = documento.en_contingencia_desde or ahora
            documento.ultimo_mensaje = f"No hay numeración vigente para {NOMBRES.get(documento.tipo, documento.tipo)}: cargue un rango nuevo."
            documento.proximo_intento_en = ahora + timedelta(seconds=ESPERAS[-1])
            return documento.estado
        documento.numeracion_id, documento.prefijo, documento.numero = numero["numeracion_id"], numero["prefijo"], numero["numero"]
        db.flush()
    conector = conector or conector_de(db, documento.empresa_id)
    if conector is None:
        documento.ultimo_mensaje = "No hay proveedor de facturación configurado."
        documento.proximo_intento_en = ahora + timedelta(seconds=ESPERAS[-1])
        return documento.estado
    inicio = reloj.monotonic()
    try:
        cuerpo = normalizar(db, documento)
        resultado = conector.emitir_nota(cuerpo) if documento.tipo in TIPOS_NOTA else conector.emitir(cuerpo)
        caido = None
    except conectores.ConexionCaida as error:
        resultado, caido = None, str(error) or "El proveedor no responde."
    duracion = int((reloj.monotonic() - inicio) * 1000)
    documento.intentos += 1
    if caido:
        documento.estado = "contingencia"
        documento.en_contingencia_desde = documento.en_contingencia_desde or ahora
        documento.ultimo_mensaje = "El proveedor de facturación no responde: el documento está en contingencia y se reintenta solo."
        documento.proximo_intento_en = ahora + timedelta(seconds=espera(documento.intentos))
        registro = ("caido", caido)
    elif resultado.estado == "validado":
        documento.estado = "validado"
        documento.cufe_cude, documento.qr_dian, documento.xml_url = resultado.cufe_cude, resultado.qr_dian, resultado.xml_url
        documento.referencia_proveedor = resultado.referencia_proveedor
        documento.ultimo_mensaje = None
        documento.proximo_intento_en = None
        registro = ("validado", resultado.mensaje)
    elif resultado.estado == "rechazado":
        documento.estado = "rechazado"
        documento.ultimo_mensaje = MENSAJES.get(resultado.codigo_error) or f"El documento fue rechazado: {resultado.mensaje}"
        documento.proximo_intento_en = None
        registro = ("rechazado", resultado.mensaje)
    else:
        documento.estado = "error_temporal"
        documento.ultimo_mensaje = MENSAJES.get(resultado.codigo_error) or resultado.mensaje or "Error temporal del proveedor: se reintenta."
        documento.proximo_intento_en = ahora + timedelta(seconds=espera(documento.intentos))
        registro = ("error_temporal", resultado.mensaje)
    documento.actualizado_en = ahora
    db.add(EnvioDocumentoModel({"id": nuevo_id(), "empresa_id": documento.empresa_id, "documento_id": documento.id,
                                "conector": conector.codigo, "resultado": registro[0], "mensaje": (registro[1] or "")[:500],
                                "duracion_ms": duracion}))
    db.flush()
    return documento.estado


def procesar_pendientes(db, empresa_id, ahora=None, limite: int = 50, todos: bool = False) -> dict:
    """ Envía los documentos que ya tocan (en orden de creación: el origen antes que sus notas). todos=True ignora la espera """
    ahora = ahora or now()
    query = db.query(DocumentoVentaModel).filter(DocumentoVentaModel.empresa_id == empresa_id, DocumentoVentaModel.estado.in_(POR_ENVIAR))
    if not todos:
        query = query.filter((DocumentoVentaModel.proximo_intento_en.is_(None)) | (DocumentoVentaModel.proximo_intento_en <= ahora))
    documentos = query.order_by(DocumentoVentaModel.creado_en).with_for_update(skip_locked=True).limit(limite).all()
    conector = conector_de(db, empresa_id)
    conteo = {}
    for documento in documentos:
        estado = procesar(db, documento, conector)
        conteo[estado] = conteo.get(estado, 0) + 1
    db.commit()
    return conteo


# ---------- En segundo plano ----------

def inmediata_activa() -> bool:
    return os.getenv("FACTURACION_INMEDIATA", "1") != "0"


def enviar_en_segundo_plano(empresa_id, documento_id):
    """ Envío inmediato después de la venta (sin que la caja espere). Si falla, el trabajador lo retoma """
    if not inmediata_activa():
        return

    def tarea():
        db = SessionLocal()
        try:
            fijar_empresa(db, empresa_id)
            documento = db.query(DocumentoVentaModel).filter(DocumentoVentaModel.id == documento_id).with_for_update(skip_locked=True).first()
            if documento:
                procesar(db, documento)
                db.commit()
        except Exception as error:  # el trabajador lo reintenta
            db.rollback()
            print(f"[facturacion] envío inmediato falló: {error}")
        finally:
            db.close()
    threading.Thread(target=tarea, daemon=True).start()


def ronda() -> dict:
    """ Una pasada por todas las empresas con documentos por enviar """
    db = SessionLocal()
    resultado = {}
    try:
        empresas = [e for (e,) in db.execute(text("SELECT empresas_para_procesos()")).all()]
        db.rollback()
        for empresa_id in empresas:
            try:
                fijar_empresa(db, empresa_id)
                resultado[str(empresa_id)] = procesar_pendientes(db, empresa_id)
            except Exception as error:  # una empresa con problemas no detiene a las demás
                db.rollback()
                resultado[str(empresa_id)] = {"error": str(error)}
    finally:
        db.close()
    return resultado


async def trabajador(cada: int = 20):
    """ Tarea de fondo del servidor (lifespan): recorre la cola cada `cada` segundos """
    import asyncio
    while True:
        await asyncio.sleep(cada)
        try:
            await asyncio.to_thread(ronda)
        except Exception as error:
            print(f"[facturacion] ronda falló: {error}")
