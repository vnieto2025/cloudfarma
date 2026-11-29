from Config.db import BASE
from Models.base import Constructor
from Utils.tools import now, nuevo_id
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint, text


# Traslado entre ubicaciones; sus líneas son los movimientos traslado_salida / traslado_entrada (F1-04 §9.3)
class TrasladoModel(Constructor, BASE):

    __tablename__ = "traslado"
    __table_args__ = (
        CheckConstraint("estado IN ('en_transito','recibido','anulado')", name="ck_traslado_estado"),
        CheckConstraint("origen_ubicacion_id <> destino_ubicacion_id", name="ck_traslado_distintas"),
    )

    id = Column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    origen_ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    destino_ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    estado = Column(Text, nullable=False)
    motivo = Column(Text)
    enviado_por = Column(Uuid, nullable=False)
    enviado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
    recibido_por = Column(Uuid)
    recibido_en = Column(DateTime(timezone=True))
