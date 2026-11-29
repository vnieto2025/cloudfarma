from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now, nuevo_id
from sqlalchemy import Column, Text, Boolean, DateTime, Uuid, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB


# Catálogo maestro compartido entre empresas (F1-03 §4): solo datos descriptivos, nunca precios ni existencias.
# La API (cf_app) solo lo lee; lo escribe la curaduría de CloudFarma
class ProductoMaestroModel(Constructor, BASE):

    __tablename__ = "producto_maestro"
    __table_args__ = (
        CheckConstraint("liberacion IN ('inmediata','prolongada','retardada')", name="ck_maestro_liberacion"),
        CheckConstraint("tipo_venta IN ('libre','formula','controlado')", name="ck_maestro_tipo_venta"),
        Index("producto_maestro_gtin", "gtin", unique=True, postgresql_where=text("gtin IS NOT NULL")),
        Index("producto_maestro_nombre", "nombre", postgresql_using="gin", postgresql_ops={"nombre": "gin_trgm_ops"}),
    )

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    gtin = Column(Text)
    nombre = Column(Text, nullable=False)
    forma_farmaceutica = Column(Text)
    via = Column(Text)
    liberacion = Column(Text)
    laboratorio = Column(Text)
    registro_invima = Column(Text)
    cum = Column(Text)
    tipo_venta = Column(Text)
    principios = Column(JSONB)
    foto_url = Column(Text)
    fuente = Column(Text, nullable=False)
    verificado = Column(Boolean, nullable=False, default=False, server_default="false")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
