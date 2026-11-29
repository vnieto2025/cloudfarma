from Config.db import BASE
from Models.base import Registro
from sqlalchemy import Column, Text, Date, Uuid, ForeignKey, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB


# Parámetro con vigencia (RN-PLA-03). empresa_id NULL = valor global de CloudFarma.
# No se modifica: un cambio es una nueva vigencia
class ParametroModel(Registro, BASE):

    __tablename__ = "parametro"
    __table_args__ = (
        CheckConstraint("vigente_hasta IS NULL OR vigente_hasta >= vigente_desde", name="ck_parametro_vigencia"),
        Index("parametro_vigente", "clave", "empresa_id", text("vigente_desde DESC")),
    )

    empresa_id = Column(Uuid, ForeignKey("empresa.id"))
    clave = Column(Text, nullable=False)
    valor = Column(JSONB, nullable=False)
    vigente_desde = Column(Date, nullable=False)
    vigente_hasta = Column(Date)
