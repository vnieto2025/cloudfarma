from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, Integer, BigInteger, Boolean, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB

TIPOS_PROMOCION = {"descuento": "Descuento %", "precio": "Precio especial", "liquidacion": "Liquidación por vencimiento"}
# Escalones de la liquidación por vencimiento por defecto (RN-PRM-05): días que faltan → % de descuento
ESCALONES_LIQUIDACION = [{"dias": 90, "porcentaje": 10}, {"dias": 60, "porcentaje": 20}, {"dias": 30, "porcentaje": 30}]


# Promoción (12-promociones §12.1, F3-01 tarea 6.1). Es maestra: se edita (con auditoría) y no se borra, se termina.
# El alcance vacío significa "todos"; los controlados quedan fuera salvo que se marque (RN-PRM-03)
class PromocionModel(DeEmpresa, BASE):

    __tablename__ = "promocion"
    __table_args__ = (
        CheckConstraint("tipo IN ('descuento','precio','liquidacion')", name="ck_promocion_tipo"),
        CheckConstraint("estado IN ('activa','pausada','terminada')", name="ck_promocion_estado"),
        CheckConstraint("porcentaje IS NULL OR (porcentaje > 0 AND porcentaje <= 100)", name="ck_promocion_porcentaje"),
        CheckConstraint("precio IS NULL OR precio >= 0", name="ck_promocion_precio"),
        CheckConstraint("hasta IS NULL OR desde IS NULL OR hasta >= desde", name="ck_promocion_vigencia"),
        Index("promocion_estado", "empresa_id", "estado"),
    )

    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    porcentaje = Column(Integer)
    precio = Column(BigInteger)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"))
    escalones = Column(JSONB)
    # {"productos": [], "laboratorios": [], "categorias": [], "poblaciones": []}
    alcance = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    sedes = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    desde = Column(Date)
    hasta = Column(Date)
    dias = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    hora_desde = Column(Text)
    hora_hasta = Column(Text)
    acumulable = Column(Boolean, nullable=False, default=False, server_default="false")
    prioridad = Column(Integer, nullable=False, default=0, server_default="0")
    incluye_controlados = Column(Boolean, nullable=False, default=False, server_default="false")
    estado = Column(Text, nullable=False, default="activa", server_default="activa")
    # Piso de precio (RN-PRM-02): si deja algún producto bajo el costo o el margen mínimo, se autorizó al crearla o editarla
    bajo_costo_autorizado = Column(Boolean, nullable=False, default=False, server_default="false")
    autorizacion_id = Column(Uuid)
    creado_por = Column(Uuid, ForeignKey("usuario.id"))
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    terminada_en = Column(DateTime(timezone=True))
