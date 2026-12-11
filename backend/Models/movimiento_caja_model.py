from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, Uuid, ForeignKey, CheckConstraint

TIPOS_MOVIMIENTO_CAJA = ["base", "venta", "cambio", "devolucion", "ingreso", "retiro", "apertura_cajon", "abono"]


# Todo el dinero del turno, por método (solo inserción): de aquí sale el "debe tener" del arqueo (RN-TUR-02)
class MovimientoCajaModel(DeEmpresa, BASE):

    __tablename__ = "movimiento_caja"
    __table_args__ = (
        CheckConstraint("tipo IN ('base','venta','cambio','devolucion','ingreso','retiro','apertura_cajon','abono')", name="ck_movimiento_caja_tipo"),
    )

    turno_id = Column(Uuid, ForeignKey("turno.id"), nullable=False)
    metodo_pago_id = Column(Uuid, ForeignKey("metodo_pago.id"))
    tipo = Column(Text, nullable=False)
    valor = Column(BigInteger, nullable=False)  # + entra a la caja, − sale
    venta_id = Column(Uuid)
    motivo = Column(Text)
    autorizacion_id = Column(Uuid)
    usuario_id = Column(Uuid, nullable=False)
