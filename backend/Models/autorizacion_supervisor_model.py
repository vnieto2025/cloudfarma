from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint


# Autorización de un solo uso que da un supervisor para una acción protegida (F1-02 §5)
class AutorizacionSupervisorModel(DeEmpresa, BASE):

    __tablename__ = "autorizacion_supervisor"
    __table_args__ = (
        CheckConstraint("length(trim(motivo)) >= 3", name="ck_autorizacion_motivo"),
        # Nadie se autoriza a sí mismo
        CheckConstraint("solicitante_id <> supervisor_id", name="ck_autorizacion_distintos"),
    )

    permiso = Column(Text, ForeignKey("permiso.codigo"), nullable=False)
    solicitante_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    supervisor_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    terminal_id = Column(Uuid, ForeignKey("terminal.id"))
    entidad = Column(Text)
    entidad_id = Column(Uuid)
    motivo = Column(Text, nullable=False)
    token_hash = Column(Text, nullable=False)
    vence_en = Column(DateTime(timezone=True), nullable=False)
    usada_en = Column(DateTime(timezone=True))
