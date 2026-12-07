from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Integer, Boolean, LargeBinary, Uuid, ForeignKey, CheckConstraint, Index


# Línea de la venta que cubre una fórmula: cantidad formulada y dispensada (dispensación parcial) y, en los controlados,
# los datos que pide la norma (recetario oficial, cifrado) [POR VERIFICAR P-03]. Solo inserción
class FormulaLineaModel(DeEmpresa, BASE):

    __tablename__ = "formula_linea"
    __table_args__ = (
        CheckConstraint("dispensada_unidades > 0 AND formulada_unidades >= dispensada_unidades", name="ck_formula_linea_cantidades"),
        Index("formula_linea_formula", "formula_id"),
    )

    formula_id = Column(Uuid, ForeignKey("formula.id"), nullable=False)
    venta_linea_id = Column(Uuid, ForeignKey("venta_linea.id"), nullable=False, unique=True)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    formulada_unidades = Column(Integer, nullable=False)
    dispensada_unidades = Column(Integer, nullable=False)
    parcial = Column(Boolean, nullable=False, default=False, server_default="false")
    controlado = Column(Boolean, nullable=False, default=False, server_default="false")
    controlado_cifrado = Column(LargeBinary)
