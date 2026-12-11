from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Integer, BigInteger, SmallInteger, Uuid, ForeignKey, CheckConstraint, Index


# Lo recibido de cada producto: en la presentación en que llega (RN-COM-01), con lote y ubicación. Solo inserción
class CompraLineaModel(DeEmpresa, BASE):

    __tablename__ = "compra_linea"
    __table_args__ = (
        CheckConstraint("cantidad > 0 AND factor > 0 AND unidades = cantidad * factor", name="ck_compra_linea_cantidad"),
        CheckConstraint("costo >= 0 AND subtotal >= 0 AND impuesto_valor >= 0", name="ck_compra_linea_valores"),
        Index("compra_linea_compra", "compra_id"),
        Index("compra_linea_producto", "empresa_id", "producto_id", "creado_en"),
    )

    compra_id = Column(Uuid, ForeignKey("compra.id"), nullable=False)
    numero = Column(SmallInteger, nullable=False)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), nullable=False)
    cantidad = Column(Integer, nullable=False)
    factor = Column(Integer, nullable=False)
    unidades = Column(Integer, nullable=False)
    costo = Column(BigInteger, nullable=False)  # por presentación, antes de IVA
    impuesto_bp = Column(Integer, nullable=False, default=0)
    subtotal = Column(BigInteger, nullable=False)
    impuesto_valor = Column(BigInteger, nullable=False)
    costo_unitario_milesimas = Column(BigInteger, nullable=False)  # por unidad mínima, lo que entra al costo promedio
    costo_anterior_milesimas = Column(BigInteger)  # de la última compra del producto, para la variación (RN-COM-04)
    precio_venta = Column(BigInteger)  # precio nuevo de la presentación si se cambió al recibir
    lote_id = Column(Uuid, ForeignKey("lote.id"), nullable=False)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    movimiento_id = Column(Uuid, ForeignKey("movimiento_inventario.id"), nullable=False)
