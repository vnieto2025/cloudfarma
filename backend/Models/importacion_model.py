from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, SmallInteger, Uuid, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB


# Importación con asistente (F1-03 §8): cargado → mapeado → validado → aplicado
class ImportacionModel(DeEmpresa, BASE):

    __tablename__ = "importacion"
    __table_args__ = (
        CheckConstraint("tipo IN ('productos','inventario_inicial','precios','migracion')", name="ck_importacion_tipo"),
        CheckConstraint("estado IN ('cargado','mapeado','validado','aplicado','fallido')", name="ck_importacion_estado"),
    )

    tipo = Column(Text, nullable=False)
    archivo_url = Column(Text, nullable=False)
    nombre_archivo = Column(Text)
    mapeo = Column(JSONB)
    estado = Column(Text, nullable=False, default="cargado", server_default="cargado")
    filas_total = Column(Integer)
    filas_ok = Column(Integer)
    filas_error = Column(Integer)
    errores_url = Column(Text)
    creado_por = Column(Uuid, nullable=False)
    # Trabajo en segundo plano (validar o aplicar archivos grandes): qué hace, cuánto lleva y su respuesta al terminar
    trabajo = Column(Text)
    progreso = Column(SmallInteger)
    resultado = Column(JSONB)
