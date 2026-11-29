from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Computed, UniqueConstraint


class PrincipioActivoModel(SinCreado, BASE):

    __tablename__ = "principio_activo"
    __table_args__ = (UniqueConstraint("empresa_id", "nombre_normalizado"),)

    nombre = Column(Text, nullable=False)
    nombre_normalizado = Column(Text, Computed("lower(nombre)", persisted=True))
