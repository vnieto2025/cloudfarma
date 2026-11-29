from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Uuid, ForeignKey


# Sedes en las que trabaja un usuario
class UsuarioSedeModel(Constructor, BASE):

    __tablename__ = "usuario_sede"

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), primary_key=True)
    sede_id = Column(Uuid, ForeignKey("sede.id"), primary_key=True)
