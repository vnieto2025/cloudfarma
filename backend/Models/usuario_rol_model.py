from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Uuid, ForeignKey


class UsuarioRolModel(Constructor, BASE):

    __tablename__ = "usuario_rol"

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), primary_key=True)
    rol_id = Column(Uuid, ForeignKey("rol.id"), primary_key=True)
