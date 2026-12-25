from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, BigInteger, Integer, DateTime, Uuid, ForeignKey, CheckConstraint, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB

ESTADOS_VENTA = ["borrador", "en_espera", "descartada", "finalizada", "anulada", "con_devolucion"]


# Venta (F2-01 §0.1). Borrador y en espera guardan el carrito tal cual (no mueven inventario ni dinero);
# al finalizar se escriben líneas, lotes, pagos, movimientos y el documento en una transacción
class VentaModel(DeEmpresa, BASE):

    __tablename__ = "venta"
    __table_args__ = (
        CheckConstraint("estado IN ('borrador','en_espera','descartada','finalizada','anulada','con_devolucion')", name="ck_venta_estado"),
        UniqueConstraint("empresa_id", "clave_idempotencia"),
        Index("venta_abiertas", "caja_id", postgresql_where=text("estado IN ('borrador','en_espera')")),
        Index("venta_token", "token_publico", unique=True, postgresql_where=text("token_publico IS NOT NULL")),
        # Tablero (F3-01 bloque 7): ventas de la sede por fecha
        Index("venta_sede_fecha", "sede_id", "finalizada_en", postgresql_where=text("finalizada_en IS NOT NULL")),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    caja_id = Column(Uuid, ForeignKey("caja.id"), nullable=False)
    turno_id = Column(Uuid, ForeignKey("turno.id"))
    terminal_id = Column(Uuid)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    vendedor_id = Column(Uuid, ForeignKey("usuario.id"))
    cliente_id = Column(Uuid, ForeignKey("cliente.id"))
    lista_precios_id = Column(Uuid, ForeignKey("lista_precios.id"))
    estado = Column(Text, nullable=False)
    nombre_espera = Column(Text)
    carrito = Column(JSONB)
    subtotal = Column(BigInteger)
    descuentos = Column(BigInteger)
    impuestos = Column(BigInteger)
    total = Column(BigInteger)
    recibido_efectivo = Column(BigInteger)
    cambio = Column(BigInteger)
    pide_factura = Column(Boolean, nullable=False, default=False, server_default="false")
    clave_idempotencia = Column(Text)
    creada_sin_conexion = Column(Boolean, nullable=False, default=False, server_default="false")
    token_publico = Column(Text)
    segundos_atencion = Column(Integer)  # del primer producto al cobro; vacío si la venta estuvo en espera
    comprobante_canal = Column(Text)
    comprobante_destino = Column(Text)
    finalizada_en = Column(DateTime(timezone=True))
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
