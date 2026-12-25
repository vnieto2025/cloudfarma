from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import DateTime, text as _texto, Column, Text, Boolean, Integer, BigInteger, Uuid, ForeignKey, UniqueConstraint, CheckConstraint


# Forma de vender o comprar un producto: Caja x50 = 50 unidades mínimas; con su precio propio (RG-11)
class PresentacionModel(SinCreado, BASE):

    __tablename__ = "presentacion"
    __table_args__ = (
        UniqueConstraint("producto_id", "factor_unidades", "nombre"),
        CheckConstraint("factor_unidades >= 1", name="ck_presentacion_factor"),
        CheckConstraint("precio_base >= 0", name="ck_presentacion_precio"),
        CheckConstraint("precio_maximo IS NULL OR precio_maximo > 0", name="ck_presentacion_precio_maximo"),
    )

    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    nombre = Column(Text, nullable=False)
    factor_unidades = Column(Integer, nullable=False)
    es_venta = Column(Boolean, nullable=False, default=True, server_default="true")
    es_compra = Column(Boolean, nullable=False, default=False, server_default="false")
    precio_base = Column(BigInteger)
    precio_maximo = Column(BigInteger)  # precio máximo regulado (RN-PRM-09) [POR VERIFICAR]
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    # La mantiene el trigger marcar_actualizado: la sincronización de la caja trae solo lo que cambió (F1-05 6.2)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=_texto("now()"))
