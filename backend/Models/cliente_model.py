from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, SmallInteger, BigInteger, DateTime, Uuid, ForeignKey, UniqueConstraint, CheckConstraint, Index, text

TIPOS_PERSONA = ["natural", "juridica"]


# Cliente de la droguería (11-01, F2-01 §5). "Consumidor final" no es una fila: es la venta sin cliente (RN-CLI-01).
# La lista de precios hace de "tipo de cliente" (RN-CLI-04, ADR-027). Los campos de la factura electrónica son opcionales
# aquí: se exigen al cobrar según el documento que va a salir (Utils/clientes.faltantes)
class ClienteModel(DeEmpresa, BASE):

    __tablename__ = "cliente"
    __table_args__ = (
        UniqueConstraint("empresa_id", "tipo_documento", "documento"),
        CheckConstraint("tipo_persona IN ('natural','juridica')", name="ck_cliente_tipo_persona"),
        CheckConstraint("documento ~ '^[0-9A-Za-z]{3,20}$'", name="ck_cliente_documento"),
        CheckConstraint("dv IS NULL OR dv BETWEEN 0 AND 9", name="ck_cliente_dv"),
        CheckConstraint("cupo_credito >= 0", name="ck_cliente_cupo"),
        Index("cliente_documento", "empresa_id", "documento"),
    )

    tipo_persona = Column(Text, nullable=False, default="natural", server_default="natural")
    tipo_documento = Column(Text, nullable=False)
    documento = Column(Text, nullable=False)
    dv = Column(SmallInteger)
    nombre = Column(Text, nullable=False)
    correo = Column(Text)
    telefono = Column(Text)
    direccion = Column(Text)
    municipio = Column(Text)
    responsabilidad_fiscal = Column(Text)
    lista_precios_id = Column(Uuid, ForeignKey("lista_precios.id"))
    cupo_credito = Column(BigInteger, nullable=False, default=0, server_default="0")
    comprobante_preferido = Column(Text)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
