from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Uuid, ForeignKey


# Bitácora de cada intento con el proveedor (solo inserción)
class EnvioDocumentoModel(DeEmpresa, BASE):

    __tablename__ = "envio_documento"

    documento_id = Column(Uuid, ForeignKey("documento_venta.id"), nullable=False)
    conector = Column(Text, nullable=False)
    resultado = Column(Text, nullable=False)
    mensaje = Column(Text)
    duracion_ms = Column(Integer)
