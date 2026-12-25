from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint

TIPOS_ENLACE = ["definir_clave", "recuperar", "rescate_2fa"]


# Enlace de un solo uso que llega por correo para definir o recuperar la clave (F1-02 §3).
# Solo se guarda el SHA-256 del secreto; vence (24 h para definir, 30 min para recuperar)
class EnlaceAccesoModel(DeEmpresa, BASE):

    __tablename__ = "enlace_acceso"
    __table_args__ = (CheckConstraint("tipo IN ('definir_clave','recuperar','rescate_2fa')", name="ck_enlace_tipo"),)

    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    token_hash = Column(Text, nullable=False)
    vence_en = Column(DateTime(timezone=True), nullable=False)
    usado_en = Column(DateTime(timezone=True))
