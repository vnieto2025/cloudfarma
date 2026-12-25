from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Integer, Date, LargeBinary, Uuid, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB

TIPOS_DOCUMENTO_SISMED = {"venta": "Venta", "compra": "Compra"}
TIPOS_ARCHIVO_SISMED = {"ventas": "Ventas", "compras": "Compras"}


# Exclusión manual de un documento del reporte SISMED, con motivo (RN-SIS-03). Solo inserción: volver a incluirlo es otra fila
# con accion = 'incluir'; manda la más reciente
class SismedExclusionModel(DeEmpresa, BASE):

    __tablename__ = "sismed_exclusion"
    __table_args__ = (
        CheckConstraint("documento_tipo IN ('venta','compra')", name="ck_sismed_exclusion_tipo"),
        CheckConstraint("accion IN ('excluir','incluir')", name="ck_sismed_exclusion_accion"),
        Index("sismed_exclusion_documento", "empresa_id", "documento_tipo", "documento_id"),
    )

    documento_tipo = Column(Text, nullable=False)
    documento_id = Column(Uuid, nullable=False)
    accion = Column(Text, nullable=False)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


# Archivo generado (F4-01 tarea 4.5): contenido, huella SHA-256, plantilla usada, quién y cuándo. Solo inserción
class SismedArchivoModel(DeEmpresa, BASE):

    __tablename__ = "sismed_archivo"
    __table_args__ = (
        CheckConstraint("tipo IN ('ventas','compras')", name="ck_sismed_archivo_tipo"),
        Index("sismed_archivo_periodo", "empresa_id", "desde", "tipo"),
    )

    desde = Column(Date, nullable=False)
    hasta = Column(Date, nullable=False)
    tipo = Column(Text, nullable=False)
    nombre = Column(Text, nullable=False)
    registros = Column(Integer, nullable=False)
    huella = Column(Text, nullable=False)
    contenido = Column(LargeBinary, nullable=False)
    plantilla = Column(JSONB, nullable=False)
    observaciones = Column(Integer, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
