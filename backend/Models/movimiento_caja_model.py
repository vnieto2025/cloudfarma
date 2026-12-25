from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, Uuid, ForeignKey, CheckConstraint, Index

TIPOS_MOVIMIENTO_CAJA = ["base", "venta", "cambio", "devolucion", "ingreso", "retiro", "apertura_cajon", "abono", "gasto", "anulacion_gasto", "reembolso_caja_menor"]


# Todo el dinero del turno, por método (solo inserción): de aquí sale el "debe tener" del arqueo (RN-TUR-02)
class MovimientoCajaModel(DeEmpresa, BASE):

    __tablename__ = "movimiento_caja"
    __table_args__ = (
        Index("movimiento_caja_turno", "turno_id"),
        CheckConstraint("tipo IN ('base','venta','cambio','devolucion','ingreso','retiro','apertura_cajon','abono','gasto','anulacion_gasto','reembolso_caja_menor')", name="ck_movimiento_caja_tipo"),
    )

    turno_id = Column(Uuid, ForeignKey("turno.id"), nullable=False)
    metodo_pago_id = Column(Uuid, ForeignKey("metodo_pago.id"))
    tipo = Column(Text, nullable=False)
    valor = Column(BigInteger, nullable=False)  # + entra a la caja, − sale
    venta_id = Column(Uuid)
    motivo = Column(Text)
    gasto_id = Column(Uuid, ForeignKey("gasto.id"))
    autorizacion_id = Column(Uuid)
    usuario_id = Column(Uuid, nullable=False)
