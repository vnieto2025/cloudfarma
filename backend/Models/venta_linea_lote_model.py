from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Integer, BigInteger, Uuid, ForeignKey, Index


# De qué lote y ubicación salió cada línea (una línea puede salir de varios lotes): base de devoluciones al mismo lote
class VentaLineaLoteModel(DeEmpresa, BASE):

    __tablename__ = "venta_linea_lote"
    __table_args__ = (Index("venta_linea_lote_linea", "venta_linea_id"),)

    venta_linea_id = Column(Uuid, ForeignKey("venta_linea.id"), nullable=False)
    lote_id = Column(Uuid, ForeignKey("lote.id"), nullable=False)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    unidades = Column(Integer, nullable=False)
    costo_unitario_milesimas = Column(BigInteger)
    movimiento_id = Column(Uuid, ForeignKey("movimiento_inventario.id"), nullable=False)
