from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Date, Uuid, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB


# Cierre del libro de movimientos de un grupo (controlados u otro grupo de libro, RN-CTR-03) por sede y periodo (F4-01 tarea 2.2).
# Solo inserción: guarda los saldos de cada producto y la huella del contenido; un periodo cerrado no cambia. Lo que se registra
# después con fecha de un periodo cerrado entra al libro del periodo abierto, con nota
class LibroCierreModel(DeEmpresa, BASE):

    __tablename__ = "libro_cierre"
    __table_args__ = (
        CheckConstraint("hasta >= desde", name="ck_libro_cierre_periodo"),
        UniqueConstraint("empresa_id", "sede_id", "grupo", "desde", name="uq_libro_cierre_periodo"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    grupo = Column(Text, nullable=False)  # "controlados" o el nombre del grupo de libro
    desde = Column(Date, nullable=False)
    hasta = Column(Date, nullable=False)
    saldos = Column(JSONB, nullable=False)  # [{producto_id, producto, unidad, inicial, entradas, salidas, final}]
    movimientos = Column(Integer, nullable=False)
    huella = Column(Text, nullable=False)  # sha256 de los saldos y los movimientos del periodo
    nota = Column(Text)
    cerrado_por = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
