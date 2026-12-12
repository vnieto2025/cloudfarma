from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, BigInteger, Boolean, DateTime, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB

# Categorías con que nace cada empresa (F3-01 tarea 5.1). Se pueden inactivar y agregar otras
CATEGORIAS_INICIALES = ["Arriendo", "Servicios públicos", "Nómina", "Transporte", "Aseo y cafetería", "Otros"]
ORIGENES_GASTO = {"caja": "Caja", "caja_menor": "Caja menor", "banco": "Banco"}
TIPOS_MOVIMIENTO_CAJA_MENOR = {"fondo": "Fondo", "gasto": "Gasto", "anulacion_gasto": "Anulación de gasto", "reembolso": "Reembolso"}


# Categoría de gasto (11-08): maestra, por empresa; se inactiva, no se borra
class CategoriaGastoModel(DeEmpresa, BASE):

    __tablename__ = "categoria_gasto"
    __table_args__ = (UniqueConstraint("empresa_id", "nombre", name="uq_categoria_gasto_nombre"),)

    nombre = Column(Text, nullable=False)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


# Caja menor de una sede (tarea 5.3): maestra. El fondo es lo asignado; el saldo es la suma de sus movimientos
class CajaMenorModel(DeEmpresa, BASE):

    __tablename__ = "caja_menor"
    __table_args__ = (
        UniqueConstraint("empresa_id", "sede_id", name="uq_caja_menor_sede"),
        CheckConstraint("fondo >= 0", name="ck_caja_menor_fondo"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    fondo = Column(BigInteger, nullable=False, default=0, server_default="0")
    responsable_id = Column(Uuid, ForeignKey("usuario.id"))
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


# Gasto (RN-GAS-01/02): solo inserción; se anula con un registro aparte. Sale de la caja (turno abierto), de la caja menor
# de la sede o de una cuenta bancaria; el movimiento de dinero queda en la tabla de cada origen
class GastoModel(DeEmpresa, BASE):

    __tablename__ = "gasto"
    __table_args__ = (
        CheckConstraint("valor > 0", name="ck_gasto_valor"),
        CheckConstraint("origen IN ('caja','caja_menor','banco')", name="ck_gasto_origen"),
        CheckConstraint("(origen = 'caja' AND turno_id IS NOT NULL) OR (origen = 'caja_menor' AND caja_menor_id IS NOT NULL) "
                        "OR (origen = 'banco' AND cuenta_bancaria_id IS NOT NULL)", name="ck_gasto_origen_datos"),
        CheckConstraint("soporte_tipo IS NULL OR soporte_tipo IN ('pdf','jpg')", name="ck_gasto_soporte"),
        Index("gasto_fecha", "empresa_id", "sede_id", "fecha"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    categoria_id = Column(Uuid, ForeignKey("categoria_gasto.id"), nullable=False)
    concepto = Column(Text, nullable=False)
    beneficiario = Column(Text)
    valor = Column(BigInteger, nullable=False)
    fecha = Column(Date, nullable=False)
    origen = Column(Text, nullable=False)
    turno_id = Column(Uuid, ForeignKey("turno.id"))
    caja_menor_id = Column(Uuid, ForeignKey("caja_menor.id"))
    cuenta_bancaria_id = Column(Uuid, ForeignKey("cuenta_bancaria.id"))
    metodo = Column(Text, nullable=False)  # efectivo, transferencia, tarjeta…: texto para el reporte
    referencia = Column(Text)
    soporte = Column(Text)  # ruta relativa en PRIVADO_DIR, cifrado
    soporte_tipo = Column(Text)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


class GastoAnulacionModel(DeEmpresa, BASE):

    __tablename__ = "gasto_anulacion"
    __table_args__ = (UniqueConstraint("gasto_id", name="uq_gasto_anulacion"),)

    gasto_id = Column(Uuid, ForeignKey("gasto.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    autorizacion_id = Column(Uuid)


# Movimiento de la caja menor: solo inserción. + entra (fondo, reembolso, anulación), − sale (gasto)
class MovimientoCajaMenorModel(DeEmpresa, BASE):

    __tablename__ = "movimiento_caja_menor"
    __table_args__ = (
        CheckConstraint("tipo IN ('fondo','gasto','anulacion_gasto','reembolso')", name="ck_movimiento_caja_menor_tipo"),
        CheckConstraint("valor <> 0", name="ck_movimiento_caja_menor_valor"),
        CheckConstraint("(tipo = 'gasto' AND valor < 0) OR (tipo IN ('anulacion_gasto','reembolso') AND valor > 0) OR tipo = 'fondo'",
                        name="ck_movimiento_caja_menor_signo"),
        Index("movimiento_caja_menor_caja", "empresa_id", "caja_menor_id"),
    )

    caja_menor_id = Column(Uuid, ForeignKey("caja_menor.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    valor = Column(BigInteger, nullable=False)
    motivo = Column(Text, nullable=False)
    gasto_id = Column(Uuid, ForeignKey("gasto.id"))
    # Reembolso: de dónde salió el dinero (turno de caja o cuenta bancaria)
    turno_id = Column(Uuid, ForeignKey("turno.id"))
    cuenta_bancaria_id = Column(Uuid, ForeignKey("cuenta_bancaria.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


# Cierre de turno anulado (RN-TUR-06): solo el administrador, con motivo y doble factor. El turno vuelve a "por cerrar";
# los arqueos anteriores a la anulación siguen en el historial pero ya no son el cierre vigente
class CierreAnulacionModel(DeEmpresa, BASE):

    __tablename__ = "cierre_anulacion"
    __table_args__ = (Index("cierre_anulacion_turno", "empresa_id", "turno_id"),)

    turno_id = Column(Uuid, ForeignKey("turno.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    cerrado_en = Column(DateTime(timezone=True), nullable=False)  # el cierre que se anula
    cerrado_por = Column(Uuid)
    arqueo = Column(JSONB, nullable=False)  # copia del cierre anulado para leerlo sin reconstruirlo
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
