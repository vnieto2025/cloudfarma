from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import DateTime, text as _texto, Column, Text, Boolean, Uuid, ForeignKey, UniqueConstraint, CheckConstraint

TIPOS_CODIGO = ["ean13", "ean8", "upc", "interno", "otro"]


# Un código no se repite dentro de la empresa (RN-COD-02); una presentación puede tener varios (RN-COD-04)
class CodigoBarrasModel(SinCreado, BASE):

    __tablename__ = "codigo_barras"
    __table_args__ = (
        UniqueConstraint("empresa_id", "codigo"),
        CheckConstraint("codigo ~ '^[0-9A-Za-z\\-]{4,40}$'", name="ck_codigo_formato"),
        CheckConstraint("tipo IN ('ean13','ean8','upc','interno','otro')", name="ck_codigo_tipo"),
    )

    presentacion_id = Column(Uuid, ForeignKey("presentacion.id"), nullable=False)
    codigo = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False)
    principal = Column(Boolean, nullable=False, default=False, server_default="false")
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    # La mantiene el trigger marcar_actualizado: la sincronización de la caja trae solo lo que cambió (F1-05 6.2)
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=_texto("now()"))
