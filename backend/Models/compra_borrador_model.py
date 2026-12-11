from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB

ORIGENES_COMPRA = ["manual", "xml"]


# Compra en registro (11-04): se guarda mientras se digita una factura larga y la puede terminar otra persona.
# No es un documento: al confirmar nace la compra, que es de solo inserción. Descartar no borra, cambia el estado
class CompraBorradorModel(DeEmpresa, BASE):

    __tablename__ = "compra_borrador"
    __table_args__ = (
        CheckConstraint("estado IN ('abierto','confirmado','descartado')", name="ck_compra_borrador_estado"),
        CheckConstraint("origen IN ('manual','xml')", name="ck_compra_borrador_origen"),
        Index("compra_borrador_abierto", "empresa_id", "sede_id", postgresql_where=text("estado = 'abierto'")),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    origen = Column(Text, nullable=False, default="manual", server_default="manual")
    estado = Column(Text, nullable=False, default="abierto", server_default="abierto")
    # {proveedor_id, factura_numero, fecha_factura, forma_pago, plazo_dias, retenciones, observacion,
    #  lineas: [{clave, producto_id, presentacion_id, cantidad, costo, lote, vence_en, ubicacion_id, precio_venta}]}
    datos = Column(JSONB, nullable=False)
    compra_id = Column(Uuid)
    actualizado_por = Column(Uuid)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
