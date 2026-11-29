from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now, nuevo_id
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint, text

TIPOS_AJUSTE = ["ajuste", "merma", "carga_inicial"]


# Documento de ajuste, merma o carga inicial: inmutable; se corrige con otro ajuste (F1-04 §9.2)
class AjusteModel(Constructor, BASE):

    __tablename__ = "ajuste"
    __table_args__ = (CheckConstraint("tipo IN ('ajuste','merma','carga_inicial')", name="ck_ajuste_tipo"),)

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    motivo_codigo = Column(Text, nullable=False)
    observacion = Column(Text)
    autorizacion_id = Column(Uuid, ForeignKey("autorizacion_supervisor.id"))
    usuario_id = Column(Uuid, nullable=False)
    confirmado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
