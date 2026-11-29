from Config.db import BASE
from Models.base import Constructor
from sqlalchemy import Column, Integer, Uuid, ForeignKey, CheckConstraint


class ConteoLineaModel(Constructor, BASE):

    __tablename__ = "conteo_linea"
    __table_args__ = (CheckConstraint("unidades_contadas >= 0", name="ck_conteo_contadas"),)

    empresa_id = Column(Uuid, ForeignKey("empresa.id"), nullable=False)
    conteo_id = Column(Uuid, ForeignKey("conteo.id"), primary_key=True)
    lote_id = Column(Uuid, ForeignKey("lote.id"), primary_key=True)
    unidades_sistema = Column(Integer, nullable=False, default=0)
    unidades_contadas = Column(Integer, nullable=False)
    cajas_cerradas_contadas = Column(Integer)
    sueltas_contadas = Column(Integer)
