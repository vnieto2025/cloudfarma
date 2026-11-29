from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, SmallInteger, Integer, LargeBinary, DateTime, UniqueConstraint
from sqlalchemy.dialects.postgresql import CITEXT


# Persona que entra a CloudFarma. El correo solo se repite entre empresas distintas (F1-01 §3)
class UsuarioModel(DeEmpresa, BASE):

    __tablename__ = "usuario"
    __table_args__ = (UniqueConstraint("empresa_id", "correo"),)

    nombre = Column(Text, nullable=False)
    correo = Column(CITEXT, nullable=False)
    telefono = Column(Text)
    # Cargo que se muestra bajo el nombre ("Dueña", "Regente de farmacia"): boceto de Configuración
    cargo = Column(Text)
    hash_clave = Column(Text, nullable=False)  # Argon2id
    debe_cambiar_clave = Column(Boolean, nullable=False, default=True, server_default="true")
    mfa_totp_secreto = Column(LargeBinary)  # cifrado en la aplicación
    # Último paso TOTP usado: un código ya usado no vuelve a servir
    mfa_ultimo_paso = Column(Integer)
    mfa_activo = Column(Boolean, nullable=False, default=False, server_default="false")
    intentos_fallidos = Column(SmallInteger, nullable=False, default=0, server_default="0")
    bloqueado_hasta = Column(DateTime(timezone=True))
    es_solo_lectura = Column(Boolean, nullable=False, default=False, server_default="false")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
