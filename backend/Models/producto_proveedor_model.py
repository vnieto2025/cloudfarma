from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, UniqueConstraint, text


# Cómo llama un proveedor a cada producto (11-04, flujo 2): el código (o la descripción) de su factura electrónica y la
# presentación nuestra que corresponde. Se relaciona una vez y la siguiente factura se llena sola. Maestro: no se borra
class ProductoProveedorModel(DeEmpresa, BASE):

    __tablename__ = "producto_proveedor"
    __table_args__ = (
        UniqueConstraint("empresa_id", "proveedor_id", "codigo", name="uq_producto_proveedor"),
    )

    proveedor_id = Column(Uuid, ForeignKey("proveedor.id"), nullable=False)
    codigo = Column(Text, nullable=False)  # código del proveedor o "desc:<descripción normalizada>" si no trae código
    descripcion = Column(Text)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), nullable=False)
    usuario_id = Column(Uuid)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
