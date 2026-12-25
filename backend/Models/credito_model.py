from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, SmallInteger, BigInteger, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index

PERIODICIDADES = {"semanal": 7, "quincenal": 15, "mensual": 30}
ORIGENES_ABONO = {"caja": "En caja", "modulo": "Desde Créditos", "devolucion": "Devolución de la venta"}
ORIGENES_SALDO = {"devolucion": "Devolución", "venta": "Usado en una venta", "devolucion_venta": "Devolución de lo pagado con saldo",
                  "sobrante_credito": "Sobrante de un crédito ya pagado"}


# Crédito a un cliente (11-02): nace de una venta (RN-CRE-01), o de la migración con lo que ya debía (documento_anterior), y no se edita. Su saldo es total − abonos válidos.
# Plan en cuotas (número y periodicidad) o abonos libres con fecha límite (RN-CRE-02); interés opcional (apagado por defecto)
class CreditoModel(DeEmpresa, BASE):

    __tablename__ = "credito"
    __table_args__ = (
        UniqueConstraint("empresa_id", "venta_id", name="uq_credito_venta"),
        UniqueConstraint("empresa_id", "cliente_id", "documento_anterior", name="uq_credito_documento_anterior"),
        CheckConstraint("(venta_id IS NULL) = (documento_anterior IS NOT NULL)", name="ck_credito_origen"),
        CheckConstraint("valor > 0 AND interes_valor >= 0 AND total = valor + interes_valor", name="ck_credito_valores"),
        CheckConstraint("plan IN ('cuotas','libre')", name="ck_credito_plan"),
        CheckConstraint("periodicidad IS NULL OR periodicidad IN ('semanal','quincenal','mensual')", name="ck_credito_periodicidad"),
        CheckConstraint("cuotas BETWEEN 1 AND 48", name="ck_credito_cuotas"),
        Index("credito_cliente", "empresa_id", "cliente_id"),
    )

    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    cliente_id = Column(Uuid, ForeignKey("cliente.id"), nullable=False)
    venta_id = Column(Uuid, ForeignKey("venta.id"))
    documento_anterior = Column(Text)  # saldo inicial: número del documento en el sistema anterior
    fecha_anterior = Column(Date)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)
    interes_bp = Column(SmallInteger, nullable=False, default=0, server_default="0")
    interes_valor = Column(BigInteger, nullable=False, default=0, server_default="0")
    total = Column(BigInteger, nullable=False)
    plan = Column(Text, nullable=False)
    cuotas = Column(SmallInteger, nullable=False, default=1, server_default="1")
    periodicidad = Column(Text)
    vence_en = Column(Date, nullable=False)  # fecha límite: la última cuota o la de los abonos libres
    autorizacion_id = Column(Uuid)  # supervisor cuando se pasó del cupo (RN-CRE-04)


class CuotaModel(DeEmpresa, BASE):

    __tablename__ = "cuota"
    __table_args__ = (
        UniqueConstraint("credito_id", "numero", name="uq_cuota_numero"),
        CheckConstraint("valor > 0", name="ck_cuota_valor"),
    )

    credito_id = Column(Uuid, ForeignKey("credito.id"), nullable=False)
    numero = Column(SmallInteger, nullable=False)
    vence_en = Column(Date, nullable=False)
    valor = Column(BigInteger, nullable=False)


# Abono a un crédito: solo inserción. Nunca se borra; se anula con un registro aparte y motivo (RN-CRE-03)
class AbonoModel(DeEmpresa, BASE):

    __tablename__ = "abono"
    __table_args__ = (
        CheckConstraint("valor > 0", name="ck_abono_valor"),
        CheckConstraint("origen IN ('caja','modulo','devolucion')", name="ck_abono_origen"),
        Index("abono_credito", "credito_id"),
        Index("abono_token", "token_publico", unique=True),
    )

    credito_id = Column(Uuid, ForeignKey("credito.id"), nullable=False)
    cliente_id = Column(Uuid, ForeignKey("cliente.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)
    metodo_pago_id = Column(Uuid, ForeignKey("metodo_pago.id"))
    referencia = Column(Text)
    origen = Column(Text, nullable=False)
    turno_id = Column(Uuid, ForeignKey("turno.id"))
    devolucion_id = Column(Uuid, ForeignKey("devolucion.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    token_publico = Column(Text, nullable=False)


class AbonoAnulacionModel(DeEmpresa, BASE):

    __tablename__ = "abono_anulacion"
    __table_args__ = (UniqueConstraint("abono_id", name="uq_abono_anulacion"),)

    abono_id = Column(Uuid, ForeignKey("abono.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    turno_id = Column(Uuid, ForeignKey("turno.id"))  # si el dinero salió de un turno abierto
    autorizacion_id = Column(Uuid)


# Saldo a favor del cliente (11-02, F3-01 3.6): cada entrada y salida es una fila; el saldo es la suma. Solo inserción
class SaldoFavorModel(DeEmpresa, BASE):

    __tablename__ = "saldo_favor"
    __table_args__ = (
        CheckConstraint("valor <> 0", name="ck_saldo_favor_valor"),
        CheckConstraint("origen IN ('devolucion','venta','devolucion_venta','sobrante_credito')", name="ck_saldo_favor_origen"),
        Index("saldo_favor_cliente", "empresa_id", "cliente_id"),
    )

    cliente_id = Column(Uuid, ForeignKey("cliente.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)  # + a favor del cliente, − usado
    origen = Column(Text, nullable=False)
    venta_id = Column(Uuid, ForeignKey("venta.id"))
    devolucion_id = Column(Uuid, ForeignKey("devolucion.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
