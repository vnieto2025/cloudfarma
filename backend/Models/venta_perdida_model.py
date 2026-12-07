from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Uuid, ForeignKey, CheckConstraint, Index


# Venta perdida (F2-01 §2.4): el cliente pidió algo que no había. Alimenta compras y reportes. Solo inserción
class VentaPerdidaModel(DeEmpresa, BASE):

    __tablename__ = "venta_perdida"
    __table_args__ = (
        CheckConstraint("resultado IN ('nada','equivalente','parcial')", name="ck_venta_perdida_resultado"),
        CheckConstraint("unidades > 0", name="ck_venta_perdida_unidades"),
        Index("venta_perdida_sede", "sede_id", "creado_en"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    caja_id = Column(Uuid, ForeignKey("caja.id"))
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"))
    unidades = Column(Integer, nullable=False)
    resultado = Column(Text, nullable=False)
    equivalente_id = Column(Uuid, ForeignKey("producto.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
