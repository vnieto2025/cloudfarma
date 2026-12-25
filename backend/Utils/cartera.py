"""
Cartera por pagar y bancos (11-09, fase 3 bloque 4).
- La cuenta por pagar nace al confirmar una compra a crédito (RN-CAR-01). Su saldo no se guarda: valor − devoluciones al
  proveedor − pagos válidos (valor + descuento por pronto pago). El estado (en mora, vence en X días, abono parcial,
  pendiente, pagada) se calcula.
- El saldo de una cuenta bancaria es la suma de sus movimientos.
- El soporte del pago (foto o PDF) se guarda cifrado en PRIVADO_DIR, como la foto de la fórmula: nunca bajo /media.
"""
import io
import secrets
from datetime import date, timedelta
from sqlalchemy import func
from Utils.tools import CustomException, fecha_local, nuevo_id
from Utils.cifrado import _fernet
from Utils.imagenes import abrir_imagen
from Utils.formulas import PRIVADO_DIR
from Models.cartera_model import (CuentaBancariaModel, MovimientoBancarioModel, CuentaPorPagarModel, PagoProveedorModel,
                                  PagoProveedorAnulacionModel)
from Models.devolucion_proveedor_model import DevolucionProveedorModel

DIAS_PROXIMOS = 7
LADO_MAXIMO = 2000


def estado_cuenta(cuenta: CuentaPorPagarModel, pagado: int, devuelto: int, hoy: date = None) -> dict:
    hoy = hoy or fecha_local()
    saldo = max(cuenta.valor - devuelto - pagado, 0)
    dias = (cuenta.vence_en - hoy).days
    if saldo <= 0:
        codigo, nombre = "pagada", "Pagada"
    elif dias < 0:
        codigo, nombre = "en_mora", f"En mora {-dias} {'día' if dias == -1 else 'días'}"
    elif dias == 0:
        codigo, nombre = "vence_hoy", "Vence hoy"
    elif dias <= DIAS_PROXIMOS:
        codigo, nombre = "vence_pronto", f"Vence en {dias} {'día' if dias == 1 else 'días'}"
    elif pagado > 0:
        codigo, nombre = "abono_parcial", "Abono parcial"
    else:
        codigo, nombre = "pendiente", "Pendiente"
    pronto = bool(saldo > 0 and cuenta.pronto_pago_bp and cuenta.pronto_pago_hasta and hoy <= cuenta.pronto_pago_hasta)
    return {"estado": codigo, "estado_nombre": nombre, "saldo": saldo, "pagado": pagado, "devuelto": devuelto,
            "dias_mora": -dias if codigo == "en_mora" else 0, "dias_para_vencer": dias if saldo > 0 and dias >= 0 else None,
            "pronto_pago": {"pct": cuenta.pronto_pago_bp / 100, "hasta": cuenta.pronto_pago_hasta,
                            "descuento": round(saldo * cuenta.pronto_pago_bp / 10000)} if pronto else None}


class ServicioCartera:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]

    def scoped(self, modelo):
        return self.db.query(modelo).filter(modelo.empresa_id == self.empresa_id)

    # ---------- Cuentas por pagar ----------

    def crear_cuenta(self, compra, proveedor):
        """ RN-CAR-01: la compra a crédito deja su cuenta por pagar, con las condiciones de pronto pago del proveedor de ese día """
        valor = compra.total - (compra.retenciones or 0)
        if compra.forma_pago != "credito" or valor <= 0:
            return None
        hasta = (compra.fecha_factura + timedelta(days=proveedor.pronto_pago_dias)
                 if proveedor.pronto_pago_bp and proveedor.pronto_pago_dias else None)
        cuenta = CuentaPorPagarModel({
            "id": nuevo_id(), "empresa_id": self.empresa_id, "compra_id": compra.id, "proveedor_id": compra.proveedor_id, "sede_id": compra.sede_id,
            "valor": valor, "fecha_factura": compra.fecha_factura, "vence_en": compra.vence_en or compra.fecha_factura,
            "pronto_pago_bp": proveedor.pronto_pago_bp if hasta else 0, "pronto_pago_hasta": hasta})
        self.db.add(cuenta)
        return cuenta

    def crear_inicial(self, proveedor_id, sede_id, factura: str, valor: int, fecha: date, vence: date):
        """ Lo que ya se le debía al proveedor en el sistema anterior (F4-01 tarea 8.1) """
        cuenta = CuentaPorPagarModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "factura_anterior": factura, "proveedor_id": proveedor_id,
                                      "sede_id": sede_id, "valor": valor, "fecha_factura": fecha, "vence_en": vence})
        self.db.add(cuenta)
        self.db.flush()
        return cuenta

    def anulados(self):
        return self.scoped(PagoProveedorAnulacionModel).with_entities(PagoProveedorAnulacionModel.pago_id)

    def pagado(self, cuenta_ids) -> dict:
        """ Lo que bajó la deuda por cuenta: valor + descuento de los pagos no anulados """
        if not cuenta_ids:
            return {}
        return dict(self.scoped(PagoProveedorModel).with_entities(
            PagoProveedorModel.cuenta_por_pagar_id, func.sum(PagoProveedorModel.valor + PagoProveedorModel.descuento)).filter(
            PagoProveedorModel.cuenta_por_pagar_id.in_(list(cuenta_ids)), PagoProveedorModel.id.notin_(self.anulados())).group_by(
            PagoProveedorModel.cuenta_por_pagar_id).all())

    def devuelto(self, compra_ids) -> dict:
        if not compra_ids:
            return {}
        return dict(self.scoped(DevolucionProveedorModel).with_entities(DevolucionProveedorModel.compra_id, func.sum(DevolucionProveedorModel.total)).filter(
            DevolucionProveedorModel.compra_id.in_(list(compra_ids))).group_by(DevolucionProveedorModel.compra_id).all())

    def estados(self, cuentas: list, hoy: date = None) -> dict:
        pagado = self.pagado([c.id for c in cuentas])
        devuelto = self.devuelto([c.compra_id for c in cuentas if c.compra_id])
        return {c.id: estado_cuenta(c, int(pagado.get(c.id, 0)), int(devuelto.get(c.compra_id, 0)), hoy) for c in cuentas}

    # ---------- Bancos ----------

    def saldos(self, cuenta_ids=None) -> dict:
        query = self.scoped(MovimientoBancarioModel).with_entities(MovimientoBancarioModel.cuenta_bancaria_id, func.sum(MovimientoBancarioModel.valor))
        if cuenta_ids is not None:
            query = query.filter(MovimientoBancarioModel.cuenta_bancaria_id.in_(list(cuenta_ids) or [None]))
        return {k: int(v) for k, v in query.group_by(MovimientoBancarioModel.cuenta_bancaria_id).all()}

    def cuenta_bancaria(self, cuenta_id, lock=False) -> CuentaBancariaModel:
        query = self.scoped(CuentaBancariaModel).filter(CuentaBancariaModel.id == cuenta_id)
        cuenta = (query.with_for_update() if lock else query).first()
        if not cuenta:
            raise CustomException("La cuenta bancaria no existe.", 404)
        return cuenta

    def mover(self, cuenta: CuentaBancariaModel, tipo: str, valor: int, motivo: str, fecha: date = None, pago_id=None, gasto_id=None):
        movimiento = MovimientoBancarioModel({
            "id": nuevo_id(), "empresa_id": self.empresa_id, "cuenta_bancaria_id": cuenta.id, "tipo": tipo, "valor": valor,
            "fecha": fecha or fecha_local(), "motivo": motivo, "pago_proveedor_id": pago_id, "gasto_id": gasto_id,
            "usuario_id": self.ctx["usuario_id"]})
        self.db.add(movimiento)
        return movimiento


# ---------- Soporte del pago ----------

def guardar_soporte(contenido: bytes, empresa_id) -> tuple:
    """ PDF tal cual (solo si de verdad es PDF) o imagen normalizada a JPEG sin metadatos; cifrado en disco """
    if contenido[:5] == b"%PDF-":
        datos, tipo = contenido, "pdf"
    else:
        try:
            imagen = abrir_imagen(contenido).convert("RGB")
        except CustomException:
            raise CustomException("El soporte debe ser una foto (JPG o PNG) o un PDF.")
        imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
        salida = io.BytesIO()
        imagen.save(salida, "JPEG", quality=82)
        datos, tipo = salida.getvalue(), "jpg"
    relativa = f"soportes/{empresa_id}/{secrets.token_urlsafe(18)}.bin"
    destino = PRIVADO_DIR / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(_fernet().encrypt(datos))
    return relativa, tipo


def leer_soporte(relativa: str) -> bytes:
    archivo = (PRIVADO_DIR / (relativa or "")).resolve()
    if not relativa or not archivo.is_relative_to(PRIVADO_DIR.resolve()) or not archivo.exists():
        raise CustomException("El soporte no está disponible.", 404)
    return _fernet().decrypt(archivo.read_bytes())
