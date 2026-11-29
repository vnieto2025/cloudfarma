from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, UniqueConstraint, CheckConstraint

PLANTILLAS_ROL = ["administrador", "regente", "cajero", "bodega", "contador"]


# Rol de una empresa; nace de una plantilla y la empresa lo puede ajustar (F1-02 §4.2)
class RolModel(SinCreado, BASE):

    __tablename__ = "rol"
    __table_args__ = (
        UniqueConstraint("empresa_id", "nombre"),
        CheckConstraint("plantilla IN ('administrador','regente','cajero','bodega','contador')", name="ck_rol_plantilla"),
    )

    nombre = Column(Text, nullable=False)
    plantilla = Column(Text)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
