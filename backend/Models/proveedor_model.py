from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, SmallInteger, Integer, DateTime, UniqueConstraint, CheckConstraint, text


# Proveedor de mercancía (11-04, 14-modelo-de-datos §14.6). Maestro: se inactiva, no se borra (RG-01)
class ProveedorModel(DeEmpresa, BASE):

    __tablename__ = "proveedor"
    __table_args__ = (
        UniqueConstraint("empresa_id", "nit", name="uq_proveedor_nit"),
        CheckConstraint("plazo_dias >= 0", name="ck_proveedor_plazo"),
        CheckConstraint("pronto_pago_bp BETWEEN 0 AND 10000", name="ck_proveedor_pronto_pago"),
        CheckConstraint("pronto_pago_dias >= 0", name="ck_proveedor_pronto_pago_dias"),
    )

    nit = Column(Text, nullable=False)
    dv = Column(SmallInteger)
    nombre = Column(Text, nullable=False)
    contacto = Column(Text)
    telefono = Column(Text)
    correo = Column(Text)
    plazo_dias = Column(Integer, nullable=False, default=0, server_default="0")
    # Descuento por pronto pago (RN-COM-05): porcentaje en puntos básicos si se paga dentro de pronto_pago_dias
    pronto_pago_bp = Column(Integer, nullable=False, default=0, server_default="0")
    pronto_pago_dias = Column(Integer, nullable=False, default=0, server_default="0")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
