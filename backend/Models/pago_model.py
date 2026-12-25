from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, Uuid, ForeignKey, CheckConstraint, Index


# Pago aplicado a la venta (solo inserción). En efectivo, `valor` es lo aplicado; el recibido y el cambio quedan en la venta
class PagoModel(DeEmpresa, BASE):

    __tablename__ = "pago"
    __table_args__ = (CheckConstraint("valor > 0", name="ck_pago_valor"), Index("pago_venta", "venta_id"))

    venta_id = Column(Uuid, ForeignKey("venta.id"), nullable=False)
    metodo_pago_id = Column(Uuid, ForeignKey("metodo_pago.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)
    referencia = Column(Text)
