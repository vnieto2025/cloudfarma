from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, SmallInteger, UniqueConstraint, CheckConstraint

TIPOS_METODO = ["efectivo", "transferencia", "tarjeta", "credito", "financiera", "otro", "saldo_favor"]
# Medios que no son dinero de la caja: no entran al arqueo
SIN_DINERO = ("credito", "saldo_favor")


# Medios de pago activos de la empresa (Configuración → Métodos de pago, modulos/11-14)
class MetodoPagoModel(SinCreado, BASE):

    __tablename__ = "metodo_pago"
    __table_args__ = (
        UniqueConstraint("empresa_id", "nombre"),
        CheckConstraint("tipo IN ('efectivo','transferencia','tarjeta','credito','financiera','otro','saldo_favor')", name="ck_metodo_tipo"),
    )

    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    requiere_referencia = Column(Boolean, nullable=False, default=False, server_default="false")
    # Arqueo ciego de este método: al cerrar, el cajero cuenta sin ver el esperado (RN-TUR-04)
    conteo_manual = Column(Boolean, nullable=False, default=False, server_default="false")
    orden = Column(SmallInteger, nullable=False, default=100, server_default="100")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
