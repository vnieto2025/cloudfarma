from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, LargeBinary, DateTime, Uuid, ForeignKey, CheckConstraint

TIPOS_TERMINAL = ["pc", "tablet", "celular"]
METODOS_TERMINAL = ["webauthn", "token"]


# Equipo autorizado para operar caja (F1-02 §6): llave de acceso (WebAuthn) o token de dispositivo
class TerminalModel(DeEmpresa, BASE):

    __tablename__ = "terminal"
    __table_args__ = (
        CheckConstraint("tipo IN ('pc','tablet','celular')", name="ck_terminal_tipo"),
        CheckConstraint("metodo IN ('webauthn','token')", name="ck_terminal_metodo"),
        CheckConstraint("estado IN ('pendiente','activa','revocada')", name="ck_terminal_estado"),
        CheckConstraint("(metodo = 'webauthn' AND (estado <> 'activa' OR clave_publica IS NOT NULL)) "
                        "OR (metodo = 'token' AND (estado <> 'activa' OR token_hash IS NOT NULL))", name="ck_terminal_credencial"),
    )

    caja_id = Column(Uuid, ForeignKey("caja.id"))
    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    metodo = Column(Text, nullable=False)
    credencial_id = Column(LargeBinary)
    clave_publica = Column(LargeBinary)
    contador_firma = Column(BigInteger, default=0, server_default="0")
    token_hash = Column(Text)
    estado = Column(Text, nullable=False, default="pendiente", server_default="pendiente")
    codigo_emparejamiento_hash = Column(Text)
    codigo_vence_en = Column(DateTime(timezone=True))
    ultimo_uso = Column(DateTime(timezone=True))
    revocada_en = Column(DateTime(timezone=True))
    revocada_por = Column(Uuid)
