"""
Créditos a clientes y saldo a favor (11-02, F3-01 bloque 3).

- El crédito nace de la venta (RN-CRE-01) y no se edita: el saldo siempre es total − abonos válidos (los no anulados).
- Plan en cuotas (número y periodicidad) o abonos libres con fecha límite (RN-CRE-02). Las cuotas se cubren en orden con lo
  abonado; el estado (al día, vence esta semana, en mora, pagado) se calcula, no se guarda.
- Cupo por cliente (RN-CRE-04): lo usado es la suma de los saldos de sus créditos; pasarse pide supervisor.
- El saldo a favor es la suma de sus movimientos; nunca queda negativo.
"""
import calendar
import secrets
from datetime import date, timedelta
from sqlalchemy import func
from Utils.tools import CustomException, clean_text, como_uuid, nuevo_id, fecha_local
from Utils.parametros import parametro
from Models.credito_model import CreditoModel, CuotaModel, AbonoModel, AbonoAnulacionModel, SaldoFavorModel, PERIODICIDADES
from Models.cliente_model import ClienteModel
from Models.metodo_pago_model import MetodoPagoModel
from Models.movimiento_caja_model import MovimientoCajaModel

NOMBRES_ESTADO = {"al_dia": "Al día", "vence_hoy": "Vence hoy", "vence_semana": "Vence esta semana", "en_mora": "En mora", "pagado": "Pagado"}
NOMBRES_PERIODICIDAD = {"semanal": "semanal", "quincenal": "quincenal", "mensual": "mensual"}


def sumar_meses(fecha: date, meses: int) -> date:
    mes = fecha.month - 1 + meses
    anio, mes = fecha.year + mes // 12, mes % 12 + 1
    return date(anio, mes, min(fecha.day, calendar.monthrange(anio, mes)[1]))


def fecha_cuota(primera: date, numero: int, periodicidad: str) -> date:
    if periodicidad == "mensual":
        return sumar_meses(primera, numero - 1)
    return primera + timedelta(days=PERIODICIDADES[periodicidad] * (numero - 1))


def texto_plan(c) -> str:
    if c.plan == "libre":
        return "Abonos libres"
    return f"{c.cuotas} cuota{'s' if c.cuotas != 1 else ''} {NOMBRES_PERIODICIDAD.get(c.periodicidad, '')}".strip()


def estado(credito, cuotas: list, pagado: int, hoy: date = None) -> dict:
    """ Estado calculado: cuotas cubiertas en orden con lo abonado, próxima cuota y mora """
    hoy = hoy or fecha_local()
    saldo = credito.total - pagado
    acumulado, proxima, filas = 0, None, []
    for q in sorted(cuotas, key=lambda x: x.numero):
        antes = acumulado
        acumulado += q.valor
        cubierto = max(0, min(q.valor, pagado - antes))
        pendiente = q.valor - cubierto
        if pendiente <= 0:
            fila_estado = "pagada"
        elif q.vence_en < hoy:
            fila_estado = "vencida"
        elif cubierto:
            fila_estado = "parcial"
        else:
            fila_estado = "pendiente"
        fila = {"numero": q.numero, "vence_en": q.vence_en, "valor": q.valor, "pagado": cubierto, "pendiente": pendiente, "estado": fila_estado}
        filas.append(fila)
        if pendiente > 0 and proxima is None:
            proxima = fila
    if saldo <= 0:
        codigo = "pagado"
    elif proxima and proxima["vence_en"] < hoy:
        codigo = "en_mora"
    elif proxima and proxima["vence_en"] == hoy:
        codigo = "vence_hoy"
    elif proxima and proxima["vence_en"] <= hoy + timedelta(days=7):
        codigo = "vence_semana"
    else:
        codigo = "al_dia"
    return {"estado": codigo, "estado_nombre": NOMBRES_ESTADO[codigo], "saldo": max(saldo, 0), "pagado": pagado, "cuotas": filas,
            "proxima": proxima if saldo > 0 else None,
            "dias_mora": (hoy - proxima["vence_en"]).days if codigo == "en_mora" else 0}


class ServicioCreditos:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]

    def scoped(self, model):
        return self.db.query(model).filter(model.empresa_id == self.empresa_id)

    # ---------- Consultas ----------

    def metodo(self, tipo: str, obligatorio=True):
        metodo = self.scoped(MetodoPagoModel).filter(MetodoPagoModel.tipo == tipo, MetodoPagoModel.activo.is_(True)).order_by(
            MetodoPagoModel.orden).first()
        if not metodo and obligatorio:
            nombre = "Crédito a cliente" if tipo == "credito" else "Saldo a favor"
            raise CustomException(f"Activa el método de pago «{nombre}» en Configuración → Métodos de pago.", 409)
        return metodo

    def pagado(self, credito_ids) -> dict:
        """ {credito_id: suma de abonos no anulados} """
        if not credito_ids:
            return {}
        anulados = self.scoped(AbonoAnulacionModel).with_entities(AbonoAnulacionModel.abono_id)
        return {k: int(v) for k, v in self.scoped(AbonoModel).with_entities(AbonoModel.credito_id, func.sum(AbonoModel.valor)).filter(
            AbonoModel.credito_id.in_(list(credito_ids)), AbonoModel.id.notin_(anulados)).group_by(AbonoModel.credito_id).all()}

    def cuotas(self, credito_ids) -> dict:
        resultado = {}
        if credito_ids:
            for q in self.scoped(CuotaModel).filter(CuotaModel.credito_id.in_(list(credito_ids))).all():
                resultado.setdefault(q.credito_id, []).append(q)
        return resultado

    def creditos_de(self, cliente_id, solo_con_saldo=False) -> list:
        """ [(credito, estado)] del cliente, del más antiguo al más nuevo """
        creditos = self.scoped(CreditoModel).filter(CreditoModel.cliente_id == cliente_id).order_by(CreditoModel.creado_en).all()
        ids = [c.id for c in creditos]
        pagado, cuotas = self.pagado(ids), self.cuotas(ids)
        filas = [(c, estado(c, cuotas.get(c.id, []), pagado.get(c.id, 0))) for c in creditos]
        return [f for f in filas if f[1]["saldo"] > 0] if solo_con_saldo else filas

    def resumen_clientes(self, cliente_ids) -> dict:
        """ {cliente_id: {usado, en_mora, vence_hoy}} para listas """
        resultado = {}
        if not cliente_ids:
            return resultado
        creditos = self.scoped(CreditoModel).filter(CreditoModel.cliente_id.in_(list(cliente_ids))).all()
        ids = [c.id for c in creditos]
        pagado, cuotas = self.pagado(ids), self.cuotas(ids)
        for c in creditos:
            e = estado(c, cuotas.get(c.id, []), pagado.get(c.id, 0))
            r = resultado.setdefault(c.cliente_id, {"usado": 0, "estado": None})
            r["usado"] += e["saldo"]
            orden = ["en_mora", "vence_hoy", "vence_semana", "al_dia"]
            if e["estado"] in orden and (r["estado"] is None or orden.index(e["estado"]) < orden.index(r["estado"])):
                r["estado"] = e["estado"]
        return resultado

    def usado(self, cliente_id) -> int:
        return sum(e["saldo"] for _, e in self.creditos_de(cliente_id, solo_con_saldo=True))

    def saldo_favor(self, cliente_id) -> int:
        return int(self.scoped(SaldoFavorModel).with_entities(func.coalesce(func.sum(SaldoFavorModel.valor), 0)).filter(
            SaldoFavorModel.cliente_id == cliente_id).scalar())

    def saldos_favor(self, cliente_ids) -> dict:
        if not cliente_ids:
            return {}
        return {k: int(v) for k, v in self.scoped(SaldoFavorModel).with_entities(SaldoFavorModel.cliente_id, func.sum(SaldoFavorModel.valor)).filter(
            SaldoFavorModel.cliente_id.in_(list(cliente_ids))).group_by(SaldoFavorModel.cliente_id).all()}

    def bloquear_cliente(self, cliente_id) -> ClienteModel:
        """ Cupo y saldo a favor se revisan con el cliente bloqueado: dos cajas no lo usan dos veces """
        cliente = self.scoped(ClienteModel).filter(ClienteModel.id == como_uuid(cliente_id)).with_for_update().first()
        if not cliente:
            raise CustomException("El cliente no existe.", 404)
        return cliente

    # ---------- Crear desde la venta ----------

    def plan(self, datos: dict, valor: int, hoy: date) -> dict:
        """ Valida el plan pedido en el cobro y devuelve {plan, cuotas, periodicidad, interes_bp, interes_valor, total, fechas, valores} """
        datos = datos or {}
        plan = datos.get("plan") or "libre"
        if plan not in ("cuotas", "libre"):
            raise CustomException("El plan del crédito no es válido.")
        interes_bp = round(float(str(datos.get("interes_pct") or 0).replace(",", ".")) * 100)
        if interes_bp:
            if not (parametro(self.db, self.empresa_id, "credito_interes") or {}).get("activo"):
                raise CustomException("El interés de los créditos está apagado en Configuración → Empresa.")
            if not 0 < interes_bp <= 1000:
                raise CustomException("El interés debe estar entre 0 y 10 %.")
        interes_valor = round(valor * interes_bp / 10000)
        total = valor + interes_valor
        if plan == "libre":
            vence = date.fromisoformat(str(datos["vence_en"])) if datos.get("vence_en") else hoy + timedelta(days=30)
            if vence <= hoy or vence > hoy + timedelta(days=366):
                raise CustomException("La fecha límite del crédito debe estar entre mañana y un año.")
            return {"plan": "libre", "cuotas": 1, "periodicidad": None, "interes_bp": interes_bp, "interes_valor": interes_valor,
                    "total": total, "fechas": [vence], "valores": [total]}
        try:
            numero = int(datos.get("cuotas") or 0)
        except (TypeError, ValueError):
            numero = 0
        if not 1 <= numero <= 48:
            raise CustomException("El número de cuotas debe estar entre 1 y 48.")
        periodicidad = datos.get("periodicidad") or "mensual"
        if periodicidad not in PERIODICIDADES:
            raise CustomException("La periodicidad de las cuotas no es válida.")
        primera = date.fromisoformat(str(datos["primera_cuota"])) if datos.get("primera_cuota") else (
            sumar_meses(hoy, 1) if periodicidad == "mensual" else hoy + timedelta(days=PERIODICIDADES[periodicidad]))
        if primera <= hoy or primera > hoy + timedelta(days=120):
            raise CustomException("La primera cuota debe vencer entre mañana y cuatro meses.")
        base = total // numero
        valores = [base] * numero
        valores[-1] += total - base * numero
        if base <= 0:
            raise CustomException("Son demasiadas cuotas para ese valor.")
        return {"plan": "cuotas", "cuotas": numero, "periodicidad": periodicidad, "interes_bp": interes_bp, "interes_valor": interes_valor,
                "total": total, "fechas": [fecha_cuota(primera, i, periodicidad) for i in range(1, numero + 1)], "valores": valores}

    def crear(self, venta, cliente, valor: int, plan: dict, autorizacion_id=None) -> CreditoModel:
        credito = CreditoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": venta.sede_id, "cliente_id": cliente.id,
                                "venta_id": venta.id, "usuario_id": self.ctx["usuario_id"], "valor": valor, "interes_bp": plan["interes_bp"],
                                "interes_valor": plan["interes_valor"], "total": plan["total"], "plan": plan["plan"], "cuotas": plan["cuotas"],
                                "periodicidad": plan["periodicidad"], "vence_en": plan["fechas"][-1], "autorizacion_id": autorizacion_id})
        self.db.add(credito)
        self.db.flush()
        for numero, (vence, valor_cuota) in enumerate(zip(plan["fechas"], plan["valores"]), start=1):
            self.db.add(CuotaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "credito_id": credito.id, "numero": numero,
                                    "vence_en": vence, "valor": valor_cuota}))
        self.db.flush()
        return credito

    def crear_inicial(self, cliente_id, sede_id, documento: str, valor: int, vence: date, fecha: date = None) -> CreditoModel:
        """ Lo que el cliente ya debía en el sistema anterior (F4-01 tarea 8.1): una sola cuota, que puede estar vencida """
        credito = CreditoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede_id, "cliente_id": cliente_id,
                                "usuario_id": self.ctx["usuario_id"], "documento_anterior": documento, "fecha_anterior": fecha, "valor": valor,
                                "interes_bp": 0, "interes_valor": 0, "total": valor, "plan": "libre", "cuotas": 1, "vence_en": vence})
        self.db.add(credito)
        self.db.flush()
        self.db.add(CuotaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "credito_id": credito.id, "numero": 1, "vence_en": vence,
                                "valor": valor}))
        self.db.flush()
        return credito

    # ---------- Abonos y saldo a favor ----------

    def abonar(self, credito, valor: int, origen: str, metodo=None, referencia=None, turno=None, devolucion_id=None) -> AbonoModel:
        abono = AbonoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "credito_id": credito.id, "cliente_id": credito.cliente_id,
                            "sede_id": turno.sede_id if turno else credito.sede_id, "valor": valor, "metodo_pago_id": metodo.id if metodo else None,
                            "referencia": clean_text(referencia), "origen": origen, "turno_id": turno.id if turno else None,
                            "devolucion_id": devolucion_id, "usuario_id": self.ctx["usuario_id"], "token_publico": secrets.token_urlsafe(18)})
        self.db.add(abono)
        if turno and metodo:
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "turno_id": turno.id, "metodo_pago_id": metodo.id,
                                             "tipo": "abono", "valor": valor, "venta_id": credito.venta_id,
                                             "motivo": "Abono al crédito de la venta" if credito.venta_id else "Abono a un saldo inicial", "usuario_id": self.ctx["usuario_id"]}))
        self.db.flush()
        return abono

    def mover_saldo(self, cliente_id, valor: int, origen: str, venta_id=None, devolucion_id=None):
        if valor == 0:
            return None
        if valor < 0 and self.saldo_favor(cliente_id) + valor < 0:
            raise CustomException("El cliente no tiene saldo a favor suficiente.", 409)
        fila = SaldoFavorModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "cliente_id": cliente_id, "valor": valor, "origen": origen,
                                "venta_id": venta_id, "devolucion_id": devolucion_id, "usuario_id": self.ctx["usuario_id"]})
        self.db.add(fila)
        self.db.flush()
        return fila

    def devolver_a_credito(self, credito, valor: int, devolucion_id) -> int:
        """ Lo devuelto de una venta a crédito baja su saldo; lo que sobre (si ya estaba pagado) queda a favor del cliente.
            Devuelve lo que se aplicó al crédito """
        saldo = estado(credito, self.cuotas([credito.id]).get(credito.id, []), self.pagado([credito.id]).get(credito.id, 0))["saldo"]
        aplicado = min(valor, saldo)
        if aplicado > 0:
            self.abonar(credito, aplicado, "devolucion", devolucion_id=devolucion_id)
        if valor - aplicado > 0:
            self.mover_saldo(credito.cliente_id, valor - aplicado, "sobrante_credito", venta_id=credito.venta_id, devolucion_id=devolucion_id)
        return aplicado
