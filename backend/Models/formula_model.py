from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, LargeBinary, Uuid, ForeignKey, Index


# Fórmula médica de una venta (F2-01 §4). Dato sensible (RG-18): los datos del paciente van cifrados en la aplicación y se
# buscan por una huella (HMAC del documento); la foto se guarda cifrada fuera de /media. Solo inserción
class FormulaModel(DeEmpresa, BASE):

    __tablename__ = "formula"
    __table_args__ = (
        Index("formula_venta", "venta_id"),
        Index("formula_paciente", "empresa_id", "paciente_huella"),
    )

    venta_id = Column(Uuid, ForeignKey("venta.id"), nullable=False)
    medico_id = Column(Uuid, ForeignKey("medico.id"), nullable=False)
    numero = Column(Text)
    fecha_expedicion = Column(Date, nullable=False)
    entidad = Column(Text)
    paciente_cifrado = Column(LargeBinary, nullable=False)
    paciente_huella = Column(Text, nullable=False)
    foto_archivo = Column(Text)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
