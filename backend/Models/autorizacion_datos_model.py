from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, Uuid, ForeignKey, CheckConstraint, Index


# Autorizaciones de datos del cliente (RG-17, RN-CLI-02): una fila por cambio, nunca se edita. La vigente es la última
# de cada finalidad. Evidencia: quién, cuándo, desde qué terminal y por qué canal
class AutorizacionDatosModel(DeEmpresa, BASE):

    __tablename__ = "autorizacion_datos"
    __table_args__ = (
        CheckConstraint("finalidad IN ('comprobante','promociones')", name="ck_autorizacion_finalidad"),
        Index("autorizacion_datos_cliente", "cliente_id", "finalidad", "creado_en"),
    )

    cliente_id = Column(Uuid, ForeignKey("cliente.id"), nullable=False)
    finalidad = Column(Text, nullable=False)
    otorgada = Column(Boolean, nullable=False)
    canal = Column(Text, nullable=False)
    terminal_id = Column(Uuid)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
