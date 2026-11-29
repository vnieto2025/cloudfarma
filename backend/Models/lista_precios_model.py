from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, UniqueConstraint, Index, text


class ListaPreciosModel(SinCreado, BASE):

    __tablename__ = "lista_precios"
    __table_args__ = (
        UniqueConstraint("empresa_id", "nombre"),
        Index("lista_precios_un_defecto", "empresa_id", unique=True, postgresql_where=text("defecto")),
    )

    nombre = Column(Text, nullable=False)
    defecto = Column(Boolean, nullable=False, default=False, server_default="false")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
