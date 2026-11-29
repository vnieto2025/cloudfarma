from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now
from sqlalchemy import Column, Integer, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text


# Existencia materializada por lote y ubicación; se actualiza en la misma transacción del movimiento (RG-09)
class ExistenciaModel(Constructor, BASE):

    __tablename__ = "existencia"
    __table_args__ = (
        CheckConstraint("unidades_caja_abierta >= 0", name="ck_existencia_caja_abierta"),
        Index("existencia_producto", "empresa_id", "sede_id", "producto_id", postgresql_where=text("unidades <> 0")),
    )

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    lote_id = Column(Uuid, ForeignKey("lote.id"), primary_key=True)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), primary_key=True)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    unidades = Column(Integer, nullable=False, default=0, server_default="0")
    unidades_caja_abierta = Column(Integer, nullable=False, default=0, server_default="0")
    version = Column(BigInteger, nullable=False, default=0, server_default="0")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
