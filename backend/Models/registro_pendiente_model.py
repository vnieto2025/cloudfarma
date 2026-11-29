from Config.db import BASE
from Models.base import Registro
from sqlalchemy import Column, Text, DateTime
from sqlalchemy.dialects.postgresql import JSONB, CITEXT


# Alta de una empresa a la espera de que el administrador verifique su correo (F1-02 §2).
# No tiene empresa todavía: la empresa se crea completa al verificar, en una sola transacción
class RegistroPendienteModel(Registro, BASE):

    __tablename__ = "registro_pendiente"

    correo = Column(CITEXT, nullable=False)
    datos = Column(JSONB, nullable=False)
    token_hash = Column(Text, nullable=False, unique=True)
    vence_en = Column(DateTime(timezone=True), nullable=False)
    usado_en = Column(DateTime(timezone=True))
