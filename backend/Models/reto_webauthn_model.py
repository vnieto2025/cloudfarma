from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, LargeBinary, DateTime, Uuid, ForeignKey, CheckConstraint


# Reto de una llave de acceso (F4-01 tarea 7.1): vence en 5 minutos y se usa una sola vez
class RetoWebauthnModel(DeEmpresa, BASE):

    __tablename__ = "reto_webauthn"
    __table_args__ = (CheckConstraint("uso IN ('registrar','ingresar','supervisor','terminal_registrar','terminal_verificar')", name="ck_reto_uso"),)

    usuario_id = Column(Uuid, ForeignKey("usuario.id"))
    terminal_id = Column(Uuid, ForeignKey("terminal.id"))
    uso = Column(Text, nullable=False)
    desafio = Column(LargeBinary, nullable=False)
    vence_en = Column(DateTime(timezone=True), nullable=False)
    usado_en = Column(DateTime(timezone=True))
