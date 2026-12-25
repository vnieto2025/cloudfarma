from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Boolean, Date, DateTime, Uuid, ForeignKey, CheckConstraint, Index

ORIGENES_TOMA = {"manual": "Manual"}  # los sensores (F2) agregan su origen


# Toma de temperatura y humedad (F4-01 tareas 3.2 y 3.3). Solo inserción: una toma equivocada se anula (toma_anulacion) y se
# registra otra. Guarda el rango vigente al tomarla; fuera de rango obliga a la novedad (causa y acción, RN-TEM-02)
class TomaCondicionModel(DeEmpresa, BASE):

    __tablename__ = "toma_condicion"
    __table_args__ = (
        CheckConstraint("origen IN ('manual')", name="ck_toma_condicion_origen"),
        CheckConstraint("humedad IS NULL OR humedad BETWEEN 0 AND 100", name="ck_toma_condicion_humedad"),
        CheckConstraint("NOT fuera_de_rango OR (novedad_causa IS NOT NULL AND novedad_accion IS NOT NULL)", name="ck_toma_condicion_novedad"),
        Index("toma_area_fecha", "empresa_id", "area_id", "fecha"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    area_id = Column(Uuid, ForeignKey("area_condicion.id"), nullable=False)
    fecha = Column(Date, nullable=False)  # día local de la toma
    momento = Column(Text, nullable=False)  # hora programada: "08:00"
    temperatura = Column(Integer, nullable=False)  # décimas de °C
    humedad = Column(Integer)
    rango = Column(Text, nullable=False)  # rango vigente al tomarla, legible: "2,0 a 8,0 °C"
    fuera_de_rango = Column(Boolean, nullable=False)
    novedad_causa = Column(Text)
    novedad_accion = Column(Text)
    origen = Column(Text, nullable=False, default="manual", server_default="manual")
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


class TomaAnulacionModel(DeEmpresa, BASE):

    __tablename__ = "toma_anulacion"

    toma_id = Column(Uuid, ForeignKey("toma_condicion.id"), nullable=False, unique=True)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
