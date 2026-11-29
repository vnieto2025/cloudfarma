from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import DateTime, text as _texto, Column, BigInteger, Uuid, ForeignKey, CheckConstraint


# Precio de una presentación en una lista distinta de la de por defecto (convenio, mayorista)
class PrecioListaModel(Constructor, BASE):

    __tablename__ = "precio_lista"
    __table_args__ = (CheckConstraint("precio >= 0", name="ck_precio_lista_precio"),)

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    lista_precios_id = Column(Uuid, ForeignKey("lista_precios.id"), primary_key=True)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), primary_key=True)
    precio = Column(BigInteger, nullable=False)
    # La mantiene el trigger marcar_actualizado: la sincronización de la caja trae solo lo que cambió (F1-05 6.2)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=_texto("now()"))
