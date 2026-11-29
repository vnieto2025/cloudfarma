from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, SmallInteger, Uuid, ForeignKey, UniqueConstraint, CheckConstraint

GRUPOS_CATEGORIA = ["etico", "popular", "cuidado_personal", "bebe", "dispositivo", "servicio", "otro"]
# Grupos cuyos productos son medicamentos: piden principio activo, forma e INVIMA (F1-03 §2)
GRUPOS_MEDICAMENTO = ["etico", "popular"]


class CategoriaModel(SinCreado, BASE):

    __tablename__ = "categoria"
    __table_args__ = (
        UniqueConstraint("empresa_id", "padre_id", "nombre"),
        CheckConstraint("grupo IN ('etico','popular','cuidado_personal','bebe','dispositivo','servicio','otro')", name="ck_categoria_grupo"),
    )

    padre_id = Column(Uuid, ForeignKey("categoria.id"))
    nombre = Column(Text, nullable=False)
    grupo = Column(Text)
    orden = Column(SmallInteger, nullable=False, default=100, server_default="100")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
