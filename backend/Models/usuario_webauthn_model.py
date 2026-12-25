from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, LargeBinary, DateTime, Uuid, ForeignKey, UniqueConstraint


# Llaves de acceso del usuario: 2FA y autorización del supervisor (F1-02 §5)
class UsuarioWebauthnModel(DeEmpresa, BASE):

    __tablename__ = "usuario_webauthn"
    __table_args__ = (UniqueConstraint("empresa_id", "credencial_id"),)

    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    credencial_id = Column(LargeBinary, nullable=False)
    clave_publica = Column(LargeBinary, nullable=False)
    contador_firma = Column(BigInteger, nullable=False, default=0, server_default="0")
    nombre = Column(Text)
    ultimo_uso = Column(DateTime(timezone=True))
