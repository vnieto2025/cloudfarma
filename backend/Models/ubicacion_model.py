from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, SmallInteger, Uuid, ForeignKey, UniqueConstraint, CheckConstraint

CONDICIONES = ["ambiente", "refrigerado", "control_especial", "cuarentena", "devoluciones"]
NO_VENDIBLES = ["cuarentena", "devoluciones"]


# Árbol de ubicaciones por sede (sede → zona → mueble → nivel). Solo las hojas guardan existencias (F1-04 §4)
class UbicacionModel(SinCreado, BASE):

    __tablename__ = "ubicacion"
    __table_args__ = (
        UniqueConstraint("empresa_id", "codigo"),
        CheckConstraint("condicion IN ('ambiente','refrigerado','control_especial','cuarentena','devoluciones')", name="ck_ubicacion_condicion"),
        CheckConstraint("condicion NOT IN ('cuarentena','devoluciones') OR vendible = false", name="ck_ubicacion_no_vendible"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    padre_id = Column(Uuid, ForeignKey("ubicacion.id"))
    nombre = Column(Text, nullable=False)
    descripcion = Column(Text)
    codigo = Column(Text, nullable=False)
    condicion = Column(Text, nullable=False, default="ambiente", server_default="ambiente")
    vendible = Column(Boolean, nullable=False, default=True, server_default="true")
    prioridad_venta = Column(SmallInteger, nullable=False, default=100, server_default="100")
    temp_min_c10 = Column(SmallInteger)
    temp_max_c10 = Column(SmallInteger)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
