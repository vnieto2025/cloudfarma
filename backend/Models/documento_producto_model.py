from Config.db import BASE
from Models.base import SinCreado
from sqlalchemy import Column, Text, Boolean, Date, Uuid, ForeignKey, CheckConstraint

TIPOS_DOCUMENTO = ["registro_invima", "ficha_tecnica", "certificado_analisis", "otro"]


class DocumentoProductoModel(SinCreado, BASE):

    __tablename__ = "documento_producto"
    __table_args__ = (
        CheckConstraint("tipo IN ('registro_invima','ficha_tecnica','certificado_analisis','otro')", name="ck_documento_tipo"),
    )

    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    archivo_url = Column(Text, nullable=False)
    nombre_archivo = Column(Text)
    vence_en = Column(Date)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
