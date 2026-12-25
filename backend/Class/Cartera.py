import base64
from datetime import date
from sqlalchemy import or_
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, now
from Utils.autorizacion import consumir
from Utils import idempotencia
from Utils.imagenes import decodificar
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils.cartera import ServicioCartera, guardar_soporte, leer_soporte
from Querys.base import Querys
from Models.cartera_model import (CuentaBancariaModel, MovimientoBancarioModel, CuentaPorPagarModel, PagoProveedorModel,
                                  PagoProveedorAnulacionModel, TIPOS_CUENTA, TIPOS_MOVIMIENTO_BANCO)
from Models.compra_model import CompraModel
from Models.proveedor_model import ProveedorModel
from Models.usuario_model import UsuarioModel

FILTROS_PAGAR = ["todas", "pendientes", "en_mora", "proximas", "pagadas"]
TRAMOS = [("corriente", "Al día"), ("d1_30", "1 a 30 días"), ("d31_60", "31 a 60 días"), ("d61_90", "61 a 90 días"), ("mas_90", "Más de 90 días")]


def tramo(dias_mora: int) -> str:
    if dias_mora <= 0:
        return "corriente"
    if dias_mora <= 30:
        return "d1_30"
    if dias_mora <= 60:
        return "d31_60"
    return "d61_90" if dias_mora <= 90 else "mas_90"


def pesos(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


def fecha_pago(valor, minima: date) -> date:
    hoy = fecha_local()
    if not valor:
        return hoy
    try:
        dia = date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise CustomException("La fecha del pago no es válida.")
    if dia > hoy:
        raise CustomException("La fecha del pago no puede ser futura.")
    if dia < minima:
        raise CustomException("La fecha del pago no puede ser anterior a la factura.")
    return dia


class Cartera:
    """ Cartera y pagos (11-09, boceto 19): por pagar a proveedores (RN-CAR-01/02), por cobrar a clientes (los créditos del
        bloque 3 por antigüedad) y bancos (el saldo es la suma de los movimientos) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.servicio = ServicioCartera(db, ctx)

    # ---------- Por pagar ----------

    def filas_pagar(self, data: dict) -> list:
        query = self.querys.scoped(CuentaPorPagarModel).outerjoin(CompraModel, CompraModel.id == CuentaPorPagarModel.compra_id).join(
            ProveedorModel, ProveedorModel.id == CuentaPorPagarModel.proveedor_id)
        texto = clean_text(data.get("q"))
        if texto:
            query = query.filter(or_(ProveedorModel.nombre.ilike(f"%{texto}%"), CompraModel.factura_numero.ilike(f"%{texto}%"),
                                     CuentaPorPagarModel.factura_anterior.ilike(f"%{texto}%")))
        if data.get("proveedor_id"):
            query = query.filter(CuentaPorPagarModel.proveedor_id == como_uuid(data["proveedor_id"]))
        filas = query.with_entities(CuentaPorPagarModel, CompraModel, ProveedorModel).order_by(CuentaPorPagarModel.vence_en).limit(3000).all()
        estados = self.servicio.estados([c for c, _, _ in filas])
        return [{
            "id": c.id, "compra_id": c.compra_id, "proveedor_id": p.id, "proveedor": p.nombre, "factura": c.factura_anterior or compra.factura_numero,
            "saldo_inicial": bool(c.factura_anterior), "recibida": compra.creado_en if compra else None, "fecha_factura": c.fecha_factura,
            "vence_en": c.vence_en, "total": compra.total if compra else c.valor, "valor": c.valor,
            **estados[c.id]} for c, compra, p in filas]

    def indicadores_pagar(self, filas: list) -> dict:
        pendientes = [f for f in filas if f["saldo"] > 0]
        vencidas = [f for f in pendientes if f["estado"] == "en_mora"]
        proximas = [f for f in pendientes if f["estado"] in ("vence_hoy", "vence_pronto")]
        saldos = self.servicio.saldos()
        cuentas = self.querys.scoped(CuentaBancariaModel).filter(CuentaBancariaModel.activo.is_(True)).order_by(CuentaBancariaModel.nombre).all()
        return {
            "por_pagar": sum(f["saldo"] for f in pendientes), "facturas": len(pendientes),
            "vencido": sum(f["saldo"] for f in vencidas), "facturas_vencidas": len(vencidas),
            "proximos": sum(f["saldo"] for f in proximas), "facturas_proximas": len(proximas),
            "bancos": sum(saldos.get(c.id, 0) for c in cuentas), "cuentas": [c.nombre for c in cuentas],
        }

    def por_pagar(self, data: dict):
        filas = self.filas_pagar(data)
        indicadores = self.indicadores_pagar(filas)
        filtro = data.get("filtro") or "todas"
        if filtro == "pendientes":
            filas = [f for f in filas if f["saldo"] > 0]
        elif filtro == "en_mora":
            filas = [f for f in filas if f["estado"] == "en_mora"]
        elif filtro == "proximas":
            filas = [f for f in filas if f["estado"] in ("vence_hoy", "vence_pronto")]
        elif filtro == "pagadas":
            filas = [f for f in filas if f["estado"] == "pagada"]
        else:
            # Lo que se debe primero (por vencimiento); las pagadas al final, las más recientes arriba
            filas.sort(key=lambda f: (f["saldo"] <= 0, f["vence_en"].toordinal() * (1 if f["saldo"] > 0 else -1)))
        return self.tools.output(200, "Cuentas por pagar.", {"cuentas": filas[:500], "total": len(filas), "indicadores": indicadores})

    def cuenta(self, data: dict):
        cuenta = self.querys.get_own(CuentaPorPagarModel, data["cuenta_id"], "cuenta por pagar")
        return self.tools.output(200, "Cuenta por pagar.", self.detalle(cuenta))

    def detalle(self, c: CuentaPorPagarModel) -> dict:
        compra = self.db.get(CompraModel, c.compra_id) if c.compra_id else None
        proveedor = self.db.get(ProveedorModel, c.proveedor_id)
        pagos = self.querys.scoped(PagoProveedorModel).filter(PagoProveedorModel.cuenta_por_pagar_id == c.id).order_by(PagoProveedorModel.creado_en).all()
        anulaciones = {a.pago_id: a for a in self.querys.scoped(PagoProveedorAnulacionModel).filter(
            PagoProveedorAnulacionModel.pago_id.in_([p.id for p in pagos] or [None])).all()}
        bancos = {b.id: b.nombre for b in self.querys.scoped(CuentaBancariaModel).all()}
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(
            UsuarioModel.id.in_({p.usuario_id for p in pagos} | {a.usuario_id for a in anulaciones.values()} or {None})).all()}
        return {
            "id": c.id, "compra_id": c.compra_id, "proveedor": {"id": proveedor.id, "nombre": proveedor.nombre, "nit": proveedor.nit},
            "factura": c.factura_anterior or compra.factura_numero, "saldo_inicial": bool(c.factura_anterior), "fecha_factura": c.fecha_factura,
            "recibida": compra.creado_en if compra else None, "vence_en": c.vence_en,
            "total": compra.total if compra else c.valor, "retenciones": compra.retenciones if compra else 0, "valor": c.valor, **self.servicio.estados([c])[c.id],
            "pagos": [{
                "id": p.id, "fecha": p.fecha, "registrado": p.creado_en, "valor": p.valor, "descuento": p.descuento, "cuenta": bancos.get(p.cuenta_bancaria_id),
                "referencia": p.referencia, "usuario": usuarios.get(p.usuario_id), "soporte": p.soporte_tipo, "anulado": p.id in anulaciones,
                "anulacion": {"motivo": anulaciones[p.id].motivo, "fecha": anulaciones[p.id].creado_en, "usuario": usuarios.get(anulaciones[p.id].usuario_id)}
                if p.id in anulaciones else None} for p in pagos],
        }

    def pagar(self, data: dict):
        """ RN-CAR-02: pago total o parcial desde una cuenta bancaria, con soporte. Si la cuenta queda en negativo se permite con aviso
            (el banco real puede tener sobregiro). El pronto pago descuenta solo si se paga todo el saldo dentro del plazo del proveedor """
        previa = idempotencia.reservar(self.db, self.ctx, "/cartera/pagar", {k: v for k, v in data.items() if k != "soporte"})
        if previa:
            return previa
        cuenta = self.querys.get_own(CuentaPorPagarModel, data["cuenta_id"], "cuenta por pagar")
        # La deuda se bloquea a través del proveedor (las tablas de solo inserción no se bloquean): dos pagos a la vez no pasan del saldo
        proveedor = self.db.query(ProveedorModel).filter(ProveedorModel.id == cuenta.proveedor_id).with_for_update().first()
        banco = self.servicio.cuenta_bancaria(como_uuid(data["cuenta_bancaria_id"]), lock=True)
        if not banco.activo:
            raise CustomException("Esa cuenta bancaria está inactiva.", 409)
        dia = fecha_pago(data.get("fecha"), cuenta.fecha_factura)
        e = self.servicio.estados([cuenta], hoy=dia)[cuenta.id]
        valor = int(data["valor"])
        if valor <= 0:
            raise CustomException("El valor del pago debe ser mayor que cero.")
        if e["saldo"] <= 0:
            raise CustomException("Esa factura ya está pagada.", 409)
        descuento = 0
        if data.get("pronto_pago"):
            if not e["pronto_pago"]:
                raise CustomException("El descuento por pronto pago ya no aplica para esta factura.", 409)
            descuento = e["pronto_pago"]["descuento"]
            if valor + descuento != e["saldo"]:
                raise CustomException(f"Con pronto pago se paga todo el saldo: {pesos(e['saldo'] - descuento)}.", 409)
        if valor + descuento > e["saldo"]:
            raise CustomException(f"El pago supera el saldo de la factura ({pesos(e['saldo'])}).", 409)
        soporte = data.get("soporte") or {}
        if not soporte.get("archivo"):
            raise CustomException("Adjunta el soporte del pago (foto o PDF del comprobante).")
        ruta, tipo = guardar_soporte(decodificar(soporte["archivo"], "El soporte"), self.ctx["empresa_id"])
        factura = cuenta.factura_anterior or self.db.get(CompraModel, cuenta.compra_id).factura_numero
        pago = PagoProveedorModel({
            "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "cuenta_por_pagar_id": cuenta.id, "proveedor_id": proveedor.id,
            "cuenta_bancaria_id": banco.id, "valor": valor, "descuento": descuento, "fecha": dia, "referencia": clean_text(data.get("referencia")),
            "soporte": ruta, "soporte_tipo": tipo, "usuario_id": self.ctx["usuario_id"]})
        self.db.add(pago)
        self.db.flush()
        self.servicio.mover(banco, "pago_proveedor", -valor, f"Pago a {proveedor.nombre} · factura {factura}", dia, pago.id)
        self.db.flush()
        saldo_banco = self.servicio.saldos([banco.id]).get(banco.id, 0)
        saldo = e["saldo"] - valor - descuento
        aviso = f"La cuenta {banco.nombre} quedó en {pesos(saldo_banco)}: revisa que el banco tenga el sobregiro." if saldo_banco < 0 else None
        self.querys.audit("cartera.pago.registrar", "cuenta_por_pagar", cuenta.id, despues={
            "proveedor": proveedor.nombre, "factura": factura, "valor": valor, "descuento": descuento, "cuenta": banco.nombre,
            "saldo": saldo, "sobregiro": saldo_banco < 0}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Pago registrado." + (" Quedó pagada." if saldo <= 0 else ""),
                                         {"pago_id": pago.id, "saldo": saldo, "saldo_banco": saldo_banco, "aviso": aviso})
        self.db.commit()
        return respuesta

    def anular_pago(self, data: dict):
        """ El pago no se borra: queda una anulación con motivo y supervisor; el dinero vuelve a la cuenta bancaria y el saldo se reabre """
        pago = self.querys.scoped(PagoProveedorModel).filter(PagoProveedorModel.id == como_uuid(data["pago_id"])).first()
        if not pago:
            raise CustomException("El pago no existe.", 404)
        self.db.query(ProveedorModel).filter(ProveedorModel.id == pago.proveedor_id).with_for_update().first()
        if self.querys.scoped(PagoProveedorAnulacionModel).filter(PagoProveedorAnulacionModel.pago_id == pago.id).first():
            raise CustomException("Ese pago ya está anulado.", 409)
        motivo = clean_text(data["motivo"])
        if not motivo or len(motivo) < 5:
            raise CustomException("Escribe el motivo de la anulación.")
        autorizacion_id = consumir(self.db, self.ctx, "cartera.anular_pago", "pago_proveedor", pago.id)
        banco = self.servicio.cuenta_bancaria(pago.cuenta_bancaria_id, lock=True)
        self.db.add(PagoProveedorAnulacionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "pago_id": pago.id, "motivo": motivo,
                                                 "usuario_id": self.ctx["usuario_id"], "autorizacion_id": autorizacion_id}))
        self.servicio.mover(banco, "anulacion_pago", pago.valor, f"Anulación de pago: {motivo}", fecha_local(), pago.id)
        self.db.flush()
        self.querys.audit("cartera.pago.anular", "pago_proveedor", pago.id, motivo=motivo, despues={
            "valor": pago.valor, "descuento": pago.descuento, "cuenta": banco.nombre}, autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        cuenta = self.db.get(CuentaPorPagarModel, pago.cuenta_por_pagar_id)
        return self.tools.output(200, "Pago anulado: el saldo de la factura se reabrió.", self.detalle(cuenta))

    def soporte(self, data: dict):
        pago = self.querys.get_own(PagoProveedorModel, data["pago_id"], "pago")
        if not pago.soporte:
            raise CustomException("Ese pago no tiene soporte.", 404)
        contenido = leer_soporte(pago.soporte)
        self.querys.audit("cartera.soporte.ver", "pago_proveedor", pago.id)
        tipo = "application/pdf" if pago.soporte_tipo == "pdf" else "image/jpeg"
        return self.tools.output(200, "Soporte del pago.", {"tipo": pago.soporte_tipo,
                                                            "archivo": f"data:{tipo};base64," + base64.b64encode(contenido).decode()})

    # ---------- Por cobrar ----------

    def filas_cobrar(self, data: dict) -> tuple:
        from Class.Credito import Credito
        creditos, _ = Credito(self.db, self.ctx).filas({"q": data.get("q")} if data.get("q") else {})
        clientes = {}
        for f in creditos:
            if f["saldo"] <= 0:
                continue
            c = clientes.setdefault(f["cliente_id"], {"cliente_id": f["cliente_id"], "cliente": f["cliente"], "telefono": f["telefono"], "creditos": 0,
                                                      "saldo": 0, "dias_mora": 0, **{t: 0 for t, _ in TRAMOS}})
            c["creditos"] += 1
            c["saldo"] += f["saldo"]
            c["dias_mora"] = max(c["dias_mora"], f["dias_mora"] or 0)
            c[tramo(f["dias_mora"] or 0)] += f["saldo"]
        filas = sorted(clientes.values(), key=lambda c: (-c["dias_mora"], -c["saldo"]))
        totales = {t: sum(c[t] for c in filas) for t, _ in TRAMOS}
        return filas, totales

    def por_cobrar(self, data: dict):
        filas, totales = self.filas_cobrar(data)
        indicadores = {"por_cobrar": sum(c["saldo"] for c in filas), "clientes": len(filas),
                       "en_mora": sum(c["saldo"] - c["corriente"] for c in filas), "clientes_mora": sum(1 for c in filas if c["dias_mora"] > 0),
                       "mas_90": totales["mas_90"]}
        return self.tools.output(200, "Cuentas por cobrar.", {"clientes": filas[:500], "tramos": [{"codigo": t, "nombre": n, "valor": totales[t]}
                                                                                                    for t, n in TRAMOS], "indicadores": indicadores})

    # ---------- Bancos ----------

    def bancos(self, data: dict):
        cuentas = self.querys.scoped(CuentaBancariaModel).order_by(CuentaBancariaModel.activo.desc(), CuentaBancariaModel.nombre).all()
        saldos = self.servicio.saldos([c.id for c in cuentas])
        filas = [{"id": c.id, "nombre": c.nombre, "banco": c.banco, "tipo": c.tipo, "tipo_nombre": TIPOS_CUENTA[c.tipo], "numero_final": c.numero_final,
                  "activo": c.activo, "saldo": saldos.get(c.id, 0)} for c in cuentas]
        return self.tools.output(200, "Cuentas bancarias.", {"cuentas": filas, "total": sum(f["saldo"] for f in filas if f["activo"]),
                                                             "tipos": [{"codigo": k, "nombre": v} for k, v in TIPOS_CUENTA.items()]})

    def movimientos(self, data: dict):
        banco = self.servicio.cuenta_bancaria(como_uuid(data["cuenta_bancaria_id"]))
        movimientos = self.querys.scoped(MovimientoBancarioModel).filter(MovimientoBancarioModel.cuenta_bancaria_id == banco.id).order_by(
            MovimientoBancarioModel.fecha, MovimientoBancarioModel.creado_en).all()
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({m.usuario_id for m in movimientos} or {None})).all()}
        saldo, filas = 0, []
        for m in movimientos:
            saldo += m.valor
            filas.append({"id": m.id, "fecha": m.fecha, "registrado": m.creado_en, "tipo": m.tipo, "tipo_nombre": TIPOS_MOVIMIENTO_BANCO[m.tipo],
                          "valor": m.valor, "saldo": saldo, "motivo": m.motivo, "usuario": usuarios.get(m.usuario_id)})
        filas.reverse()
        return self.tools.output(200, "Movimientos.", {"cuenta": {"id": banco.id, "nombre": banco.nombre, "saldo": saldo}, "movimientos": filas[:500]})

    def guardar_cuenta(self, data: dict):
        cuenta_id = como_uuid(data.get("cuenta_bancaria_id"))
        campos = {"nombre": clean_text(data["nombre"]), "banco": clean_text(data.get("banco")), "tipo": data["tipo"],
                  "numero_final": "".join(c for c in str(data.get("numero_final") or "") if c.isdigit())[-4:] or None}
        if data.get("activo") is not None:
            campos["activo"] = data["activo"] is True
        repetida = self.querys.scoped(CuentaBancariaModel).filter(CuentaBancariaModel.nombre == campos["nombre"])
        if cuenta_id:
            repetida = repetida.filter(CuentaBancariaModel.id != cuenta_id)
        if repetida.first():
            raise CustomException("Ya hay una cuenta con ese nombre.", 409)
        if cuenta_id:
            cuenta = self.servicio.cuenta_bancaria(cuenta_id, lock=True)
            antes = {k: getattr(cuenta, k) for k in campos}
            for k, v in campos.items():
                setattr(cuenta, k, v)
            cuenta.actualizado_en = now()
            self.db.flush()
            self.querys.audit("bancos.cuenta.editar", "cuenta_bancaria", cuenta.id, antes=antes, despues=campos, commit=False)
        else:
            cuenta = CuentaBancariaModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
            self.db.add(cuenta)
            self.db.flush()
            inicial = int(data.get("saldo_inicial") or 0)
            if inicial:
                motivo = clean_text(data.get("motivo"))
                if not motivo or len(motivo) < 5:
                    raise CustomException("Escribe de dónde sale el saldo inicial (por ejemplo, el extracto del mes).")
                self.servicio.mover(cuenta, "saldo_inicial", inicial, motivo)
            self.querys.audit("bancos.cuenta.crear", "cuenta_bancaria", cuenta.id, despues={**campos, "saldo_inicial": inicial}, commit=False)
        self.db.commit()
        return self.tools.output(201 if not cuenta_id else 200, "Cuenta guardada.", {"id": cuenta.id})

    def movimiento(self, data: dict):
        """ Ingreso o egreso manual de una cuenta (consignación de la caja, comisión del banco…): siempre con motivo """
        previa = idempotencia.reservar(self.db, self.ctx, "/cartera/movimiento", data)
        if previa:
            return previa
        banco = self.servicio.cuenta_bancaria(como_uuid(data["cuenta_bancaria_id"]), lock=True)
        if not banco.activo:
            raise CustomException("Esa cuenta bancaria está inactiva.", 409)
        valor = int(data["valor"])
        if valor <= 0:
            raise CustomException("El valor debe ser mayor que cero.")
        motivo = clean_text(data["motivo"])
        if not motivo or len(motivo) < 5:
            raise CustomException("Escribe el motivo del movimiento.")
        dia = fecha_pago(data.get("fecha"), date(2000, 1, 1))
        tipo = data["tipo"]
        self.servicio.mover(banco, tipo, valor if tipo == "ingreso" else -valor, motivo, dia)
        self.db.flush()
        self.querys.audit(f"bancos.movimiento.{tipo}", "cuenta_bancaria", banco.id, motivo=motivo, despues={"valor": valor, "fecha": str(dia)}, commit=False)
        saldo = self.servicio.saldos([banco.id]).get(banco.id, 0)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Movimiento registrado.", {"saldo": saldo})
        self.db.commit()
        return respuesta

    # ---------- Exportar ----------

    def exportar(self, data: dict):
        """ Para el contador (tarea 4.5): la cartera por pagar, por cobrar o los saldos de bancos en Excel """
        pestana = data.get("pestana") or "por_pagar"
        hoy = fecha_local()
        if pestana == "por_cobrar":
            filas, _ = self.filas_cobrar(data)
            titulos = ["Cliente", "Teléfono", "Créditos", "Saldo", *[n for _, n in TRAMOS], "Días de mora"]
            datos = [[c["cliente"], c["telefono"], c["creditos"], c["saldo"], *[c[t] for t, _ in TRAMOS], c["dias_mora"] or None] for c in filas]
            hoja, nombre = "Por cobrar", f"cartera-por-cobrar-{hoy.isoformat()}"
        elif pestana == "bancos":
            cuentas = self.querys.scoped(CuentaBancariaModel).order_by(CuentaBancariaModel.nombre).all()
            saldos = self.servicio.saldos([c.id for c in cuentas])
            titulos = ["Cuenta", "Banco", "Tipo", "Termina en", "Activa", "Saldo"]
            datos = [[c.nombre, c.banco, TIPOS_CUENTA[c.tipo], c.numero_final, "Sí" if c.activo else "No", saldos.get(c.id, 0)] for c in cuentas]
            hoja, nombre = "Bancos", f"bancos-{hoy.isoformat()}"
        else:
            filas = [f for f in self.filas_pagar(data) if f["saldo"] > 0 or data.get("incluir_pagadas")]
            titulos = ["Proveedor", "Factura", "Fecha factura", "Vence", "Total factura", "Valor a pagar", "Devuelto", "Pagado", "Saldo", "Estado", "Días de mora"]
            datos = [[f["proveedor"], f["factura"], f["fecha_factura"], f["vence_en"], f["total"], f["valor"], f["devuelto"], f["pagado"], f["saldo"],
                      f["estado_nombre"], f["dias_mora"] or None] for f in filas]
            hoja, nombre = "Por pagar", f"cartera-por-pagar-{hoy.isoformat()}"
        self.querys.audit("cartera.exportar", "cartera", None, despues={"pestana": pestana, "filas": len(datos)}, commit=True)
        return respuesta_archivo(nombre, "xlsx", generar_xlsx(hoja, titulos, datos))
