from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, UniqueConstraint, Index


# Directorio de médicos prescriptores (RN-CTR-04): reutilizable entre fórmulas
class MedicoModel(DeEmpresa, BASE):

    __tablename__ = "medico"
    __table_args__ = (
        UniqueConstraint("empresa_id", "registro_profesional"),
        Index("medico_nombre", "empresa_id", "nombre"),
    )

    nombre = Column(Text, nullable=False)
    registro_profesional = Column(Text, nullable=False)
    especialidad = Column(Text)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
