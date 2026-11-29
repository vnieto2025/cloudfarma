from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint, text


# Ajuste manual a las equivalencias automáticas: agregar o excluir un producto (F1-03 §6)
class EquivalenciaManualModel(Constructor, BASE):

    __tablename__ = "equivalencia_manual"
    __table_args__ = (
        CheckConstraint("tipo IN ('agregar','excluir')", name="ck_equivalencia_tipo"),
        CheckConstraint("producto_id <> equivalente_id", name="ck_equivalencia_distintos"),
    )

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    producto_id = Column(Uuid, ForeignKey("producto.id"), primary_key=True)
    equivalente_id = Column(Uuid, ForeignKey("producto.id"), primary_key=True)
    tipo = Column(Text, nullable=False)
    creado_por = Column(Uuid)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
