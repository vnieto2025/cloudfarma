from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, Uuid, Index, text
from sqlalchemy.dialects.postgresql import INET, JSONB


# Auditoría: solo inserción (trigger impedir_modificacion), en la misma transacción de la acción (F1-02 §7)
class AuditoriaModel(DeEmpresa, BASE):

    __tablename__ = "auditoria"
    __table_args__ = (
        Index("auditoria_busqueda", "empresa_id", text("creado_en DESC")),
        Index("auditoria_entidad", "empresa_id", "entidad", "entidad_id"),
    )

    usuario_id = Column(Uuid)
    terminal_id = Column(Uuid)
    sesion_id = Column(Uuid)
    ip = Column(INET)
    accion = Column(Text, nullable=False)
    entidad = Column(Text)
    entidad_id = Column(Uuid)
    antes = Column(JSONB)
    despues = Column(JSONB)
    motivo = Column(Text)
    autorizacion_id = Column(Uuid)
    sensible = Column(Boolean, nullable=False, default=False, server_default="false")
