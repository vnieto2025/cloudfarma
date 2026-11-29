from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now
from sqlalchemy import text, Column, Text, SmallInteger, DateTime, Uuid, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB


# Respuestas guardadas por clave de idempotencia: repetir una operación no la duplica
class IdempotenciaModel(Constructor, BASE):

    __tablename__ = "idempotencia"

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), primary_key=True)
    clave = Column(Text, primary_key=True)
    ruta = Column(Text, nullable=False)
    hash_cuerpo = Column(Text, nullable=False)
    respuesta = Column(JSONB)
    estado_http = Column(SmallInteger)
    creado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
