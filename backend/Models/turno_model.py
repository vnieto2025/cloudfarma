from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, Index, text


# Turno de caja (modulos/11-07, F2-01 §1): un cajero y una caja tienen a lo sumo un turno abierto
class TurnoModel(DeEmpresa, BASE):

    __tablename__ = "turno"
    __table_args__ = (
        Index("turno_sede_cierre", "sede_id", "cerrado_en"),
        CheckConstraint("estado IN ('abierto','por_cerrar','cerrado')", name="ck_turno_estado"),
        CheckConstraint("base >= 0", name="ck_turno_base"),
        Index("turno_caja_abierta", "caja_id", unique=True, postgresql_where=text("estado = 'abierto'")),
        Index("turno_usuario_abierto", "usuario_id", unique=True, postgresql_where=text("estado = 'abierto'")),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    caja_id = Column(Uuid, ForeignKey("caja.id"), nullable=False)
    terminal_id = Column(Uuid, ForeignKey("terminal.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    base = Column(BigInteger, nullable=False)
    estado = Column(Text, nullable=False, default="abierto", server_default="abierto")
    abierto_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    cerrado_en = Column(DateTime(timezone=True))
    cerrado_por = Column(Uuid)
    nota = Column(Text)
