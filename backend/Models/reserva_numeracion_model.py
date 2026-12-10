from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text


# Bloque de números reservado para una caja (F2-00 §8): los usa la caja cuando vende sin conexión. Los números ya salieron
# del rango (no los usa nadie más); los que no se usen se liberan al cerrar el turno y quedan como saltos auditados
class ReservaNumeracionModel(DeEmpresa, BASE):

    __tablename__ = "reserva_numeracion"
    __table_args__ = (
        CheckConstraint("hasta >= desde", name="ck_reserva_rango"),
        Index("reserva_caja_vigente", "caja_id", "tipo", postgresql_where=text("liberada_en IS NULL")),
    )

    caja_id = Column(Uuid, ForeignKey("caja.id"), nullable=False)
    terminal_id = Column(Uuid)
    numeracion_id = Column(Uuid, ForeignKey("numeracion.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    prefijo = Column(Text, nullable=False)
    desde = Column(BigInteger, nullable=False)
    hasta = Column(BigInteger, nullable=False)
    liberada_en = Column(DateTime(timezone=True))
