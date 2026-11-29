from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, UniqueConstraint


class LaboratorioModel(SinCreado, BASE):

    __tablename__ = "laboratorio"
    __table_args__ = (UniqueConstraint("empresa_id", "nombre"),)

    nombre = Column(Text, nullable=False)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
