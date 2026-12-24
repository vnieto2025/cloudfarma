from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Boolean, Integer, BigInteger, DateTime, Uuid, ForeignKey, CheckConstraint, Index

TIPOS_MOVIMIENTO = ["carga_inicial", "compra", "venta", "devolucion_venta", "devolucion_proveedor", "traslado_salida",
                    "traslado_entrada", "ajuste_positivo", "ajuste_negativo", "merma", "anulacion"]


# Toda variación de existencia es un movimiento (solo inserción, trigger impedir_modificacion) (F1-04 §1)
class MovimientoInventarioModel(DeEmpresa, BASE):

    __tablename__ = "movimiento_inventario"
    __table_args__ = (
        CheckConstraint("tipo IN ('carga_inicial','compra','venta','devolucion_venta','devolucion_proveedor','traslado_salida',"
                        "'traslado_entrada','ajuste_positivo','ajuste_negativo','merma','anulacion')", name="ck_movimiento_tipo"),
        CheckConstraint("unidades <> 0", name="ck_movimiento_unidades"),
        CheckConstraint("costo_unitario_milesimas >= 0", name="ck_movimiento_costo"),
        CheckConstraint("tipo NOT IN ('ajuste_positivo','ajuste_negativo','merma','anulacion') OR motivo IS NOT NULL", name="ck_movimiento_motivo"),
        Index("kardex", "empresa_id", "producto_id", "ocurrido_en"),
        Index("mov_documento", "empresa_id", "documento_tipo", "documento_id"),
        Index("mov_sede_fecha", "empresa_id", "sede_id", "ocurrido_en"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    producto_id = Column(Uuid, ForeignKey("producto.id"), nullable=False)
    lote_id = Column(Uuid, ForeignKey("lote.id"), nullable=False)
    ubicacion_id = Column(Uuid, ForeignKey("ubicacion.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    unidades = Column(Integer, nullable=False)
    delta_caja_abierta = Column(Integer, nullable=False, default=0, server_default="0")
    costo_unitario_milesimas = Column(BigInteger)
    documento_tipo = Column(Text, nullable=False)
    documento_id = Column(Uuid, nullable=False)
    movimiento_origen_id = Column(Uuid, ForeignKey("movimiento_inventario.id"))
    motivo = Column(Text)
    usuario_id = Column(Uuid, nullable=False)
    terminal_id = Column(Uuid)
    sin_conexion = Column(Boolean, nullable=False, default=False, server_default="false")
    ocurrido_en = Column(DateTime(timezone=True), nullable=False)
