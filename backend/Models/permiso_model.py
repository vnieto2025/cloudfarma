from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Text, Boolean, CheckConstraint


# Catálogo global de permisos, definido por CloudFarma (sin empresa_id; solo lectura para la API)
class PermisoModel(Constructor, BASE):

    __tablename__ = "permiso"
    __table_args__ = (CheckConstraint("tipo IN ('modulo','accion','visibilidad')", name="ck_permiso_tipo"),)

    codigo = Column(Text, primary_key=True)
    modulo = Column(Text, nullable=False)
    descripcion = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    supervisable = Column(Boolean, nullable=False, default=False, server_default="false")
