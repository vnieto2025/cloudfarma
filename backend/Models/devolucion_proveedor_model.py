from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, BigInteger, Uuid, ForeignKey, CheckConstraint, Index

MOTIVOS_DEVOLUCION_PROVEEDOR = {"vencido": "Vencido o por vencer", "averiado": "Averiado", "no_pedido": "No se pidió o llegó de más",
                                "error_factura": "Error en la factura", "otro": "Otro"}


# Devolución de mercancía al proveedor (RN-COM-03): sale del mismo lote de la compra. Solo inserción
class DevolucionProveedorModel(DeEmpresa, BASE):

    __tablename__ = "devolucion_proveedor"
    __table_args__ = (
        CheckConstraint("motivo IN ('vencido','averiado','no_pedido','error_factura','otro')", name="ck_devolucion_proveedor_motivo"),
        CheckConstraint("total >= 0", name="ck_devolucion_proveedor_total"),
        Index("devolucion_proveedor_compra", "compra_id"),
    )

    compra_id = Column(Uuid, ForeignKey("compra.id"), nullable=False)
    proveedor_id = Column(Uuid, ForeignKey("proveedor.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    observacion = Column(Text)
    total = Column(BigInteger, nullable=False)
    autorizacion_id = Column(Uuid)


class DevolucionProveedorLineaModel(DeEmpresa, BASE):

    __tablename__ = "devolucion_proveedor_linea"
    __table_args__ = (
        CheckConstraint("unidades > 0 AND valor >= 0", name="ck_devolucion_proveedor_linea"),
        Index("devolucion_proveedor_linea_compra", "compra_linea_id"),
    )

    devolucion_id = Column(Uuid, ForeignKey("devolucion_proveedor.id"), nullable=False)
    compra_linea_id = Column(Uuid, ForeignKey("compra_linea.id"), nullable=False)
    lote_id = Column(Uuid, ForeignKey("lote.id"), nullable=False)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    unidades = Column(Integer, nullable=False)
    valor = Column(BigInteger, nullable=False)
    movimiento_id = Column(Uuid, ForeignKey("movimiento_inventario.id"), nullable=False)
