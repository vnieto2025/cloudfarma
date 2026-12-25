from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Uuid, ForeignKey, UniqueConstraint


# Reportes marcados con estrella por cada usuario (11-13, boceto 23). Es una preferencia: quitar la estrella borra la fila
class ReporteFavoritoModel(DeEmpresa, BASE):

    __tablename__ = "reporte_favorito"
    __table_args__ = (UniqueConstraint("usuario_id", "clave", name="uq_reporte_favorito"),)

    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    clave = Column(Text, nullable=False)
