from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, BigInteger, Uuid, ForeignKey, UniqueConstraint, CheckConstraint


# Caja registradora de una sede (los turnos llegan en la fase 2)
class CajaModel(SinCreado, BASE):

    __tablename__ = "caja"
    __table_args__ = (
        UniqueConstraint("sede_id", "nombre"),
        CheckConstraint("base_defecto >= 0", name="ck_caja_base"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    nombre = Column(Text, nullable=False)
    base_defecto = Column(BigInteger, nullable=False, default=0, server_default="0")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
