"""
Facturación independiente de la venta (F2-00, regla global RG-19).

- `elegir_tipo_documento` es el ÚNICO punto que decide qué documento sale (F2-00 §4). La caja lo consulta para mostrarlo
  en vivo (`documento_previsto`) y la venta lo usa al finalizar; el tipo queda guardado y no cambia después.
- `crear_documento` corre dentro de la transacción de la venta: en Básico numera el comprobante interno (estado final
  `emitido`); en los modos con DIAN deja el documento `pendiente` para el servicio de facturación (bloque 5).
- Los textos de cada modo están aquí: en Básico ningún texto dice "factura" salvo la leyenda obligatoria, que lo niega.
"""
from enum import Enum
from sqlalchemy import text
from Models.config_facturacion_model import ConfigFacturacionModel
from Models.documento_venta_model import DocumentoVentaModel
from Models.numeracion_model import NumeracionModel
from Utils.parametros import parametro
from Utils.tools import CustomException, nuevo_id, fecha_local


class Modo(str, Enum):
    BASICO = "basico"
    POS_ELECTRONICO = "pos_electronico"
    FACTURA_ELECTRONICA = "factura_electronica"


class TipoDocumento(str, Enum):
    COMPROBANTE_INTERNO = "comprobante_interno"
    TIQUETE_POS = "tiquete_pos"
    FACTURA = "factura"


def elegir_tipo_documento(modo: Modo, total: int, uvt: int, tope_pos_uvt: int, cliente_pide_factura: bool) -> TipoDocumento:
    """ Única función que decide el documento. Dinero en pesos enteros """
    modo = Modo(modo)
    if modo is Modo.BASICO:
        return TipoDocumento.COMPROBANTE_INTERNO
    if modo is Modo.FACTURA_ELECTRONICA:
        return TipoDocumento.FACTURA
    # POS electrónico: tope en pesos = uvt × tope_pos_uvt (2026: 52.374 × 5 = 261.870)
    if cliente_pide_factura or total > uvt * tope_pos_uvt:
        return TipoDocumento.FACTURA
    return TipoDocumento.TIQUETE_POS


# Nombre de cada documento en pantalla, tiquete y comprobante digital
NOMBRES = {
    "comprobante_interno": "Comprobante de venta",
    "devolucion_interna": "Comprobante de devolución",
    "tiquete_pos": "Tiquete POS electrónico",
    "factura": "Factura electrónica de venta",
    "nota_ajuste_pos": "Nota de ajuste del documento equivalente",
    "nota_credito": "Nota crédito electrónica",
}

# Leyenda obligatoria del modo Básico (F2-00 §3.1): es el único texto de ese modo que nombra la factura, y es para negarla
LEYENDA_BASICO = "Documento interno. No es factura electrónica de venta."
LEYENDA_CONTINGENCIA = "Documento en contingencia: se transmitirá a la DIAN."


def modo_de(db, empresa_id) -> str:
    config = db.get(ConfigFacturacionModel, empresa_id)
    return config.modo if config else Modo.BASICO.value


def topes(db, empresa_id, fecha=None) -> dict:
    """ UVT y tope del tiquete POS vigentes a la fecha de la venta (parámetros con vigencia, nunca en el código) """
    fecha = fecha or fecha_local()
    uvt = (parametro(db, empresa_id, "uvt", fecha) or {}).get("valor")
    tope = (parametro(db, empresa_id, "tope_pos_uvt", fecha) or {}).get("valor")
    if not uvt or not tope:
        raise CustomException("Faltan los parámetros de UVT vigentes: avisa a soporte.", 500)
    return {"uvt": int(uvt), "tope_pos_uvt": int(tope), "tope_pos": int(uvt) * int(tope)}


def documento_previsto(db, empresa_id, total: int, pide_factura: bool) -> dict:
    modo = modo_de(db, empresa_id)
    t = topes(db, empresa_id)
    tipo = elegir_tipo_documento(modo, total, t["uvt"], t["tope_pos_uvt"], pide_factura).value
    return {
        "modo": modo, "tipo": tipo, "nombre": NOMBRES[tipo], **t,
        # El botón "Pide factura" solo existe en POS electrónico (en Básico se oculta; en Facturación ya es factura)
        "puede_pedir_factura": modo == Modo.POS_ELECTRONICO.value,
        "leyenda": LEYENDA_BASICO if modo == Modo.BASICO.value else None,
    }


def siguiente_numero(db, empresa_id, sede_id, tipo: str, caja_id=None):
    """ Número atómico del rango (SELECT … FOR UPDATE): dos cajas nunca usan el mismo (F2-00 §8).
        Prefiere el rango de la caja; si no hay, el de la sede. None si no hay rango vigente con números """
    hoy = fecha_local()
    fila = db.execute(text("""
        SELECT id, prefijo, siguiente, hasta FROM numeracion
        WHERE empresa_id = :e AND sede_id = :s AND tipo = :t AND activo AND (caja_id IS NULL OR caja_id = :c)
          AND (vigente_desde IS NULL OR vigente_desde <= :hoy) AND (vigente_hasta IS NULL OR vigente_hasta >= :hoy)
          AND (hasta IS NULL OR siguiente <= hasta)
        ORDER BY caja_id IS NULL, desde
        LIMIT 1 FOR UPDATE"""), {"e": empresa_id, "s": sede_id, "t": tipo, "c": caja_id, "hoy": hoy}).first()
    if not fila:
        return None
    db.execute(text("UPDATE numeracion SET siguiente = siguiente + 1 WHERE id = :i"), {"i": fila.id})
    return {"numeracion_id": fila.id, "prefijo": fila.prefijo, "numero": fila.siguiente}


def crear_documento(db, empresa_id, sede_id, venta_id, tipo: str, modo: str, caja_id=None, origen_id=None, reservado=None) -> DocumentoVentaModel:
    """ Documento de la venta (o devolución) en la misma transacción. Básico: numerado y emitido """
    documento = DocumentoVentaModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "venta_id": venta_id,
                                     "documento_origen_id": origen_id, "modo": modo, "tipo": tipo, "estado": "pendiente"})
    if reservado:
        # Número del bloque que la caja usó sin conexión (F2-00 §8)
        documento.numeracion_id, documento.prefijo, documento.numero = reservado["numeracion_id"], reservado["prefijo"], reservado["numero"]
        if modo == Modo.BASICO.value:
            documento.estado = "emitido"
    elif modo == Modo.BASICO.value:
        from Utils.bloques import siguiente_de_reserva
        numero = siguiente_de_reserva(db, empresa_id, caja_id, tipo) or siguiente_numero(db, empresa_id, sede_id, tipo, caja_id)
        if not numero:
            # El consecutivo interno no tiene tope ni vigencia: solo falta si alguien lo inactivó
            raise CustomException("La sede no tiene consecutivo de comprobantes activo. Revisa Configuración → Facturación.", 409)
        documento.numeracion_id, documento.prefijo, documento.numero = numero["numeracion_id"], numero["prefijo"], numero["numero"]
        documento.estado = "emitido"
    elif tipo not in ("nota_ajuste_pos", "nota_credito"):
        # Rango DIAN de la caja o la sede. Si está agotado o vencido la venta sigue: el documento queda pendiente
        # sin número y el envío lo numera cuando haya un rango nuevo (F2-00 §8)
        from Utils.bloques import siguiente_de_reserva
        numero = siguiente_de_reserva(db, empresa_id, caja_id, tipo) or siguiente_numero(db, empresa_id, sede_id, tipo, caja_id)
        if numero:
            documento.numeracion_id, documento.prefijo, documento.numero = numero["numeracion_id"], numero["prefijo"], numero["numero"]
    db.add(documento)
    db.flush()
    return documento


def numero_visible(documento) -> str:
    if documento is None or documento.numero is None:
        return None
    return f"{documento.prefijo}-{documento.numero}" if documento.prefijo else str(documento.numero)
