from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, Integer, BigInteger, CheckConstraint

TIPOS_IMPUESTO = ["iva", "inc", "bolsa", "saludable", "otro"]


# Impuesto configurable (F1-01 §4). Porcentaje en puntos básicos: 1900 = 19 %
class ImpuestoModel(SinCreado, BASE):

    __tablename__ = "impuesto"
    __table_args__ = (
        CheckConstraint("tipo IN ('iva','inc','bolsa','saludable','otro')", name="ck_impuesto_tipo"),
        CheckConstraint("porcentaje_bp >= 0", name="ck_impuesto_porcentaje"),
        CheckConstraint("valor_fijo >= 0", name="ck_impuesto_valor"),
        CheckConstraint("porcentaje_bp IS NOT NULL OR valor_fijo IS NOT NULL", name="ck_impuesto_valor_o_porcentaje"),
    )

    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    porcentaje_bp = Column(Integer)
    valor_fijo = Column(BigInteger)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
