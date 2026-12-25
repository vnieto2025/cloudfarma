from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Boolean, Uuid, ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB

TIPOS_AREA = {"ambiente": "Ambiente", "nevera": "Nevera", "otra": "Otra"}


# Área de registro de condiciones (11-11 RN-TEM-01 y RN-TEM-03, F4-01 tarea 3.1): ambiente, nevera u otra por sede, con su rango de
# temperatura (en décimas de grado) y de humedad (en %, opcional) y los horarios de las tomas. Es maestra: se inactiva, no se borra
class AreaCondicionModel(DeEmpresa, BASE):

    __tablename__ = "area_condicion"
    __table_args__ = (
        CheckConstraint("tipo IN ('ambiente','nevera','otra')", name="ck_area_condicion_tipo"),
        CheckConstraint("temperatura_max > temperatura_min", name="ck_area_condicion_temperatura"),
        CheckConstraint("humedad_min IS NULL OR (humedad_max > humedad_min AND humedad_min >= 0 AND humedad_max <= 100)",
                        name="ck_area_condicion_humedad"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    temperatura_min = Column(Integer, nullable=False)  # décimas de °C
    temperatura_max = Column(Integer, nullable=False)
    humedad_min = Column(Integer)  # %
    humedad_max = Column(Integer)
    horarios = Column(JSONB, nullable=False)  # [{"hora": "08:00", "nombre": "Mañana"}, ...]
    orden = Column(Integer, nullable=False, default=0, server_default="0")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
