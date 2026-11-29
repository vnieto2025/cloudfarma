from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Text, BigInteger, Uuid, ForeignKey


# Consecutivos por empresa (códigos internos EAN-13, RN-COD-03). Se toma con bloqueo de fila
class SecuenciaModel(Constructor, BASE):

    __tablename__ = "secuencia"

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), primary_key=True)
    clave = Column(Text, primary_key=True)
    valor = Column(BigInteger, nullable=False, default=0, server_default="0")
