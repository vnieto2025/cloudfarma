from Config.db import BASE
from Models.base import Registro
from sqlalchemy import Column, Text, SmallInteger, Date, CheckConstraint

PLANES = ["esencial", "profesional", "avanzado", "cadena"]
ESTADOS_EMPRESA = ["prueba", "activa", "suspendida", "cancelada"]


# Droguería cliente de CloudFarma. Su RLS es por id (política empresa_propia), no por empresa_id (F1-01 §3)
class EmpresaModel(Registro, BASE):

    __tablename__ = "empresa"
    __table_args__ = (
        CheckConstraint("plan IN ('esencial','profesional','avanzado','cadena')", name="ck_empresa_plan"),
        CheckConstraint("estado IN ('prueba','activa','suspendida','cancelada')", name="ck_empresa_estado"),
    )

    nit = Column(Text, nullable=False, unique=True)
    dv = Column(SmallInteger)
    razon_social = Column(Text, nullable=False)
    nombre_comercial = Column(Text, nullable=False)
    logo_url = Column(Text)
    plan = Column(Text, nullable=False, default="esencial", server_default="esencial")
    estado = Column(Text, nullable=False, default="prueba", server_default="prueba")
    prueba_hasta = Column(Date)
