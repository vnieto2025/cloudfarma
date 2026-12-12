import base64
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, now, DEFAULT_TIMEZONE
from Utils.autorizacion import consumir
from Utils import idempotencia
from Utils.imagenes import decodificar
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils.cartera import ServicioCartera, guardar_soporte, leer_soporte
from Querys.caja import CajaQuerys
from Models.gasto_model import (CategoriaGastoModel, CajaMenorModel, GastoModel, GastoAnulacionModel, MovimientoCajaMenorModel,
                                ORIGENES_GASTO)
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.turno_model import TurnoModel
from Models.caja_model import CajaModel
from Models.sede_model import SedeModel
from Models.cartera_model import CuentaBancariaModel
from Models.usuario_model import UsuarioModel

FILTROS = ["todos", "caja_menor", "caja", "banco", "movimientos_caja", "sin_soporte"]


def pesos(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


def inicio_dia(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))


class Gasto:
    """ Gastos, caja menor y retiros de caja (11-08, F3-01 bloque 5). El gasto no se edita: se anula con motivo y supervisor.
        El dinero sale de su origen con un movimiento en la tabla de ese origen: movimiento_caja (el cierre del turno lo descuenta,
        RN-GAS-01), movimiento_caja_menor o movimiento_bancario """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)
        self.banco = ServicioCartera(db, ctx)
        self.empresa_id = ctx["empresa_id"]

    # ---------- Apoyos ----------

    def sede_de(self, sede_id=None) -> SedeModel:
        sedes = self.ctx.get("sedes") or []
        sede_id = como_uuid(sede_id) or (sedes[0]["id"] if sedes else None)
        if not sede_id or not any(str(x["id"]) == str(sede_id) for x in sedes):
            raise CustomException("No tienes acceso a esa sede.", 403)
        return self.db.get(SedeModel, sede_id)

    def umbral_soporte(self) -> int:
        valor = parametro(self.db, self.empresa_id, "gasto_soporte_obligatorio_desde", defecto=PARAMETROS_EMPRESA["gasto_soporte_obligatorio_desde"])
        return int((valor or {}).get("valor", 0))

    def caja_menor_de(self, sede_id, lock=False) -> CajaMenorModel:
        query = self.querys.scoped(CajaMenorModel).filter(CajaMenorModel.sede_id == sede_id)
        return (query.with_for_update() if lock else query).first()

    def saldo_caja_menor(self, caja_menor_id) -> int:
        return int(self.querys.scoped(MovimientoCajaMenorModel).with_entities(func.coalesce(func.sum(MovimientoCajaMenorModel.valor), 0)).filter(
            MovimientoCajaMenorModel.caja_menor_id == caja_menor_id).scalar())

    def efectivo_del_turno(self, turno) -> tuple:
        efectivo = self.querys.efectivo()
        return efectivo, sum(t["valor"] for t in self.querys.dinero_por_metodo(turno.id).get(efectivo.id, {}).values())

    def turno_propio(self) -> TurnoModel:
        turno = self.querys.turno_abierto_de_usuario(lock=True)
        if not turno:
            raise CustomException("Para pagar desde la caja necesitas tu turno abierto.", 409, {"codigo": "sin_turno"})
        return turno

    @staticmethod
    def fecha_de(valor) -> date:
        hoy = fecha_local()
        if not valor:
            return hoy
        dia = date.fromisoformat(str(valor)[:10])
        if dia > hoy:
            raise CustomException("La fecha del gasto no puede ser futura.")
        return dia

    def anulados(self, ids) -> dict:
        return {a.gasto_id: a for a in self.querys.scoped(GastoAnulacionModel).filter(GastoAnulacionModel.gasto_id.in_(list(ids) or [None])).all()}

    # ---------- Contexto del registro ----------

    def contexto(self, data: dict):
        """ Lo que necesita la ventana Registrar gasto: categorías, de dónde puede salir el dinero y desde qué valor se exige soporte """
        sede = self.sede_de(data.get("sede_id"))
        turno = self.querys.turno_abierto_de_usuario()
        caja = None
        if turno:
            efectivo, en_caja = self.efectivo_del_turno(turno)
            caja = {"turno_id": turno.id, "nombre": self.db.get(CajaModel, turno.caja_id).nombre, "efectivo": en_caja}
        completo = self.ctx["permisos"].get("gastos.ver") == "directo"
        menor = self.caja_menor_de(sede.id) if completo else None
        categorias = self.querys.scoped(CategoriaGastoModel).filter(CategoriaGastoModel.activo.is_(True)).order_by(CategoriaGastoModel.nombre).all()
        bancos = self.querys.scoped(CuentaBancariaModel).filter(CuentaBancariaModel.activo.is_(True)).order_by(
            CuentaBancariaModel.nombre).all() if completo else []
        return self.tools.output(200, "Contexto de gastos.", {
            "sede": {"id": sede.id, "nombre": sede.nombre},
            "categorias": [{"id": c.id, "nombre": c.nombre} for c in categorias],
            "caja": caja,
            "caja_menor": {"id": menor.id, "saldo": self.saldo_caja_menor(menor.id)} if menor and menor.activo else None,
            "bancos": [{"id": b.id, "nombre": b.nombre} for b in bancos],
            "soporte_obligatorio_desde": self.umbral_soporte(),
        })

    # ---------- Registrar y anular ----------

    def registrar(self, data: dict):
        """ RN-GAS-01/02. Desde la caja: sale del efectivo del turno abierto de quien registra (el cierre lo descuenta). Desde la caja
            menor: no puede dejarla en negativo. Desde el banco: un movimiento de la cuenta (se permite sobregiro con aviso, como en cartera) """
        previa = idempotencia.reservar(self.db, self.ctx, "/gasto/registrar", {k: v for k, v in data.items() if k != "soporte"})
        if previa:
            return previa
        origen = data["origen"]
        if origen != "caja" and self.ctx["permisos"].get("gastos.ver") != "directo":
            raise CustomException("Con tu rol los gastos se pagan desde la caja.", 403)
        categoria = self.querys.scoped(CategoriaGastoModel).filter(CategoriaGastoModel.id == como_uuid(data["categoria_id"])).first()
        if not categoria or not categoria.activo:
            raise CustomException("La categoría no existe o está inactiva.")
        concepto = clean_text(data["concepto"])
        if not concepto or len(concepto) < 3:
            raise CustomException("Escribe el concepto del gasto.")
        valor = int(data["valor"])
        if valor <= 0:
            raise CustomException("El valor del gasto debe ser mayor que cero.")
        soporte = data.get("soporte") or {}
        umbral = self.umbral_soporte()
        if not soporte.get("archivo") and valor >= umbral:
            raise CustomException(f"Desde {pesos(umbral)} el gasto lleva soporte: toma la foto de la factura o adjunta el PDF.", 400,
                                  {"codigo": "soporte_obligatorio", "desde": umbral})
        ruta, tipo = guardar_soporte(decodificar(soporte["archivo"], "El soporte"), self.empresa_id) if soporte.get("archivo") else (None, None)
        gasto_id = nuevo_id()
        campos = {"id": gasto_id, "empresa_id": self.empresa_id, "categoria_id": categoria.id, "concepto": concepto,
                  "beneficiario": clean_text(data.get("beneficiario")), "valor": valor, "origen": origen,
                  "referencia": clean_text(data.get("referencia")), "soporte": ruta, "soporte_tipo": tipo, "usuario_id": self.ctx["usuario_id"]}
        aviso, donde = None, None
        if origen == "caja":
            turno = self.turno_propio()
            efectivo, en_caja = self.efectivo_del_turno(turno)
            if valor > en_caja:
                raise CustomException(f"En la caja debe haber {pesos(en_caja)} en efectivo: no alcanza para este gasto.", 409)
            donde = self.db.get(CajaModel, turno.caja_id).nombre
            campos.update(sede_id=turno.sede_id, turno_id=turno.id, metodo="Efectivo", fecha=fecha_local())
            self.db.add(GastoModel(campos))
            self.db.flush()
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "turno_id": turno.id, "metodo_pago_id": efectivo.id,
                                             "tipo": "gasto", "valor": -valor, "motivo": concepto, "gasto_id": gasto_id,
                                             "usuario_id": self.ctx["usuario_id"]}))
        elif origen == "caja_menor":
            sede = self.sede_de(data.get("sede_id"))
            menor = self.caja_menor_de(sede.id, lock=True)
            if not menor or not menor.activo:
                raise CustomException(f"{sede.nombre} no tiene caja menor activa.", 409)
            saldo = self.saldo_caja_menor(menor.id)
            if valor > saldo:
                raise CustomException(f"La caja menor tiene {pesos(saldo)}: no alcanza. Reembólsala primero.", 409)
            donde = "Caja menor"
            campos.update(sede_id=sede.id, caja_menor_id=menor.id, metodo="Efectivo", fecha=self.fecha_de(data.get("fecha")))
            self.db.add(GastoModel(campos))
            self.db.flush()
            self.db.add(MovimientoCajaMenorModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "caja_menor_id": menor.id, "tipo": "gasto",
                                                  "valor": -valor, "motivo": concepto, "gasto_id": gasto_id, "usuario_id": self.ctx["usuario_id"]}))
        else:
            sede = self.sede_de(data.get("sede_id"))
            cuenta = self.banco.cuenta_bancaria(como_uuid(data.get("cuenta_bancaria_id")), lock=True)
            if not cuenta.activo:
                raise CustomException("Esa cuenta bancaria está inactiva.", 409)
            donde = cuenta.nombre
            dia = self.fecha_de(data.get("fecha"))
            campos.update(sede_id=sede.id, cuenta_bancaria_id=cuenta.id, metodo=clean_text(data.get("metodo")) or "Transferencia", fecha=dia)
            self.db.add(GastoModel(campos))
            self.db.flush()
            self.banco.mover(cuenta, "gasto", -valor, f"Gasto: {concepto}", dia, gasto_id=gasto_id)
            self.db.flush()
            saldo = self.banco.saldos([cuenta.id]).get(cuenta.id, 0)
            if saldo < 0:
                aviso = f"La cuenta {cuenta.nombre} quedó en {pesos(saldo)}: revisa que el banco tenga el sobregiro."
        self.db.flush()
        self.querys.audit("gastos.registrar", "gasto", gasto_id, despues={
            "concepto": concepto, "categoria": categoria.nombre, "valor": valor, "origen": ORIGENES_GASTO[origen], "pagado_desde": donde,
            "soporte": tipo}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Gasto registrado.", {"id": gasto_id, "aviso": aviso,
                                                                                         "sin_soporte": ruta is None})
        self.db.commit()
        return respuesta

    def anular(self, data: dict):
        """ El gasto no se borra: una anulación con motivo y supervisor devuelve el dinero a su origen. Si salió de la caja, solo
            mientras ese turno no esté cerrado (un cierre no se edita, RN-TUR-06) """
        gasto = self.querys.get_own(GastoModel, data["gasto_id"], "gasto")
        motivo = clean_text(data["motivo"])
        if not motivo or len(motivo) < 5:
            raise CustomException("Escribe el motivo de la anulación.")
        # Se bloquea la fila maestra del origen: dos anulaciones a la vez no devuelven dos veces el dinero
        turno = menor = cuenta = None
        if gasto.origen == "caja":
            turno = self.db.query(TurnoModel).filter(TurnoModel.id == gasto.turno_id).with_for_update().first()
            if turno.estado == "cerrado":
                raise CustomException("El turno de ese gasto ya se cerró: el dinero se corrige con un ingreso en la caja.", 409)
        elif gasto.origen == "caja_menor":
            menor = self.db.query(CajaMenorModel).filter(CajaMenorModel.id == gasto.caja_menor_id).with_for_update().first()
        else:
            cuenta = self.banco.cuenta_bancaria(gasto.cuenta_bancaria_id, lock=True)
        if self.querys.scoped(GastoAnulacionModel).filter(GastoAnulacionModel.gasto_id == gasto.id).first():
            raise CustomException("Ese gasto ya está anulado.", 409)
        autorizacion_id = consumir(self.db, self.ctx, "gastos.anular", "gasto", gasto.id)
        self.db.add(GastoAnulacionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "gasto_id": gasto.id, "motivo": motivo,
                                         "usuario_id": self.ctx["usuario_id"], "autorizacion_id": autorizacion_id}))
        self.db.flush()
        texto = f"Anulación de gasto: {gasto.concepto}"
        if turno:
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "turno_id": turno.id,
                                             "metodo_pago_id": self.querys.efectivo().id, "tipo": "anulacion_gasto", "valor": gasto.valor,
                                             "motivo": texto, "gasto_id": gasto.id, "autorizacion_id": autorizacion_id,
                                             "usuario_id": self.ctx["usuario_id"]}))
        elif menor:
            self.db.add(MovimientoCajaMenorModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "caja_menor_id": menor.id,
                                                  "tipo": "anulacion_gasto", "valor": gasto.valor, "motivo": texto, "gasto_id": gasto.id,
                                                  "usuario_id": self.ctx["usuario_id"]}))
        else:
            self.banco.mover(cuenta, "anulacion_gasto", gasto.valor, texto, fecha_local(), gasto_id=gasto.id)
        self.db.flush()
        self.querys.audit("gastos.anular", "gasto", gasto.id, motivo=motivo, despues={"concepto": gasto.concepto, "valor": gasto.valor,
                                                                                     "origen": ORIGENES_GASTO[gasto.origen]},
                          autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Gasto anulado: el dinero volvió a su origen.", {"id": gasto.id})

    def soporte(self, data: dict):
        gasto = self.querys.get_own(GastoModel, data["gasto_id"], "gasto")
        if not gasto.soporte:
            raise CustomException("Ese gasto no tiene soporte.", 404)
        contenido = leer_soporte(gasto.soporte)
        self.querys.audit("gastos.soporte.ver", "gasto", gasto.id)
        tipo = "application/pdf" if gasto.soporte_tipo == "pdf" else "image/jpeg"
        return self.tools.output(200, "Soporte del gasto.", {"tipo": gasto.soporte_tipo,
                                                             "archivo": f"data:{tipo};base64," + base64.b64encode(contenido).decode()})

    # ---------- Listado (boceto 18) ----------

    def periodo(self, data: dict) -> tuple:
        hoy = fecha_local()
        desde = date.fromisoformat(str(data["desde"])[:10]) if data.get("desde") else hoy.replace(day=1)
        hasta = date.fromisoformat(str(data["hasta"])[:10]) if data.get("hasta") else hoy
        if hasta < desde:
            raise CustomException("La fecha final es anterior a la inicial.")
        return desde, hasta

    def filas(self, data: dict) -> tuple:
        sede = self.sede_de(data.get("sede_id"))
        desde, hasta = self.periodo(data)
        filtro = data.get("filtro") or "todos"
        texto = (clean_text(data.get("q")) or "").lower()
        filas = []
        cajas = {c.id: c.nombre for c in self.querys.scoped(CajaModel).all()}
        if filtro != "movimientos_caja":
            query = self.querys.scoped(GastoModel).filter(GastoModel.sede_id == sede.id, GastoModel.fecha >= desde, GastoModel.fecha <= hasta)
            if filtro in ("caja", "caja_menor", "banco"):
                query = query.filter(GastoModel.origen == filtro)
            if filtro == "sin_soporte":
                query = query.filter(GastoModel.soporte.is_(None))
            gastos = query.order_by(GastoModel.fecha.desc(), GastoModel.creado_en.desc()).limit(2000).all()
            categorias = {c.id: c.nombre for c in self.querys.scoped(CategoriaGastoModel).all()}
            bancos = {b.id: b.nombre for b in self.querys.scoped(CuentaBancariaModel).all()}
            turnos = {t.id: t.caja_id for t in self.querys.scoped(TurnoModel).filter(TurnoModel.id.in_({g.turno_id for g in gastos} or {None}))}
            anulados = self.anulados([g.id for g in gastos])
            for g in gastos:
                desde_donde = (cajas.get(turnos.get(g.turno_id)) if g.origen == "caja" else "Caja menor" if g.origen == "caja_menor"
                               else bancos.get(g.cuenta_bancaria_id))
                filas.append({"id": g.id, "clase": "gasto", "fecha": g.fecha, "registrado": g.creado_en, "concepto": g.concepto,
                              "beneficiario": g.beneficiario, "categoria": categorias.get(g.categoria_id), "categoria_id": g.categoria_id,
                              "origen": g.origen, "pagado_desde": desde_donde, "metodo": g.metodo, "valor": g.valor, "soporte": g.soporte_tipo,
                              "autorizado": False, "anulado": g.id in anulados,
                              "motivo_anulacion": anulados[g.id].motivo if g.id in anulados else None})
        if filtro in ("todos", "movimientos_caja"):
            movimientos = self.querys.scoped(MovimientoCajaModel).join(TurnoModel, TurnoModel.id == MovimientoCajaModel.turno_id).with_entities(
                MovimientoCajaModel, TurnoModel.caja_id).filter(
                TurnoModel.sede_id == sede.id, MovimientoCajaModel.tipo.in_(("ingreso", "retiro")),
                MovimientoCajaModel.creado_en >= inicio_dia(desde), MovimientoCajaModel.creado_en < inicio_dia(hasta) + timedelta(days=1)).order_by(
                MovimientoCajaModel.creado_en.desc()).limit(2000).all()
            for m, caja_id in movimientos:
                filas.append({"id": m.id, "clase": m.tipo, "fecha": m.creado_en.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).date(), "registrado": m.creado_en,
                              "concepto": m.motivo or ("Retiro de caja" if m.tipo == "retiro" else "Ingreso a caja"), "beneficiario": None,
                              "categoria": "Retiro de caja" if m.tipo == "retiro" else "Ingreso a caja", "categoria_id": None,
                              "origen": "caja", "pagado_desde": cajas.get(caja_id), "metodo": "Efectivo", "valor": abs(m.valor),
                              "soporte": None, "autorizado": m.autorizacion_id is not None, "anulado": False, "motivo_anulacion": None})
        if texto:
            filas = [f for f in filas if texto in (f["concepto"] or "").lower() or texto in (f["beneficiario"] or "").lower()]
        filas.sort(key=lambda f: (f["fecha"], f["registrado"]), reverse=True)
        return sede, filas

    def listar(self, data: dict):
        sede, filas = self.filas(data)
        return self.tools.output(200, "Gastos.", {"sede": {"id": sede.id, "nombre": sede.nombre}, "gastos": filas[:500],
                                                  "total": sum(f["valor"] for f in filas if f["clase"] == "gasto" and not f["anulado"])})

    def resumen(self, data: dict):
        """ Indicadores, gastos por categoría del mes y el panel de caja menor (boceto 18) """
        sede = self.sede_de(data.get("sede_id"))
        hoy = fecha_local()
        mes = hoy.replace(day=1)
        gastos = self.querys.scoped(GastoModel).filter(GastoModel.sede_id == sede.id, GastoModel.fecha >= mes, GastoModel.fecha <= hoy).all()
        anulados = self.anulados([g.id for g in gastos])
        validos = [g for g in gastos if g.id not in anulados]
        categorias = {c.id: c.nombre for c in self.querys.scoped(CategoriaGastoModel).all()}
        por_categoria = {}
        for g in validos:
            por_categoria[g.categoria_id] = por_categoria.get(g.categoria_id, 0) + g.valor
        retiros = self.querys.scoped(MovimientoCajaModel).join(TurnoModel, TurnoModel.id == MovimientoCajaModel.turno_id).with_entities(
            func.count(), func.coalesce(func.sum(MovimientoCajaModel.valor), 0)).filter(
            TurnoModel.sede_id == sede.id, MovimientoCajaModel.tipo == "retiro", MovimientoCajaModel.creado_en >= inicio_dia(hoy)).one()
        return self.tools.output(200, "Resumen de gastos.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "mes": mes,
            "gastos_mes": sum(g.valor for g in validos), "numero_gastos": len(validos),
            "sin_soporte": sum(1 for g in validos if not g.soporte),
            "retiros_hoy": {"cantidad": int(retiros[0]), "valor": -int(retiros[1])},
            "por_categoria": sorted([{"categoria": categorias.get(k), "valor": v} for k, v in por_categoria.items()], key=lambda x: -x["valor"]),
            "caja_menor": self.panel_caja_menor(sede.id),
            "soporte_obligatorio_desde": self.umbral_soporte(),
        })

    def panel_caja_menor(self, sede_id):
        """ Fondo asignado = gastado + saldo: el saldo es la suma de movimientos; lo gastado, lo que falta para completar el fondo """
        menor = self.caja_menor_de(sede_id)
        if not menor:
            return None
        saldo = self.saldo_caja_menor(menor.id)
        ultimo = self.querys.scoped(MovimientoCajaMenorModel).filter(MovimientoCajaMenorModel.caja_menor_id == menor.id,
                                                                     MovimientoCajaMenorModel.tipo == "reembolso").order_by(
            MovimientoCajaMenorModel.creado_en.desc()).first()
        responsable = self.db.get(UsuarioModel, menor.responsable_id) if menor.responsable_id else None
        return {"id": menor.id, "activo": menor.activo, "fondo": menor.fondo, "saldo": saldo, "gastado": menor.fondo - saldo,
                "responsable_id": menor.responsable_id, "responsable": responsable.nombre if responsable else None,
                "ultimo_reembolso": {"fecha": ultimo.creado_en, "valor": ultimo.valor} if ultimo else None}

    def exportar(self, data: dict):
        sede, filas = self.filas(data)
        titulos = ["Fecha", "Concepto", "Beneficiario", "Categoría", "Pagado desde", "Método", "Valor", "Soporte", "Estado"]
        contenido = generar_xlsx("Gastos", titulos, [[f["fecha"], f["concepto"], f["beneficiario"], f["categoria"], f["pagado_desde"], f["metodo"],
                                                      f["valor"] if f["clase"] != "ingreso" else -f["valor"],
                                                      {"pdf": "PDF", "jpg": "Foto"}.get(f["soporte"], "Sin soporte" if f["clase"] == "gasto" else ""),
                                                      "Anulado" if f["anulado"] else ""] for f in filas])
        self.querys.audit("gastos.exportar", "sede", sede.id, despues={"filas": len(filas)}, commit=True)
        return respuesta_archivo(f"gastos-{fecha_local().isoformat()}", "xlsx", contenido)

    # ---------- Categorías ----------

    def categorias(self, data: dict):
        filas = self.querys.scoped(CategoriaGastoModel).order_by(CategoriaGastoModel.activo.desc(), CategoriaGastoModel.nombre).all()
        return self.tools.output(200, "Categorías de gasto.", [{"id": c.id, "nombre": c.nombre, "activo": c.activo} for c in filas])

    def guardar_categoria(self, data: dict):
        categoria_id = como_uuid(data.get("categoria_id"))
        nombre = clean_text(data["nombre"])
        repetida = self.querys.scoped(CategoriaGastoModel).filter(func.lower(CategoriaGastoModel.nombre) == nombre.lower())
        if categoria_id:
            repetida = repetida.filter(CategoriaGastoModel.id != categoria_id)
        if repetida.first():
            raise CustomException(f"Ya existe la categoría «{nombre}».", 409)
        if categoria_id:
            categoria = self.querys.get_own(CategoriaGastoModel, categoria_id, "categoría", lock=True)
            antes = {"nombre": categoria.nombre, "activo": categoria.activo}
            categoria.nombre = nombre
            if data.get("activo") is not None:
                categoria.activo = data["activo"] is True
            categoria.actualizado_en = now()
        else:
            antes = None
            categoria = CategoriaGastoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "nombre": nombre})
            self.db.add(categoria)
        self.db.flush()
        self.querys.audit("gastos.categoria.guardar", "categoria_gasto", categoria.id, antes=antes,
                          despues={"nombre": categoria.nombre, "activo": categoria.activo}, commit=False)
        self.db.commit()
        return self.tools.output(200 if categoria_id else 201, "Categoría guardada.", {"id": categoria.id})

    # ---------- Caja menor ----------

    def guardar_caja_menor(self, data: dict):
        """ Fondo asignado a la caja menor de la sede. Subir o bajar el fondo es un movimiento "fondo" por la diferencia: así el saldo
            sigue siendo la suma de movimientos y fondo = gastado + saldo """
        sede = self.sede_de(data.get("sede_id"))
        fondo = int(data["fondo"])
        if fondo < 0:
            raise CustomException("El fondo no puede ser negativo.")
        menor = self.caja_menor_de(sede.id, lock=True)
        responsable_id = como_uuid(data.get("responsable_id"))
        if responsable_id and not self.db.query(UsuarioModel).filter(UsuarioModel.id == responsable_id).first():
            raise CustomException("El responsable no existe.")
        if not menor:
            menor = CajaMenorModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede.id, "fondo": 0})
            self.db.add(menor)
            self.db.flush()
        antes = {"fondo": menor.fondo, "activo": menor.activo}
        diferencia = fondo - menor.fondo
        if diferencia < 0 and self.saldo_caja_menor(menor.id) + diferencia < 0:
            raise CustomException("No puedes bajar el fondo por debajo de lo gastado: reembolsa la caja menor primero.", 409)
        if diferencia:
            self.db.add(MovimientoCajaMenorModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "caja_menor_id": menor.id, "tipo": "fondo",
                                                  "valor": diferencia, "motivo": f"Fondo asignado: {pesos(fondo)}", "usuario_id": self.ctx["usuario_id"]}))
        menor.fondo, menor.responsable_id, menor.actualizado_en = fondo, responsable_id, now()
        if data.get("activo") is not None:
            menor.activo = data["activo"] is True
        self.db.flush()
        self.querys.audit("gastos.caja_menor.guardar", "caja_menor", menor.id, antes=antes, despues={"fondo": fondo, "activo": menor.activo},
                          commit=False)
        self.db.commit()
        return self.tools.output(200, "Caja menor guardada.", self.panel_caja_menor(sede.id))

    def reembolsar(self, data: dict):
        """ Repone lo gastado para que la caja menor vuelva a su fondo. El dinero sale del efectivo del turno abierto o de una cuenta """
        previa = idempotencia.reservar(self.db, self.ctx, "/gasto/reembolsar", data)
        if previa:
            return previa
        sede = self.sede_de(data.get("sede_id"))
        menor = self.caja_menor_de(sede.id, lock=True)
        if not menor or not menor.activo:
            raise CustomException(f"{sede.nombre} no tiene caja menor activa.", 409)
        valor = menor.fondo - self.saldo_caja_menor(menor.id)
        if valor <= 0:
            raise CustomException("La caja menor está completa: no hay nada que reembolsar.", 409)
        movimiento = {"id": nuevo_id(), "empresa_id": self.empresa_id, "caja_menor_id": menor.id, "tipo": "reembolso", "valor": valor,
                      "usuario_id": self.ctx["usuario_id"]}
        if data["origen"] == "caja":
            turno = self.turno_propio()
            efectivo, en_caja = self.efectivo_del_turno(turno)
            if valor > en_caja:
                raise CustomException(f"En la caja debe haber {pesos(en_caja)} en efectivo: no alcanza para el reembolso de {pesos(valor)}.", 409)
            donde = self.db.get(CajaModel, turno.caja_id).nombre
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "turno_id": turno.id, "metodo_pago_id": efectivo.id,
                                             "tipo": "reembolso_caja_menor", "valor": -valor, "motivo": "Reembolso de caja menor",
                                             "usuario_id": self.ctx["usuario_id"]}))
            movimiento["turno_id"] = turno.id
        else:
            cuenta = self.banco.cuenta_bancaria(como_uuid(data.get("cuenta_bancaria_id")), lock=True)
            if not cuenta.activo:
                raise CustomException("Esa cuenta bancaria está inactiva.", 409)
            donde = cuenta.nombre
            self.banco.mover(cuenta, "reembolso_caja_menor", -valor, f"Reembolso de caja menor · {sede.nombre}", fecha_local())
            movimiento["cuenta_bancaria_id"] = cuenta.id
        movimiento["motivo"] = f"Reembolso desde {donde}"
        self.db.add(MovimientoCajaMenorModel(movimiento))
        self.db.flush()
        self.querys.audit("gastos.caja_menor.reembolsar", "caja_menor", menor.id, despues={"valor": valor, "desde": donde}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"Caja menor reembolsada: {pesos(valor)} desde {donde}.",
                                         self.panel_caja_menor(sede.id))
        self.db.commit()
        return respuesta
