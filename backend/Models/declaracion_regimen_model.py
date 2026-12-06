from Config.db import BASE
from Models.base import Constructor
from Utils.tools import nuevo_id
from sqlalchemy import Column, Text, Integer, DateTime, Uuid, ForeignKey, text
from sqlalchemy.dialects.postgresql import INET


class DeclaracionRegimenModel(Constructor, BASE):

    __tablename__ = "declaracion_regimen"

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    anio = Column(Integer, nullable=False)
    version_texto = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    ip = Column(INET)
    aceptada_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
