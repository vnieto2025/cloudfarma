from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Text, Numeric, Uuid, ForeignKey, CheckConstraint

UNIDADES_CONCENTRACION = ["mg", "g", "mcg", "UI", "mL", "mg/mL", "mg/5mL", "mcg/mL", "UI/mL", "%"]


class ProductoPrincipioModel(Constructor, BASE):

    __tablename__ = "producto_principio"
    __table_args__ = (CheckConstraint("concentracion_valor > 0", name="ck_producto_principio_valor"),)

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    producto_id = Column(Uuid, ForeignKey("producto.id"), primary_key=True)
    principio_activo_id = Column(Uuid, ForeignKey("principio_activo.id"), primary_key=True)
    concentracion_valor = Column(Numeric(12, 4), nullable=False)
    concentracion_unidad = Column(Text, nullable=False)
