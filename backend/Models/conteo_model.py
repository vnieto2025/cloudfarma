from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now, nuevo_id
from sqlalchemy import Column, Text, Boolean, DateTime, Uuid, ForeignKey, CheckConstraint, text


# Conteo cíclico por ubicación, ciego por defecto (F1-04 §9.4)
class ConteoModel(Constructor, BASE):

    __tablename__ = "conteo"
    __table_args__ = (CheckConstraint("estado IN ('abierto','cerrado','anulado')", name="ck_conteo_estado"),)

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    estado = Column(Text, nullable=False, default="abierto", server_default="abierto")
    ciego = Column(Boolean, nullable=False, default=True, server_default="true")
    abierto_por = Column(Uuid, nullable=False)
    abierto_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
    cerrado_por = Column(Uuid)
    cerrado_en = Column(DateTime(timezone=True))
    motivo_diferencia = Column(Text)  # lo pide el cierre cuando hay diferencia en un producto con libro (RN-CTR-05)
