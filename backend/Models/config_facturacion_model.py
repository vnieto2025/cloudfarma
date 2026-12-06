from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Text, LargeBinary, DateTime, Uuid, ForeignKey, CheckConstraint, text

MODOS = ["basico", "pos_electronico", "factura_electronica"]


# Modo de operación de la empresa (F2-00 §11, ADR-012)
class ConfigFacturacionModel(Constructor, BASE):

    __tablename__ = "config_facturacion"
    __table_args__ = (
        CheckConstraint("modo IN ('basico','pos_electronico','factura_electronica')", name="ck_config_modo"),
        CheckConstraint("conector IS NULL OR conector ~ '^[a-z_]+$'", name="ck_config_conector"),
        CheckConstraint("modo = 'basico' OR conector IS NOT NULL", name="ck_config_conector_requerido"),
    )

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), primary_key=True)
    modo = Column(Text, nullable=False, default="basico", server_default="basico")
    conector = Column(Text)
    credenciales_cifradas = Column(LargeBinary)
    conector_probado_en = Column(DateTime(timezone=True))
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
