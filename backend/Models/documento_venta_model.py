from Config.db import BASE
from Models.base import Constructor
from Utils.tools import nuevo_id
from sqlalchemy import Column, Text, Integer, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index, text

ESTADOS_DOCUMENTO = ["pendiente", "emitido", "enviado", "validado", "rechazado", "error_temporal", "contingencia"]


# Documento de cada venta o devolución (F2-00 §11). Se crea en la transacción de la venta; la facturación lo procesa después (RG-19)
class DocumentoVentaModel(Constructor, BASE):

    __tablename__ = "documento_venta"
    __table_args__ = (
        UniqueConstraint("numeracion_id", "numero"),
        CheckConstraint("estado IN ('pendiente','emitido','enviado','validado','rechazado','error_temporal','contingencia')", name="ck_documento_estado"),
        CheckConstraint("modo <> 'basico' OR tipo IN ('comprobante_interno','devolucion_interna')", name="ck_documento_basico"),
        CheckConstraint("estado <> 'emitido' OR tipo IN ('comprobante_interno','devolucion_interna')", name="ck_documento_emitido"),
        Index("documento_pendientes", "empresa_id", "estado", postgresql_where=text("estado NOT IN ('emitido','validado')")),
        Index("documento_venta_venta", "venta_id"),
        Index("documento_por_enviar", "empresa_id", "proximo_intento_en",
              postgresql_where=text("estado IN ('pendiente','error_temporal','contingencia')")),
    )

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    venta_id = Column(Uuid, ForeignKey("venta.id"), nullable=False)
    documento_origen_id = Column(Uuid, ForeignKey("documento_venta.id"))
    modo = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    numeracion_id = Column(Uuid, ForeignKey("numeracion.id"))
    prefijo = Column(Text)
    numero = Column(BigInteger)
    estado = Column(Text, nullable=False)
    en_contingencia_desde = Column(DateTime(timezone=True))
    cufe_cude = Column(Text)
    qr_dian = Column(Text)
    xml_url = Column(Text)
    referencia_proveedor = Column(Text)
    ultimo_mensaje = Column(Text)
    intentos = Column(Integer, nullable=False, default=0, server_default="0")
    # Cuándo se vuelve a intentar el envío (espera creciente, F2-00 §6.2)
    proximo_intento_en = Column(DateTime(timezone=True))
    creado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
