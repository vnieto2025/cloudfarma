"""
Datos de caja y facturación que nacen con cada empresa y cada sede (F2-00 §2 y §8, modulos/11-14).

- Toda empresa arranca en modo **Básico** (ADR-012): funciona sin proveedor ni DIAN.
- Métodos de pago iniciales; la droguería los edita en Configuración → Métodos de pago.
- Cada sede tiene su consecutivo interno de comprobantes de venta y de devolución (`CV-<prefijo>-<número>`, `DV-…`).
"""
from Models.config_facturacion_model import ConfigFacturacionModel
from Models.metodo_pago_model import MetodoPagoModel
from Models.numeracion_model import NumeracionModel
from Utils.tools import nuevo_id

# (nombre, tipo, requiere_referencia, conteo_manual)
METODOS_INICIALES = [
    ("Efectivo", "efectivo", False, False),
    ("Nequi", "transferencia", False, False),
    ("Daviplata", "transferencia", False, False),
    ("Transferencia Bancolombia", "transferencia", False, False),
    ("Tarjeta débito o crédito", "tarjeta", False, False),
    # No son dinero de la caja: el crédito al cliente (11-02) y su saldo a favor. No entran al arqueo
    ("Crédito a cliente", "credito", False, False),
    ("Saldo a favor", "saldo_favor", False, False),
]


def prefijo_sede(db, empresa_id) -> str:
    """ Prefijo corto y estable por sede: 01, 02… en el orden en que se crean """
    usadas = db.query(NumeracionModel).filter(NumeracionModel.empresa_id == empresa_id,
                                              NumeracionModel.tipo == "comprobante_interno").count()
    return f"{usadas + 1:02d}"


def crear_numeracion_interna(db, empresa_id, sede_id):
    prefijo = prefijo_sede(db, empresa_id)
    for tipo, letras in (("comprobante_interno", "CV"), ("devolucion_interna", "DV")):
        db.add(NumeracionModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "tipo": tipo,
                                "prefijo": f"{letras}-{prefijo}", "desde": 1, "siguiente": 1}))
    db.flush()


def crear_caja_inicial(db, empresa_id, sede_id):
    """ Configuración de facturación, métodos de pago y numeración de la primera sede """
    db.add(ConfigFacturacionModel({"empresa_id": empresa_id, "modo": "basico"}))
    for orden, (nombre, tipo, referencia, manual) in enumerate(METODOS_INICIALES, start=1):
        db.add(MetodoPagoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "tipo": tipo,
                                "requiere_referencia": referencia, "conteo_manual": manual, "orden": orden * 10}))
    db.flush()
    crear_numeracion_interna(db, empresa_id, sede_id)
