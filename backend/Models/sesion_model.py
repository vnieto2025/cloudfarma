from Config.db import BASE
from Models.base import DeEmpresa
from Utils.tools import now
from sqlalchemy import Column, Text, Boolean, DateTime, Uuid, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import INET


# Sesión de un usuario con su refresh rotativo (F1-02 §3); el administrador la puede cerrar a distancia
class SesionModel(DeEmpresa, BASE):

    __tablename__ = "sesion"
    __table_args__ = (Index("sesion_activas", "empresa_id", "usuario_id", postgresql_where=text("fin IS NULL")),)

    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    terminal_id = Column(Uuid, ForeignKey("terminal.id"))
    terminal_verificada_en = Column(DateTime(timezone=True))
    ip = Column(INET)
    agente = Column(Text)
    refresh_hash = Column(Text, nullable=False)
    inicio = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
    ultimo_uso = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
    fin = Column(DateTime(timezone=True))
    motivo_fin = Column(Text)
    sospechosa = Column(Boolean, nullable=False, default=False, server_default="false")
