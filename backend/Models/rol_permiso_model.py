from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Text, Uuid, ForeignKey, CheckConstraint

MODOS_PERMISO = ["directo", "con_supervisor"]


# Permiso de un rol: directo o con autorización del supervisor (F1-02 §4.3)
class RolPermisoModel(Constructor, BASE):

    __tablename__ = "rol_permiso"
    __table_args__ = (CheckConstraint("modo IN ('directo','con_supervisor')", name="ck_rol_permiso_modo"),)

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    rol_id = Column(Uuid, ForeignKey("rol.id"), primary_key=True)
    permiso = Column(Text, ForeignKey("permiso.codigo"), primary_key=True)
    modo = Column(Text, nullable=False, default="directo", server_default="directo")
