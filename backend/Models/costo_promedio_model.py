from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now
from sqlalchemy import Column, Integer, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, text


# Costo promedio ponderado por producto y sede, en milésimas de peso por unidad mínima (F1-04 §8)
class CostoPromedioModel(Constructor, BASE):

    __tablename__ = "costo_promedio"
    __table_args__ = (CheckConstraint("costo_unitario_milesimas >= 0", name="ck_costo_promedio"),)

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), primary_key=True)
    producto_id = Column(Uuid, ForeignKey("producto.id"), primary_key=True)
    costo_unitario_milesimas = Column(BigInteger, nullable=False)
    unidades_base = Column(Integer, nullable=False)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
