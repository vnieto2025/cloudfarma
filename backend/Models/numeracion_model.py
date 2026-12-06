from Config.db import BASE
from Models.base import Constructor
from Utils.tools import nuevo_id
from sqlalchemy import Column, Text, Boolean, BigInteger, Date, Uuid, ForeignKey, CheckConstraint

TIPOS_NUMERACION = ["comprobante_interno", "devolucion_interna", "tiquete_pos", "nota_ajuste_pos", "factura", "nota_credito"]


# Rangos de numeración internos y DIAN por sede (y caja opcional) (F2-00 §8)
class NumeracionModel(Constructor, BASE):

    __tablename__ = "numeracion"
    __table_args__ = (
        CheckConstraint("tipo IN ('comprobante_interno','devolucion_interna','tiquete_pos','nota_ajuste_pos','factura','nota_credito')",
                        name="ck_numeracion_tipo"),
        CheckConstraint("desde > 0", name="ck_numeracion_desde"),
        CheckConstraint("hasta IS NULL OR hasta >= desde", name="ck_numeracion_hasta"),
        CheckConstraint("siguiente >= desde", name="ck_numeracion_siguiente"),
        CheckConstraint("tipo IN ('comprobante_interno','devolucion_interna') OR "
                        "(hasta IS NOT NULL AND resolucion_numero IS NOT NULL AND vigente_hasta IS NOT NULL)", name="ck_numeracion_dian"),
    )

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    caja_id = Column(Uuid, ForeignKey("caja.id"))
    tipo = Column(Text, nullable=False)
    prefijo = Column(Text, nullable=False)
    desde = Column(BigInteger, nullable=False)
    hasta = Column(BigInteger)
    siguiente = Column(BigInteger, nullable=False)
    resolucion_numero = Column(Text)
    resolucion_fecha = Column(Date)
    vigente_desde = Column(Date)
    vigente_hasta = Column(Date)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
