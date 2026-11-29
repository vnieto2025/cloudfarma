from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, Uuid, ForeignKey, UniqueConstraint, Index

SIN_LOTE = "SIN-LOTE"


# Un lote es (producto, número, vencimiento): el mismo número con otra fecha es otro lote (RN-INV-01)
class LoteModel(DeEmpresa, BASE):

    __tablename__ = "lote"
    __table_args__ = (
        UniqueConstraint("producto_id", "numero", "vence_en", postgresql_nulls_not_distinct=True),
        Index("lote_vencimiento", "empresa_id", "vence_en"),
    )

    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    numero = Column(Text, nullable=False)
    vence_en = Column(Date)
