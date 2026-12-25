from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Boolean, BigInteger, Uuid, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB


# Cierre del turno por método de pago (RN-TUR-03): esperado, contado y diferencia. No se edita (RN-TUR-06)
class ArqueoModel(DeEmpresa, BASE):

    __tablename__ = "arqueo"
    __table_args__ = (Index("arqueo_turno", "turno_id"),)

    turno_id = Column(Uuid, ForeignKey("turno.id"), nullable=False)
    metodo_pago_id = Column(Uuid, ForeignKey("metodo_pago.id"), nullable=False)
    esperado = Column(BigInteger, nullable=False)
    contado = Column(BigInteger, nullable=False)
    diferencia = Column(BigInteger, nullable=False)
    ciego = Column(Boolean, nullable=False, default=False, server_default="false")
    # Contador de billetes y monedas: {"100000": 2, "50000": 4}
    billetes = Column(JSONB)
    autorizacion_id = Column(Uuid)
