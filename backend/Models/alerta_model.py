from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, DateTime, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB

CLASES_ALERTA = {"operativa": "Operativa", "inteligente": "Para revisar"}
ESTADOS_ALERTA = {"nueva": "Nueva", "vista": "Vista", "resuelta": "Resuelta"}


# Alerta (13-alertas §13.1 y §13.2, F3-01 tareas 7.3 y 7.4). La calcula el sistema al abrir el tablero y se guarda para llevar su
# estado: nueva → vista → resuelta. Una por clave (tipo + sede + objeto, y la semana en las inteligentes). Si la condición
# desaparece la resuelve el sistema (resuelta_por NULL) y vuelve a abrirse si reaparece; la resuelta a mano no se reabre.
# Es maestra: cambia de estado y no se borra
class AlertaModel(DeEmpresa, BASE):

    __tablename__ = "alerta"
    __table_args__ = (
        CheckConstraint("clase IN ('operativa','inteligente')", name="ck_alerta_clase"),
        CheckConstraint("nivel IN ('rojo','ambar','info')", name="ck_alerta_nivel"),
        CheckConstraint("estado IN ('nueva','vista','resuelta')", name="ck_alerta_estado"),
        UniqueConstraint("empresa_id", "clave", name="uq_alerta_clave"),
        Index("alerta_abiertas", "empresa_id", "sede_id", postgresql_where=text("estado <> 'resuelta'")),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"))
    clase = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    clave = Column(Text, nullable=False)
    nivel = Column(Text, nullable=False)
    titulo = Column(Text, nullable=False)
    detalle = Column(Text)
    accion = Column(Text)  # texto del enlace: "Ver detalle", "Revisar turnos"…
    ruta = Column(Text)  # nombre de la ruta de la pantalla
    consulta = Column(JSONB)  # parámetros de la ruta
    datos = Column(JSONB)
    estado = Column(Text, nullable=False, default="nueva", server_default="nueva")
    vista_en = Column(DateTime(timezone=True))
    vista_por = Column(Uuid, ForeignKey("usuario.id"))
    resuelta_en = Column(DateTime(timezone=True))
    resuelta_por = Column(Uuid, ForeignKey("usuario.id"))  # NULL: la resolvió el sistema
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
