from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, BigInteger, Uuid, ForeignKey


# Cada cambio de precio (solo inserción, trigger impedir_modificacion)
class HistorialPrecioModel(DeEmpresa, BASE):

    __tablename__ = "historial_precio"

    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), nullable=False)
    lista_precios_id = Column(Uuid)
    precio_anterior = Column(BigInteger)
    precio_nuevo = Column(BigInteger, nullable=False)
    usuario_id = Column(Uuid)
