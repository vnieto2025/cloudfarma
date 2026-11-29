from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, SmallInteger, Uuid, ForeignKey, Index, text


# Máximo 1 principal + 4 de galería, con miniaturas de 96 y 320 px (F1-03 §7)
class FotoProductoModel(SinCreado, BASE):

    __tablename__ = "foto_producto"
    __table_args__ = (Index("foto_un_principal", "producto_id", unique=True, postgresql_where=text("principal AND activo")),)

    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    url = Column(Text, nullable=False)
    miniatura_96 = Column(Text)
    miniatura_320 = Column(Text)
    principal = Column(Boolean, nullable=False, default=False, server_default="false")
    orden = Column(SmallInteger, nullable=False, default=0, server_default="0")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
