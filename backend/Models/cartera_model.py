from Config.db import BASE
from Models.base import DeEmpresa
from sqlalchemy import Column, Text, Date, Integer, BigInteger, Boolean, DateTime, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, Index, text

TIPOS_CUENTA = {"ahorros": "Ahorros", "corriente": "Corriente", "billetera": "Billetera digital", "otra": "Otra"}
TIPOS_MOVIMIENTO_BANCO = {"saldo_inicial": "Saldo inicial", "ingreso": "Ingreso", "egreso": "Egreso", "pago_proveedor": "Pago a proveedor",
                          "anulacion_pago": "Anulación de pago", "gasto": "Gasto",
                          "anulacion_gasto": "Anulación de gasto", "reembolso_caja_menor": "Reembolso de caja menor"}


# Cuenta bancaria o billetera (11-09, tarea 4.3). Es maestra (no se borra, se inactiva). Su saldo no es un número editable:
# es la suma de sus movimientos, como la existencia del inventario
class CuentaBancariaModel(DeEmpresa, BASE):

    __tablename__ = "cuenta_bancaria"
    __table_args__ = (
        UniqueConstraint("empresa_id", "nombre", name="uq_cuenta_bancaria_nombre"),
        CheckConstraint("tipo IN ('ahorros','corriente','billetera','otra')", name="ck_cuenta_bancaria_tipo"),
    )

    nombre = Column(Text, nullable=False)
    banco = Column(Text)
    tipo = Column(Text, nullable=False)
    numero_final = Column(Text)  # solo los últimos dígitos: el número completo no hace falta para operar
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    actualizado_en = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


# Movimiento de una cuenta bancaria: solo inserción. El signo dice si entra (+) o sale (−)
class MovimientoBancarioModel(DeEmpresa, BASE):

    __tablename__ = "movimiento_bancario"
    __table_args__ = (
        CheckConstraint("tipo IN ('saldo_inicial','ingreso','egreso','pago_proveedor','anulacion_pago','gasto','anulacion_gasto',"
                        "'reembolso_caja_menor')", name="ck_movimiento_bancario_tipo"),
        CheckConstraint("valor <> 0", name="ck_movimiento_bancario_valor"),
        CheckConstraint("(tipo IN ('egreso','pago_proveedor','gasto','reembolso_caja_menor') AND valor < 0) "
                        "OR (tipo IN ('ingreso','anulacion_pago','anulacion_gasto') AND valor > 0) OR tipo = 'saldo_inicial'",
                        name="ck_movimiento_bancario_signo"),
        Index("movimiento_bancario_cuenta", "empresa_id", "cuenta_bancaria_id", "fecha"),
    )

    cuenta_bancaria_id = Column(Uuid, ForeignKey("cuenta_bancaria.id"), nullable=False)
    tipo = Column(Text, nullable=False)
    valor = Column(BigInteger, nullable=False)
    fecha = Column(Date, nullable=False)
    motivo = Column(Text, nullable=False)
    pago_proveedor_id = Column(Uuid, ForeignKey("pago_proveedor.id"))
    gasto_id = Column(Uuid, ForeignKey("gasto.id"))
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


# Cuenta por pagar (RN-CAR-01): nace al confirmar una compra a crédito y no se edita. Su saldo es el valor a pagar de la
# factura menos lo devuelto al proveedor y menos los pagos válidos (con su descuento por pronto pago)
class CuentaPorPagarModel(DeEmpresa, BASE):

    __tablename__ = "cuenta_por_pagar"
    __table_args__ = (
        UniqueConstraint("empresa_id", "compra_id", name="uq_cuenta_por_pagar_compra"),
        UniqueConstraint("empresa_id", "proveedor_id", "factura_anterior", name="uq_cuenta_por_pagar_anterior"),
        CheckConstraint("(compra_id IS NULL) = (factura_anterior IS NOT NULL)", name="ck_cuenta_por_pagar_origen"),
        CheckConstraint("valor > 0", name="ck_cuenta_por_pagar_valor"),
        CheckConstraint("pronto_pago_bp >= 0", name="ck_cuenta_por_pagar_pronto_pago"),
        Index("cuenta_por_pagar_proveedor", "empresa_id", "proveedor_id"),
    )

    compra_id = Column(Uuid, ForeignKey("compra.id"))
    factura_anterior = Column(Text)  # saldo inicial de la migración: factura registrada en el sistema anterior
    proveedor_id = Column(Uuid, ForeignKey("proveedor.id"), nullable=False)
    sede_id = Column(Uuid, ForeignKey("sede.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)  # total de la factura menos retenciones
    fecha_factura = Column(Date, nullable=False)
    vence_en = Column(Date, nullable=False)
    # Condiciones de pronto pago del proveedor al recibir la factura (si después cambian, esta factura conserva las suyas)
    pronto_pago_bp = Column(Integer, nullable=False, default=0, server_default="0")
    pronto_pago_hasta = Column(Date)


# Pago a un proveedor (RN-CAR-02): solo inserción. Sale de una cuenta bancaria, lleva soporte y se anula con un registro aparte
class PagoProveedorModel(DeEmpresa, BASE):

    __tablename__ = "pago_proveedor"
    __table_args__ = (
        CheckConstraint("valor > 0", name="ck_pago_proveedor_valor"),
        CheckConstraint("descuento >= 0", name="ck_pago_proveedor_descuento"),
        CheckConstraint("soporte_tipo IS NULL OR soporte_tipo IN ('pdf','jpg')", name="ck_pago_proveedor_soporte"),
        Index("pago_proveedor_cuenta", "empresa_id", "cuenta_por_pagar_id"),
    )

    cuenta_por_pagar_id = Column(Uuid, ForeignKey("cuenta_por_pagar.id"), nullable=False)
    proveedor_id = Column(Uuid, ForeignKey("proveedor.id"), nullable=False)
    cuenta_bancaria_id = Column(Uuid, ForeignKey("cuenta_bancaria.id"), nullable=False)
    valor = Column(BigInteger, nullable=False)  # lo que sale del banco
    descuento = Column(BigInteger, nullable=False, default=0, server_default="0")  # pronto pago: baja la deuda sin salir dinero
    fecha = Column(Date, nullable=False)
    referencia = Column(Text)
    soporte = Column(Text)  # ruta relativa en PRIVADO_DIR, cifrado
    soporte_tipo = Column(Text)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)


class PagoProveedorAnulacionModel(DeEmpresa, BASE):

    __tablename__ = "pago_proveedor_anulacion"
    __table_args__ = (UniqueConstraint("pago_id", name="uq_pago_proveedor_anulacion"),)

    pago_id = Column(Uuid, ForeignKey("pago_proveedor.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    usuario_id = Column(Uuid, ForeignKey("usuario.id"), nullable=False)
    autorizacion_id = Column(Uuid)
