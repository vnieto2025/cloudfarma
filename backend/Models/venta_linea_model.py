from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, BigInteger, Uuid, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB


# Línea comercial de la venta (solo inserción): presentación, cantidad, precio, descuento e impuesto
class VentaLineaModel(DeEmpresa, BASE):

    __tablename__ = "venta_linea"
    __table_args__ = (CheckConstraint("cantidad > 0 AND unidades > 0", name="ck_venta_linea_cantidad"), Index("venta_linea_venta", "venta_id"),
                      Index("venta_linea_producto", "empresa_id", "producto_id"))

    venta_id = Column(Uuid, ForeignKey("venta.id"), nullable=False)
    numero = Column(Integer, nullable=False)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), nullable=False)
    descripcion = Column(Text, nullable=False)
    cantidad = Column(Integer, nullable=False)
    unidades = Column(Integer, nullable=False)
    precio_unitario = Column(BigInteger, nullable=False)
    bruto = Column(BigInteger, nullable=False)
    descuento = Column(BigInteger, nullable=False, default=0, server_default="0")
    impuesto_nombre = Column(Text)
    impuesto_valor = Column(BigInteger, nullable=False, default=0, server_default="0")
    total = Column(BigInteger, nullable=False)
    lote_elegido = Column(Text)
    # Trazabilidad de promociones (RN-PRM-04): la regla principal, cuánto del descuento fue promoción y todas las aplicadas
    promocion_id = Column(Uuid, ForeignKey("promocion.id"))
    descuento_promocion = Column(BigInteger, nullable=False, default=0, server_default="0")
    promociones = Column(JSONB(none_as_null=True))
