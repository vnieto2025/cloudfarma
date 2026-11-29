from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, UniqueConstraint


# Punto de venta físico de la empresa; el cobro de CloudFarma es por sede (ADR-001)
class SedeModel(DeEmpresa, BASE):

    __tablename__ = "sede"
    __table_args__ = (UniqueConstraint("empresa_id", "nombre"),)

    nombre = Column(Text, nullable=False)
    direccion = Column(Text)
    municipio = Column(Text)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
