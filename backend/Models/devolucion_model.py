from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, Uuid, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB

MOTIVOS_DEVOLUCION = {"desistio": "Cliente desistió", "equivocado": "Producto equivocado", "defectuoso": "Defectuoso",
                      "error_precio": "Error de precio", "vencido": "Vencido", "otro": "Otro"}


# Devolución o anulación de una venta (F2-01 §7 y §8). Solo inserción: la venta nunca se edita, se le agregan devoluciones (RG-01)
class DevolucionModel(DeEmpresa, BASE):

    __tablename__ = "devolucion"
    __table_args__ = (
        CheckConstraint("tipo IN ('devolucion','anulacion')", name="ck_devolucion_tipo"),
        CheckConstraint("motivo IN ('desistio','equivocado','defectuoso','error_precio','vencido','otro')", name="ck_devolucion_motivo"),
        CheckConstraint("medio IN ('mismos_medios','efectivo','saldo_favor','abono_credito')", name="ck_devolucion_medio"),
        CheckConstraint("total >= 0", name="ck_devolucion_total"),
        Index("devolucion_venta", "venta_id"),
        Index("devolucion_sede_fecha", "sede_id", "creado_en"),
    )

    venta_id = Column(Uuid, ForeignKey("venta.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    caja_id = Column(Uuid, ForeignKey("caja.id"), nullable=False)
    turno_id = Column(Uuid, ForeignKey("turno.id"), nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    motivo = Column(Text, nullable=False)
    observacion = Column(Text)
    medio = Column(Text, nullable=False)
    total = Column(BigInteger, nullable=False)
    reembolsos = Column(JSONB, nullable=False)  # [{metodo_pago_id, nombre, valor}]
    documento_id = Column(Uuid, ForeignKey("documento_venta.id"))
    autorizacion_id = Column(Uuid)
