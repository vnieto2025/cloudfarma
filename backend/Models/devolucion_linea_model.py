from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Integer, BigInteger, Boolean, Uuid, ForeignKey, CheckConstraint, Index


# Qué volvió de cada línea y lote: apto (entra al mismo lote y ubicación) o no apto (entra y sale como merma). Solo inserción
class DevolucionLineaModel(DeEmpresa, BASE):

    __tablename__ = "devolucion_linea"
    __table_args__ = (
        CheckConstraint("unidades > 0", name="ck_devolucion_linea_unidades"),
        CheckConstraint("valor >= 0", name="ck_devolucion_linea_valor"),
        Index("devolucion_linea_venta_linea", "venta_linea_id"),
    )

    devolucion_id = Column(Uuid, ForeignKey("devolucion.id"), nullable=False)
    venta_linea_id = Column(Uuid, ForeignKey("venta_linea.id"), nullable=False)
    lote_id = Column(Uuid, ForeignKey("lote.id"))
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"))
    unidades = Column(Integer, nullable=False)
    apto = Column(Boolean, nullable=False)
    valor = Column(BigInteger, nullable=False)
    movimiento_id = Column(Uuid, ForeignKey("movimiento_inventario.id"))
    merma_id = Column(Uuid, ForeignKey("movimiento_inventario.id"))
