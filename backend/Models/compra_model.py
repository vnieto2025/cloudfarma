from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, BigInteger, Boolean, Date, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index, text

FORMAS_PAGO_COMPRA = ["contado", "credito"]


# Compra confirmada (11-04). Solo inserción (RN-COM-03): se corrige con devolución al proveedor o ajuste con motivo
class CompraModel(DeEmpresa, BASE):

    __tablename__ = "compra"
    __table_args__ = (
        UniqueConstraint("empresa_id", "proveedor_id", "factura_numero", name="uq_compra_factura"),
        CheckConstraint("origen IN ('manual','xml')", name="ck_compra_origen"),
        CheckConstraint("forma_pago IN ('contado','credito')", name="ck_compra_forma_pago"),
        CheckConstraint("forma_pago = 'contado' OR vence_en IS NOT NULL", name="ck_compra_credito_vence"),
        CheckConstraint("subtotal >= 0 AND impuestos >= 0 AND retenciones >= 0 AND total >= 0", name="ck_compra_valores"),
        Index("compra_sede_fecha", "empresa_id", "sede_id", "creado_en"),
        Index("compra_cufe", "empresa_id", "cufe", unique=True, postgresql_where=text("cufe IS NOT NULL")),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    proveedor_id = Column(Uuid, ForeignKey("proveedor.id"), nullable=False)
    borrador_id = Column(Uuid, ForeignKey("compra_borrador.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    factura_numero = Column(Text, nullable=False)
    fecha_factura = Column(Date, nullable=False)
    origen = Column(Text, nullable=False)
    cufe = Column(Text)
    forma_pago = Column(Text, nullable=False)
    plazo_dias = Column(Integer, nullable=False, default=0)
    vence_en = Column(Date)
    subtotal = Column(BigInteger, nullable=False)
    impuestos = Column(BigInteger, nullable=False)
    # Retenciones que trae la factura, escritas a mano [POR VERIFICAR con el contador]: el sistema no las calcula
    retenciones = Column(BigInteger, nullable=False, default=0)
    total = Column(BigInteger, nullable=False)
    # Si el IVA de la compra se sumó al costo del inventario (parámetro compra_costo_con_iva al confirmar)
    costo_con_iva = Column(Boolean, nullable=False)
    observacion = Column(Text)
