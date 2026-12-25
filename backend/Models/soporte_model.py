from Config.db import BASE
from Models.base import Registro
from sqlalchemy import Column, Text, Boolean, SmallInteger, Integer, LargeBinary, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import CITEXT, INET, JSONB

# Tablas de la plataforma (F4-01 bloque 7): no son de ninguna droguería, por eso no llevan empresa_id ni RLS.
# La empresa a la que se refieren va en empresa_ref. Solo las leen las rutas /soporte


# Persona de CloudFarma que atiende soporte. Se crea en el servidor con soporte.py; la API no puede crear ni borrar
class SoporteUsuarioModel(Registro, BASE):

    __tablename__ = "soporte_usuario"

    nombre = Column(Text, nullable=False)
    correo = Column(CITEXT, nullable=False, unique=True)
    hash_clave = Column(Text, nullable=False)
    totp_secreto = Column(LargeBinary, nullable=False)
    ultimo_paso = Column(Integer)
    intentos_fallidos = Column(SmallInteger, nullable=False, default=0, server_default="0")
    bloqueado_hasta = Column(DateTime(timezone=True))
    activo = Column(Boolean, nullable=False, default=True, server_default="true")


class SoporteSesionModel(Registro, BASE):

    __tablename__ = "soporte_sesion"

    soporte_usuario_id = Column(Uuid, ForeignKey("soporte_usuario.id"), nullable=False)
    ip = Column(INET)
    vence_en = Column(DateTime(timezone=True), nullable=False)
    fin = Column(DateTime(timezone=True))


# Solo inserción (trigger impedir_modificacion)
class SoporteAuditoriaModel(Registro, BASE):

    __tablename__ = "soporte_auditoria"

    soporte_usuario_id = Column(Uuid, ForeignKey("soporte_usuario.id"))
    empresa_ref = Column(Uuid)
    accion = Column(Text, nullable=False)
    detalle = Column(JSONB)
    ip = Column(INET)


# Errores del servidor y de la interfaz (F4-01 tarea 7.8), agrupados por huella. Sin datos de la petición
class EventoErrorModel(Registro, BASE):

    __tablename__ = "evento_error"
    __table_args__ = (
        CheckConstraint("origen IN ('servidor','interfaz')", name="ck_evento_origen"),
        Index("evento_error_reciente", text("ultimo_en DESC")),
    )

    huella = Column(Text, nullable=False, unique=True)
    origen = Column(Text, nullable=False)
    ruta = Column(Text)
    tipo = Column(Text, nullable=False)
    mensaje = Column(Text)
    detalle = Column(Text)
    empresa_ref = Column(Uuid)
    veces = Column(Integer, nullable=False, default=1, server_default="1")
    ultimo_en = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    resuelto_en = Column(DateTime(timezone=True))
