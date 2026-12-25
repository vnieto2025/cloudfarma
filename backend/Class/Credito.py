from datetime import timedelta
from sqlalchemy import or_, func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, to_local, DEFAULT_TIMEZONE
from Utils.autorizacion import consumir
from Utils import idempotencia
from Utils.creditos import ServicioCreditos, estado, texto_plan, NOMBRES_ESTADO
from Utils.facturacion import numero_visible
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils.comprobante import enlace_abono
from Querys.caja import CajaQuerys
from Models.credito_model import CreditoModel, AbonoModel, AbonoAnulacionModel, ORIGENES_ABONO
from Models.cliente_model import ClienteModel
from Models.metodo_pago_model import MetodoPagoModel, SIN_DINERO
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.documento_venta_model import DocumentoVentaModel
from Models.venta_model import VentaModel
from Models.usuario_model import UsuarioModel
from Models.turno_model import TurnoModel
from Models.empresa_model import EmpresaModel
from Models.sede_model import SedeModel

FILTROS = ["todos", "al_dia", "vence_semana", "en_mora", "pagados"]


class Credito:
    """ Créditos a clientes (11-02, boceto 12): cartera con su estado calculado, plan de cuotas, abonos (desde la caja entran
        al turno; desde el módulo no) y anulación de abonos con motivo (RN-CRE-03) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)
        self.servicio = ServicioCreditos(db, ctx)

    # ---------- Lista ----------

    def documentos(self, venta_ids) -> dict:
        if not venta_ids:
            return {}
        return {d.venta_id: numero_visible(d) for d in self.querys.scoped(DocumentoVentaModel).filter(
            DocumentoVentaModel.venta_id.in_(list(venta_ids)), DocumentoVentaModel.documento_origen_id.is_(None)).all()}

    @staticmethod
    def numero(credito, documentos: dict):
        """ Documento de la venta, o el del sistema anterior si es un saldo inicial """
        return f"Saldo inicial · {credito.documento_anterior}" if credito.documento_anterior else documentos.get(credito.venta_id)

    @staticmethod
    def fecha(credito):
        """ Un saldo inicial muestra la fecha del documento viejo, no la de la migración """
        return to_local_inicio(credito.fecha_anterior) if credito.fecha_anterior else credito.creado_en

    def filas(self, data: dict) -> tuple:
        query = self.querys.scoped(CreditoModel).join(ClienteModel, ClienteModel.id == CreditoModel.cliente_id)
        texto = clean_text(data.get("q"))
        if texto:
            query = query.filter(or_(ClienteModel.nombre.ilike(f"%{texto}%"), ClienteModel.documento.ilike(f"%{texto}%"),
                                     CreditoModel.documento_anterior.ilike(f"%{texto}%")))
        if data.get("cliente_id"):
            query = query.filter(CreditoModel.cliente_id == como_uuid(data["cliente_id"]))
        creditos = query.with_entities(CreditoModel, ClienteModel).order_by(CreditoModel.creado_en.desc()).limit(2000).all()
        ids = [c.id for c, _ in creditos]
        pagado, cuotas = self.servicio.pagado(ids), self.servicio.cuotas(ids)
        documentos = self.documentos({c.venta_id for c, _ in creditos})
        hoy = fecha_local()
        filas = []
        for c, cliente in creditos:
            e = estado(c, cuotas.get(c.id, []), pagado.get(c.id, 0), hoy)
            filas.append({
                "id": c.id, "cliente_id": cliente.id, "cliente": cliente.nombre, "telefono": cliente.telefono,
                "venta_id": c.venta_id, "venta": self.numero(c, documentos), "fecha": self.fecha(c), "plan": texto_plan(c),
                "total": c.total, "pagado": e["pagado"], "saldo": e["saldo"], "estado": e["estado"], "estado_nombre": e["estado_nombre"],
                "proxima": {"numero": e["proxima"]["numero"], "vence_en": e["proxima"]["vence_en"], "valor": e["proxima"]["pendiente"]}
                if e["proxima"] else None, "vence_en": c.vence_en, "dias_mora": e["dias_mora"],
            })
        return filas, hoy

    def list(self, data: dict):
        filas, hoy = self.filas(data)
        inicio_mes = hoy.replace(day=1)
        anulados = self.querys.scoped(AbonoAnulacionModel).with_entities(AbonoAnulacionModel.abono_id)
        desde = to_local_inicio(inicio_mes)
        recaudado = int(self.querys.scoped(AbonoModel).with_entities(func.coalesce(func.sum(AbonoModel.valor), 0)).filter(
            AbonoModel.creado_en >= desde, AbonoModel.origen != "devolucion", AbonoModel.id.notin_(anulados)).scalar())
        indicadores = {
            "cartera": sum(f["saldo"] for f in filas),
            "en_mora": sum(f["saldo"] for f in filas if f["estado"] == "en_mora"),
            "creditos_en_mora": sum(1 for f in filas if f["estado"] == "en_mora"),
            "vence_semana": sum(f["proxima"]["valor"] for f in filas if f["estado"] in ("vence_hoy", "vence_semana") and f["proxima"]),
            "recaudado_mes": recaudado,
        }
        filtro = data.get("filtro") or "todos"
        if filtro == "pagados":
            filas = [f for f in filas if f["estado"] == "pagado"]
        elif filtro == "vence_semana":
            filas = [f for f in filas if f["estado"] in ("vence_hoy", "vence_semana")]
        elif filtro in ("al_dia", "en_mora"):
            filas = [f for f in filas if f["estado"] == filtro]
        elif not data.get("cliente_id"):
            # "Todos" muestra primero lo que se debe; los pagados quedan al final
            filas.sort(key=lambda f: (f["estado"] == "pagado", ["en_mora", "vence_hoy", "vence_semana", "al_dia", "pagado"].index(f["estado"])))
        return self.tools.output(200, "Créditos.", {"creditos": filas[:500], "total": len(filas), "indicadores": indicadores})

    def exportar(self, data: dict):
        filas, _ = self.filas(data)
        titulos = ["Cliente", "Venta", "Fecha", "Plan", "Total", "Pagado", "Saldo", "Próxima cuota", "Valor próxima", "Estado", "Días de mora"]
        datos = [[f["cliente"], f["venta"], to_local(f["fecha"]).replace(tzinfo=None), f["plan"], f["total"], f["pagado"], f["saldo"],
                  f["proxima"]["vence_en"] if f["proxima"] else None, f["proxima"]["valor"] if f["proxima"] else None, f["estado_nombre"],
                  f["dias_mora"] or None] for f in filas]
        self.querys.audit("creditos.exportar", "credito", None, despues={"filas": len(datos)}, commit=True)
        return respuesta_archivo(f"creditos-{fecha_local().isoformat()}", "xlsx", generar_xlsx("Créditos", titulos, datos))

    # ---------- Detalle ----------

    def get(self, data: dict):
        credito = self.querys.get_own(CreditoModel, data["credito_id"], "crédito")
        return self.tools.output(200, "Crédito.", self.detalle(credito))

    def detalle(self, c) -> dict:
        cliente = self.db.get(ClienteModel, c.cliente_id)
        abonos = self.querys.scoped(AbonoModel).filter(AbonoModel.credito_id == c.id).order_by(AbonoModel.creado_en).all()
        anulaciones = {a.abono_id: a for a in self.querys.scoped(AbonoAnulacionModel).filter(
            AbonoAnulacionModel.abono_id.in_([a.id for a in abonos] or [None])).all()}
        metodos = {m.id: m.nombre for m in self.querys.scoped(MetodoPagoModel).all()}
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(
            UsuarioModel.id.in_({a.usuario_id for a in abonos} | {x.usuario_id for x in anulaciones.values()} | {c.usuario_id})).all()}
        pagado = sum(a.valor for a in abonos if a.id not in anulaciones)
        e = estado(c, self.servicio.cuotas([c.id]).get(c.id, []), pagado)
        venta = self.db.get(VentaModel, c.venta_id) if c.venta_id else None
        return {
            "id": c.id, "cliente": {"id": cliente.id, "nombre": cliente.nombre, "telefono": cliente.telefono, "documento": cliente.documento,
                                    "tipo_documento": cliente.tipo_documento, "cupo_credito": cliente.cupo_credito},
            "venta": {"id": c.venta_id, "numero": self.numero(c, self.documentos([c.venta_id])),
                      "fecha": venta.finalizada_en if venta else self.fecha(c), "total": venta.total if venta else c.total},
            "fecha": self.fecha(c), "registro": usuarios.get(c.usuario_id), "plan": c.plan, "plan_texto": texto_plan(c), "cuotas_numero": c.cuotas,
            "periodicidad": c.periodicidad, "valor": c.valor, "interes_pct": c.interes_bp / 100, "interes_valor": c.interes_valor,
            "total": c.total, "vence_en": c.vence_en, "con_supervisor": bool(c.autorizacion_id), **e,
            "abonos": [{
                "id": a.id, "fecha": a.creado_en, "valor": a.valor, "metodo": metodos.get(a.metodo_pago_id) or ORIGENES_ABONO.get(a.origen),
                "origen": a.origen, "origen_nombre": ORIGENES_ABONO.get(a.origen), "referencia": a.referencia, "usuario": usuarios.get(a.usuario_id),
                "anulado": a.id in anulaciones, "anulacion": {"motivo": anulaciones[a.id].motivo, "fecha": anulaciones[a.id].creado_en,
                                                              "usuario": usuarios.get(anulaciones[a.id].usuario_id)} if a.id in anulaciones else None,
                "enlace": enlace_abono(a.token_publico)} for a in abonos],
        }

    def de_cliente(self, data: dict):
        """ Lo que la caja necesita del cliente: cupo, usado, créditos con saldo y saldo a favor """
        cliente = self.querys.get_own(ClienteModel, data["cliente_id"], "cliente")
        pendientes = self.servicio.creditos_de(cliente.id, solo_con_saldo=True)
        documentos = self.documentos({c.venta_id for c, _ in pendientes})
        usado = sum(e["saldo"] for _, e in pendientes)
        return self.tools.output(200, "Créditos del cliente.", {
            "cliente_id": cliente.id, "nombre": cliente.nombre, "cupo": cliente.cupo_credito, "usado": usado,
            "disponible": max(cliente.cupo_credito - usado, 0), "saldo_favor": self.servicio.saldo_favor(cliente.id),
            "en_mora": any(e["estado"] == "en_mora" for _, e in pendientes),
            "creditos": [{"id": c.id, "venta": self.numero(c, documentos), "fecha": self.fecha(c), "plan": texto_plan(c), "total": c.total,
                          "saldo": e["saldo"], "estado": e["estado"], "estado_nombre": e["estado_nombre"],
                          "proxima": {"vence_en": e["proxima"]["vence_en"], "valor": e["proxima"]["pendiente"]} if e["proxima"] else None}
                         for c, e in pendientes],
        })

    # ---------- Abonos ----------

    def abonar(self, data: dict):
        """ Desde la caja el dinero entra al turno abierto (cuadra en el arqueo); desde el módulo queda solo el registro del abono """
        previa = idempotencia.reservar(self.db, self.ctx, "/credito/abonar", data)
        if previa:
            return previa
        credito = self.querys.scoped(CreditoModel).filter(CreditoModel.id == como_uuid(data["credito_id"])).first()
        if not credito:
            raise CustomException("El crédito no existe.", 404)
        self.servicio.bloquear_cliente(credito.cliente_id)
        e = estado(credito, self.servicio.cuotas([credito.id]).get(credito.id, []), self.servicio.pagado([credito.id]).get(credito.id, 0))
        valor = int(data["valor"])
        if valor <= 0:
            raise CustomException("El abono debe ser mayor que cero.")
        if e["saldo"] <= 0:
            raise CustomException("Ese crédito ya está pagado.", 409)
        if valor > e["saldo"]:
            raise CustomException(f"El abono supera el saldo del crédito (${e['saldo']:,}).".replace(",", "."), 409)
        metodo = self.querys.metodo(data["metodo_pago_id"])
        if metodo.tipo in SIN_DINERO:
            raise CustomException("El abono se paga con dinero: elige efectivo, transferencia o tarjeta.")
        referencia = clean_text(data.get("referencia"))
        if metodo.requiere_referencia and not referencia:
            raise CustomException(f"Escribe la referencia del pago con {metodo.nombre}.")
        turno = None
        if data.get("desde_caja"):
            caja = self.querys.caja_de_terminal()
            turno = self.querys.turno_para_vender(caja)
        abono = self.servicio.abonar(credito, valor, "caja" if turno else "modulo", metodo=metodo, referencia=referencia, turno=turno)
        cliente = self.db.get(ClienteModel, credito.cliente_id)
        self.querys.audit("creditos.abono.registrar", "credito", credito.id, despues={
            "cliente": cliente.nombre, "valor": valor, "metodo": metodo.nombre, "saldo": e["saldo"] - valor, "en_caja": bool(turno)}, commit=False)
        respuesta = {"abono_id": abono.id, "credito_id": credito.id, "valor": valor, "saldo": e["saldo"] - valor,
                     "enlace": enlace_abono(abono.token_publico), "abrir_cajon": bool(turno) and metodo.tipo == "efectivo",
                     "comprobante": self.comprobante_de(abono)}
        resultado = idempotencia.guardar(self.db, self.ctx, 201, "Abono registrado.", respuesta)
        self.db.commit()
        return resultado

    def anular_abono(self, data: dict):
        """ El abono no se borra: queda una anulación con motivo (RN-CRE-03). Si entró a un turno que sigue abierto, el dinero
            sale de ese turno; si el turno ya cerró, el arqueo cerrado no se toca y queda en la auditoría """
        abono = self.querys.scoped(AbonoModel).filter(AbonoModel.id == como_uuid(data["abono_id"])).first()
        if not abono:
            raise CustomException("El abono no existe.", 404)
        if abono.origen == "devolucion":
            raise CustomException("Ese abono viene de una devolución: no se anula.", 409)
        self.servicio.bloquear_cliente(abono.cliente_id)
        if self.querys.scoped(AbonoAnulacionModel).filter(AbonoAnulacionModel.abono_id == abono.id).first():
            raise CustomException("Ese abono ya está anulado.", 409)
        motivo = clean_text(data["motivo"])
        if not motivo or len(motivo) < 5:
            raise CustomException("Escribe el motivo de la anulación.")
        autorizacion_id = consumir(self.db, self.ctx, "creditos.anular_abono", "abono", abono.id)
        if autorizacion_id is None and self.ctx["permisos"].get("creditos.anular_abono") != "directo":
            raise CustomException("No tienes permiso para esto.", 403)
        turno = self.db.get(TurnoModel, abono.turno_id) if abono.turno_id else None
        devuelve_dinero = bool(turno and turno.estado == "abierto")
        self.db.add(AbonoAnulacionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "abono_id": abono.id, "motivo": motivo,
                                         "usuario_id": self.ctx["usuario_id"], "turno_id": turno.id if devuelve_dinero else None,
                                         "autorizacion_id": autorizacion_id}))
        if devuelve_dinero:
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id,
                                             "metodo_pago_id": abono.metodo_pago_id, "tipo": "abono", "valor": -abono.valor,
                                             "motivo": f"Anulación de abono: {motivo}", "autorizacion_id": autorizacion_id,
                                             "usuario_id": self.ctx["usuario_id"]}))
        self.db.flush()
        self.querys.audit("creditos.abono.anular", "abono", abono.id, motivo=motivo, despues={
            "valor": abono.valor, "credito_id": str(abono.credito_id), "sale_del_turno": devuelve_dinero,
            "turno_cerrado": bool(turno and not devuelve_dinero)}, autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        credito = self.db.get(CreditoModel, abono.credito_id)
        return self.tools.output(200, "Abono anulado." + (" El dinero sale del turno abierto." if devuelve_dinero else ""), self.detalle(credito))

    # ---------- Comprobante del abono ----------

    def comprobante_de(self, abono) -> dict:
        credito = self.db.get(CreditoModel, abono.credito_id)
        cliente = self.db.get(ClienteModel, abono.cliente_id)
        empresa = self.db.get(EmpresaModel, abono.empresa_id)
        sede = self.db.get(SedeModel, abono.sede_id)
        metodo = self.db.get(MetodoPagoModel, abono.metodo_pago_id) if abono.metodo_pago_id else None
        pagado = self.servicio.pagado([credito.id]).get(credito.id, 0)
        anulado = bool(self.querys.scoped(AbonoAnulacionModel).filter(AbonoAnulacionModel.abono_id == abono.id).first())
        venta = self.numero(credito, self.documentos([credito.venta_id]))
        datos = {"empresa": empresa.nombre_comercial, "nit": f"{empresa.nit}-{empresa.dv}" if empresa.dv is not None else empresa.nit,
                 "sede": sede.nombre if sede else None, "fecha": abono.creado_en, "cliente": cliente.nombre, "venta": venta,
                 "valor": abono.valor, "metodo": metodo.nombre if metodo else ORIGENES_ABONO.get(abono.origen),
                 "saldo": max(credito.total - pagado, 0), "total_credito": credito.total, "anulado": anulado,
                 "enlace": enlace_abono(abono.token_publico)}
        datos["texto"] = texto_abono(datos)
        return datos

    def comprobante(self, data: dict):
        abono = self.querys.get_own(AbonoModel, data["abono_id"], "abono")
        return self.tools.output(200, "Comprobante del abono.", self.comprobante_de(abono))


def to_local_inicio(dia):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime(dia.year, dia.month, dia.day, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))


def pesos(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


def texto_abono(d: dict) -> str:
    """ Tiquete del abono para la impresora de la caja (42 columnas) """
    fecha = to_local(d["fecha"]).strftime("%d/%m/%Y %H:%M")
    lineas = [d["empresa"].center(42), f"NIT {d['nit']}".center(42)]
    if d.get("sede"):
        lineas.append(d["sede"].center(42))
    lineas += ["-" * 42, "COMPROBANTE DE ABONO".center(42) + ("\n" + "*** ANULADO ***".center(42) if d["anulado"] else ""),
               f"Fecha: {fecha}", f"Cliente: {d['cliente']}"[:42]]
    if d.get("venta"):
        lineas.append(d["venta"][:42] if d["venta"].startswith("Saldo inicial") else f"Crédito de la venta {d['venta']}")
    lineas += ["-" * 42, f"{'Abono (' + d['metodo'] + ')':<28}{pesos(d['valor']):>14}"[:42], f"{'Saldo del crédito':<28}{pesos(d['saldo']):>14}",
               "-" * 42, "Consulte este abono en:", d["enlace"]]
    return "\n".join(lineas)
