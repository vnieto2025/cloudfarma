from Config.db import BASE
from Models.base import Constructor
from Utils.tools import nuevo_id
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, text


class HistorialModoFacturacionModel(Constructor, BASE):

    __tablename__ = "historial_modo_facturacion"

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    modo_anterior = Column(Text)
    modo_nuevo = Column(Text, nullable=False)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    vigente_desde = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
