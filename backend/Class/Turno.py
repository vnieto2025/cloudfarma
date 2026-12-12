from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, fecha_local, DEFAULT_TIMEZONE
from Utils.autorizacion import consumir
from Utils.parametros import parametro
from Utils.archivos import generar_xlsx, respuesta_archivo
from Querys.caja import CajaQuerys
from Models.caja_model import CajaModel
from Models.sede_model import SedeModel
from Models.turno_model import TurnoModel
from Models.arqueo_model import ArqueoModel
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.metodo_pago_model import SIN_DINERO
from Models.usuario_model import UsuarioModel
from Models.venta_model import VentaModel
from Models.gasto_model import CierreAnulacionModel
from Utils import totp


class Turno:
    """ Turnos de caja (modulos/11-07, F2-01 §1): abrir con base, ingresos y retiros, cerrar con arqueo por método.
        Todo el dinero del turno queda en movimiento_caja (solo inserción); el "debe tener" sale de ahí (RN-TUR-02) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)

    # ---------- Consultas ----------

    def actual(self, data: dict):
        """ El turno abierto del usuario y, si está en una terminal de caja, los datos para abrir uno """
        turno = self.querys.turno_abierto_de_usuario()
        caja = None
        caja_id = (self.ctx.get("terminal") or {}).get("caja_id")
        if caja_id:
            caja = self.querys.scoped(CajaModel).filter(CajaModel.id == caja_id).first()
        return self.tools.output(200, "Turno.", {
            "turno": self.resumen_de(turno) if turno else None,
            "caja": {"id": caja.id, "nombre": caja.nombre, "base_defecto": caja.base_defecto,
                     "turno_abierto_por": self.ocupada_por(caja.id)} if caja else None,
            "denominaciones": parametro(self.db, self.ctx["empresa_id"], "denominaciones", defecto=[]),
        })

    def ocupada_por(self, caja_id):
        otro = self.querys.turno_abierto_de_caja(caja_id)
        if not otro or otro.usuario_id == self.ctx["usuario_id"]:
            return None
        usuario = self.db.get(UsuarioModel, otro.usuario_id)
        return usuario.nombre if usuario else None

    def resumen(self, data: dict):
        turno = self.turno_visible(data.get("turno_id"))
        return self.tools.output(200, "Resumen del turno.", self.resumen_de(turno))

    def turno_visible(self, turno_id=None) -> TurnoModel:
        if not turno_id:
            turno = self.querys.turno_abierto_de_usuario()
            if not turno:
                raise CustomException("No tienes un turno abierto.", 404)
            return turno
        turno = self.querys.get_own(TurnoModel, turno_id, "turno")
        if turno.usuario_id != self.ctx["usuario_id"] and not self.ve_todos():
            raise CustomException("El turno no existe.", 404)
        return turno

    def resumen_de(self, turno: TurnoModel) -> dict:
        """ Desglose por método. En arqueo ciego (método con conteo manual) el cajero no ve el esperado mientras
            el turno está abierto (RN-TUR-04); quien administra turnos sí """
        dinero = self.querys.dinero_por_metodo(turno.id)
        metodos = {m.id: m for m in self.querys.metodos(solo_activos=False)}
        arqueos = {a.metodo_pago_id: a for a in self.arqueos_vigentes([turno.id]).get(turno.id, [])}
        administra = self.ctx["permisos"].get("caja.turnos") == "directo"
        filas = []
        # El crédito al cliente y el saldo a favor no son dinero de la caja: no se cuentan
        for metodo_id in sorted({*dinero.keys(), *arqueos.keys(), *[m.id for m in metodos.values() if m.activo and m.tipo not in SIN_DINERO]} - {None},
                                key=lambda i: (metodos[i].orden, metodos[i].nombre)):
            metodo, tipos = metodos[metodo_id], dinero.get(metodo_id, {})
            esperado = sum(t["valor"] for t in tipos.values())
            ocultar = turno.estado != "cerrado" and metodo.conteo_manual and not administra
            arqueo = arqueos.get(metodo_id)
            filas.append({
                "metodo_pago_id": metodo_id, "nombre": metodo.nombre, "tipo": metodo.tipo, "ciego": metodo.conteo_manual,
                "esperado": None if ocultar else esperado,
                "ventas": None if ocultar else tipos.get("venta", {}).get("valor", 0),
                "numero_ventas": tipos.get("venta", {}).get("cantidad", 0),
                "base": tipos.get("base", {}).get("valor", 0) if not ocultar else None,
                "ingresos": None if ocultar else tipos.get("ingreso", {}).get("valor", 0),
                "retiros": None if ocultar else -tipos.get("retiro", {}).get("valor", 0),
                "devoluciones": None if ocultar else -tipos.get("devolucion", {}).get("valor", 0),
                "abonos": None if ocultar else tipos.get("abono", {}).get("valor", 0),
                # Gastos pagados con la caja y reembolsos de caja menor (RN-GAS-01): bajan lo que debe haber
                "gastos": None if ocultar else -sum(tipos.get(t, {}).get("valor", 0) for t in ("gasto", "anulacion_gasto", "reembolso_caja_menor")),
                "contado": arqueo.contado if arqueo else None, "diferencia": arqueo.diferencia if arqueo else None,
                "billetes": arqueo.billetes if arqueo else None,
            })
        caja = self.db.get(CajaModel, turno.caja_id)
        sede = self.db.get(SedeModel, turno.sede_id)
        usuario = self.db.get(UsuarioModel, turno.usuario_id)
        ventas = self.querys.scoped(VentaModel).filter(VentaModel.turno_id == turno.id, VentaModel.estado != "descartada",
                                                       VentaModel.finalizada_en.isnot(None))
        return {
            "id": turno.id, "estado": turno.estado, "caja": caja.nombre, "caja_id": caja.id, "sede": sede.nombre,
            "cajero": usuario.nombre if usuario else None, "base": turno.base, "abierto_en": turno.abierto_en, "cerrado_en": turno.cerrado_en,
            "nota": turno.nota, "metodos": filas, "numero_ventas": ventas.count(), "anulaciones": self.anulaciones_de(turno.id),
            "total_ventas": int(ventas.with_entities(func.coalesce(func.sum(VentaModel.total), 0)).scalar()),
        }

    def arqueos_vigentes(self, turno_ids: list) -> dict:
        """ {turno_id: [arqueo]} del cierre vigente: los arqueos de un cierre anulado quedan en el historial (RN-TUR-06) """
        if not turno_ids:
            return {}
        anulados = dict(self.querys.scoped(CierreAnulacionModel).with_entities(
            CierreAnulacionModel.turno_id, func.max(CierreAnulacionModel.creado_en)).filter(
            CierreAnulacionModel.turno_id.in_(turno_ids)).group_by(CierreAnulacionModel.turno_id).all())
        resultado = {}
        for a in self.querys.scoped(ArqueoModel).filter(ArqueoModel.turno_id.in_(turno_ids)).all():
            if a.turno_id in anulados and a.creado_en <= anulados[a.turno_id]:
                continue
            resultado.setdefault(a.turno_id, []).append(a)
        return resultado

    def anulaciones_de(self, turno_id) -> list:
        filas = self.querys.scoped(CierreAnulacionModel).filter(CierreAnulacionModel.turno_id == turno_id).order_by(
            CierreAnulacionModel.creado_en).all()
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({f.usuario_id for f in filas} or {None}))}
        return [{"id": f.id, "anulado_en": f.creado_en, "por": usuarios.get(f.usuario_id), "motivo": f.motivo, "cerrado_en": f.cerrado_en,
                 "arqueo": f.arqueo} for f in filas]

    # ---------- Abrir ----------

    def abrir(self, data: dict):
        caja = self.querys.caja_de_terminal()
        if self.querys.turno_abierto_de_usuario():
            raise CustomException("Ya tienes un turno abierto: ciérralo antes de abrir otro.", 409)
        ocupada = self.querys.turno_abierto_de_caja(caja.id)
        if ocupada:
            usuario = self.db.get(UsuarioModel, ocupada.usuario_id)
            raise CustomException(f"{caja.nombre} tiene un turno abierto de {usuario.nombre if usuario else 'otro usuario'}.", 409)
        base = int(data["base"])
        turno_id = nuevo_id()
        autorizacion_id = None
        if base != caja.base_defecto:
            # Base distinta de la configurada en la caja (F2-01 §1, caja.editar_base)
            autorizacion_id = consumir(self.db, self.ctx, "caja.editar_base", "turno", None)
        efectivo = self.querys.efectivo()
        turno = TurnoModel({"id": turno_id, "empresa_id": self.ctx["empresa_id"], "sede_id": caja.sede_id, "caja_id": caja.id,
                            "terminal_id": self.ctx["terminal"]["id"], "usuario_id": self.ctx["usuario_id"], "base": base,
                            "nota": clean_text(data.get("nota"))})
        self.db.add(turno)
        try:
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            raise CustomException("Otra sesión acaba de abrir un turno en esta caja o con tu usuario. Recarga la pantalla.", 409)
        if base:
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id,
                                             "metodo_pago_id": efectivo.id, "tipo": "base", "valor": base, "motivo": "Base del turno",
                                             "autorizacion_id": autorizacion_id, "usuario_id": self.ctx["usuario_id"]}))
        self.querys.audit("caja.turno.abrir", "turno", turno.id, despues={"caja": caja.nombre, "base": base,
                                                                            "billetes": data.get("billetes")},
                          autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        return self.tools.output(201, f"Turno abierto en {caja.nombre}.", self.resumen_de(turno))

    # ---------- Movimientos de efectivo ----------

    def movimiento(self, data: dict):
        self.querys.caja_de_terminal()
        turno = self.querys.turno_abierto_de_usuario(lock=True)
        if not turno:
            raise CustomException("No tienes un turno abierto.", 409)
        tipo = data["tipo"]
        motivo = clean_text(data.get("motivo"))
        if not motivo or len(motivo) < 3:
            raise CustomException("Escribe el motivo.")
        autorizacion_id = None
        efectivo = self.querys.efectivo()
        if tipo == "apertura_cajon":
            autorizacion_id = consumir(self.db, self.ctx, "caja.abrir_cajon", "turno", turno.id)
            valor, metodo_id = 0, None
        else:
            valor = int(data.get("valor") or 0)
            if valor <= 0:
                raise CustomException("El valor debe ser mayor que cero.")
            metodo_id = efectivo.id
            if tipo == "retiro":
                en_caja = sum(t["valor"] for t in self.querys.dinero_por_metodo(turno.id).get(efectivo.id, {}).values())
                if valor > en_caja:
                    raise CustomException("No puedes retirar más efectivo del que debe haber en la caja.")
                valor = -valor
        mov = MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id, "metodo_pago_id": metodo_id,
                                   "tipo": tipo, "valor": valor, "motivo": motivo, "autorizacion_id": autorizacion_id,
                                   "usuario_id": self.ctx["usuario_id"]})
        self.db.add(mov)
        self.db.flush()
        self.querys.audit(f"caja.turno.{tipo}", "turno", turno.id, motivo=motivo, despues={"valor": valor},
                          autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        mensajes = {"ingreso": "Ingreso registrado.", "retiro": "Retiro registrado.", "apertura_cajon": "Cajón abierto."}
        return self.tools.output(201, mensajes[tipo], {"id": mov.id, "abrir_cajon": True})

    # ---------- Cerrar (arqueo) ----------

    def cerrar(self, data: dict):
        if data.get("turno_id"):
            turno = self.turno_visible(data["turno_id"])
            turno = self.querys.get_own(TurnoModel, turno.id, "turno", lock=True)
        else:
            turno = self.querys.turno_abierto_de_usuario(lock=True)
            if not turno:
                raise CustomException("No tienes un turno abierto.", 409)
        if turno.estado == "cerrado":
            raise CustomException("El turno ya está cerrado.", 409)
        # Un turno "por cerrar" (cierre anulado) ya no vende: las ventas abiertas de la caja son del turno siguiente
        abiertas = self.querys.ventas_abiertas(turno.caja_id) if turno.estado == "abierto" else []
        if abiertas:
            raise CustomException(f"Hay {len(abiertas)} venta{'s' if len(abiertas) != 1 else ''} abierta{'s' if len(abiertas) != 1 else ''} "
                                  "en la caja: retómalas o descártalas antes de cerrar.", 409,
                                  {"codigo": "ventas_abiertas", "ventas": [{"id": v.id, "estado": v.estado, "nombre": v.nombre_espera} for v in abiertas]})

        dinero = self.querys.dinero_por_metodo(turno.id)
        metodos = {m.id: m for m in self.querys.metodos(solo_activos=False)}
        contados = {como_uuid(c.get("metodo_pago_id")): c for c in data.get("conteos") or []}
        if None in contados or any(m not in metodos for m in contados):
            raise CustomException("Hay un método de pago que no existe en el conteo.")
        umbral = int((parametro(self.db, self.ctx["empresa_id"], "arqueo_umbral_diferencia") or {}).get("valor", 0))
        filas, sobre_umbral = [], False
        for metodo_id in {*{k for k in dinero if k}, *contados, *[m.id for m in metodos.values() if m.activo and m.tipo not in SIN_DINERO]}:
            metodo = metodos[metodo_id]
            esperado = sum(t["valor"] for t in dinero.get(metodo_id, {}).values())
            conteo = contados.get(metodo_id)
            if conteo is None or conteo.get("contado") in (None, ""):
                if esperado != 0:
                    raise CustomException(f"Falta el conteo de {metodo.nombre}.")
                continue
            contado = int(conteo["contado"])
            billetes = conteo.get("billetes") or None
            if billetes:
                suma = sum(int(d) * int(n) for d, n in billetes.items())
                if suma != contado:
                    raise CustomException(f"El conteo de billetes de {metodo.nombre} suma ${suma:,}".replace(",", ".") + ", no el valor contado.")
            diferencia = contado - esperado
            sobre_umbral = sobre_umbral or abs(diferencia) > umbral
            filas.append((metodo, esperado, contado, diferencia, billetes))

        nota = clean_text(data.get("nota"))
        autorizacion_id = None
        if sobre_umbral:
            # Diferencias por encima del umbral: motivo y supervisor (F2-01 §1 cierre, paso 3)
            if not nota or len(nota) < 3:
                raise CustomException("Hay diferencias en el arqueo: escribe la explicación en la nota.", 400, {"codigo": "nota_requerida"})
            autorizacion_id = consumir(self.db, self.ctx, "caja.diferencia_arqueo", "turno", turno.id)
        for metodo, esperado, contado, diferencia, billetes in filas:
            self.db.add(ArqueoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id, "metodo_pago_id": metodo.id,
                                     "esperado": esperado, "contado": contado, "diferencia": diferencia, "ciego": metodo.conteo_manual,
                                     "billetes": billetes, "autorizacion_id": autorizacion_id}))
        turno.estado, turno.cerrado_en, turno.cerrado_por = "cerrado", now(), self.ctx["usuario_id"]

        if nota:
            turno.nota = nota
        self.db.flush()
        self.querys.audit("caja.turno.cerrar", "turno", turno.id, motivo=nota, despues={
            "arqueo": [{"metodo": m.nombre, "esperado": e, "contado": c, "diferencia": d} for m, e, c, d, _ in filas]},
            autorizacion_id=autorizacion_id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Turno cerrado.", self.resumen_de(turno))

    def anular_cierre(self, data: dict):
        """ RN-TUR-06: un cierre no se edita; el administrador lo anula con motivo y doble factor. El turno vuelve a
            "por cerrar" (no vende: solo se vuelve a contar) y el cierre anulado queda en el historial """
        turno = self.querys.get_own(TurnoModel, data["turno_id"], "turno", lock=True)
        if turno.estado != "cerrado":
            raise CustomException("Solo se anula el cierre de un turno cerrado.", 409)
        motivo = clean_text(data.get("motivo"))
        if not motivo or len(motivo) < 5:
            raise CustomException("Escribe el motivo de la anulación.")
        totp.exigir_codigo(self.db, self.ctx["usuario_id"], data.get("codigo"), "anular un cierre")
        metodos = {m.id: m.nombre for m in self.querys.metodos(solo_activos=False)}
        copia = [{"metodo": metodos.get(a.metodo_pago_id), "esperado": a.esperado, "contado": a.contado, "diferencia": a.diferencia}
                 for a in self.arqueos_vigentes([turno.id]).get(turno.id, [])]
        anulacion = CierreAnulacionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id, "motivo": motivo,
                                          "cerrado_en": turno.cerrado_en, "cerrado_por": turno.cerrado_por, "arqueo": copia,
                                          "usuario_id": self.ctx["usuario_id"]})
        self.db.add(anulacion)
        turno.estado, turno.cerrado_en, turno.cerrado_por = "por_cerrar", None, None
        self.db.flush()
        self.querys.audit("caja.turno.anular_cierre", "turno", turno.id, motivo=motivo, antes={"arqueo": copia}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Cierre anulado: el turno queda por cerrar.", self.resumen_de(turno))

    # ---------- Módulo Turnos y arqueos (11-07, boceto 17) ----------

    def ve_todos(self) -> bool:
        """ Quien administra turnos o ve reportes ve los de todos; el cajero, solo los suyos """
        permisos = self.ctx["permisos"]
        return permisos.get("caja.turnos") == "directo" or permisos.get("reportes.ver") == "directo"

    def sede_de(self, data: dict):
        sedes = self.ctx.get("sedes") or []
        sede_id = como_uuid(data.get("sede_id")) or (sedes[0]["id"] if sedes else None)
        if not sede_id or not any(str(x["id"]) == str(sede_id) for x in sedes):
            raise CustomException("No tienes acceso a esa sede.", 403)
        return self.db.get(SedeModel, sede_id)

    @staticmethod
    def franja(fecha) -> str:
        hora = fecha.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).hour
        return "Mañana" if hora < 12 else "Tarde" if hora < 18 else "Noche"

    def filas_turnos(self, turnos: list) -> list:
        """ Base, ventas, efectivo esperado y contado, y diferencia total de cada turno (consultas agrupadas) """
        if not turnos:
            return []
        ids = [t.id for t in turnos]
        efectivo = self.querys.efectivo()
        metodos = {m.id: m for m in self.querys.metodos(solo_activos=False)}
        dinero = {}
        for turno_id, metodo_id, valor in self.querys.scoped(MovimientoCajaModel).with_entities(
                MovimientoCajaModel.turno_id, MovimientoCajaModel.metodo_pago_id, func.sum(MovimientoCajaModel.valor)).filter(
                MovimientoCajaModel.turno_id.in_(ids)).group_by(MovimientoCajaModel.turno_id, MovimientoCajaModel.metodo_pago_id).all():
            dinero[(turno_id, metodo_id)] = int(valor or 0)
        ventas = dict(self.querys.scoped(VentaModel).with_entities(VentaModel.turno_id, func.coalesce(func.sum(VentaModel.total), 0)).filter(
            VentaModel.turno_id.in_(ids), VentaModel.finalizada_en.isnot(None)).group_by(VentaModel.turno_id).all())
        arqueos = self.arqueos_vigentes(ids)
        cajas = {c.id: c.nombre for c in self.querys.scoped(CajaModel).all()}
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({t.usuario_id for t in turnos})).all()}
        administra = self.ctx["permisos"].get("caja.turnos") == "directo"
        filas = []
        for t in turnos:
            del_turno = arqueos.get(t.id, [])
            arqueo_efectivo = next((a for a in del_turno if a.metodo_pago_id == efectivo.id), None)
            oculto = t.estado != "cerrado" and efectivo.conteo_manual and not administra
            filas.append({
                "id": t.id, "estado": t.estado, "abierto_en": t.abierto_en, "cerrado_en": t.cerrado_en, "franja": self.franja(t.abierto_en),
                "caja": cajas.get(t.caja_id), "caja_id": t.caja_id, "cajero": usuarios.get(t.usuario_id), "base": t.base,
                "ventas": int(ventas.get(t.id, 0)),
                "efectivo_esperado": None if oculto else (arqueo_efectivo.esperado if arqueo_efectivo else dinero.get((t.id, efectivo.id), 0)),
                "efectivo_contado": arqueo_efectivo.contado if arqueo_efectivo else None,
                "diferencia": sum(a.diferencia for a in del_turno) if t.estado == "cerrado" else None,
                "ciego": any(a.ciego for a in del_turno) or (t.estado == "abierto" and efectivo.conteo_manual),
                "metodos_con_diferencia": [metodos[a.metodo_pago_id].nombre for a in del_turno if a.diferencia],
            })
        return filas

    def consulta_turnos(self, data: dict, sede):
        query = self.querys.scoped(TurnoModel).filter(TurnoModel.sede_id == sede.id)
        if not self.ve_todos():
            query = query.filter(TurnoModel.usuario_id == self.ctx["usuario_id"])
        if data.get("estado"):
            query = query.filter(TurnoModel.estado == data["estado"])
        if data.get("caja_id"):
            query = query.filter(TurnoModel.caja_id == como_uuid(data["caja_id"]))
        if data.get("desde"):
            query = query.filter(TurnoModel.abierto_en >= inicio_dia(data["desde"]))
        if data.get("hasta"):
            query = query.filter(TurnoModel.abierto_en < inicio_dia(data["hasta"]) + timedelta(days=1))
        return query.order_by(TurnoModel.abierto_en.desc())

    def listar(self, data: dict):
        sede = self.sede_de(data)
        turnos = self.consulta_turnos(data, sede).limit(int(data.get("limite") or 100)).all()
        filas = self.filas_turnos(turnos)
        if data.get("solo_diferencia"):
            filas = [f for f in filas if f["diferencia"]]
        return self.tools.output(200, "Turnos.", {"sede": {"id": sede.id, "nombre": sede.nombre}, "turnos": filas, "todos": self.ve_todos()})

    def indicadores(self, data: dict):
        """ Cajas abiertas, efectivo esperado ahora, descuadre del mes y faltantes repetidos (boceto 17) """
        sede = self.sede_de(data)
        cajas = self.querys.scoped(CajaModel).filter(CajaModel.sede_id == sede.id, CajaModel.activo.is_(True)).all()
        abiertos = self.consulta_turnos({"estado": "abierto"}, sede).all()
        filas_abiertos = self.filas_turnos(abiertos)
        esperados = [f["efectivo_esperado"] for f in filas_abiertos]
        hoy = fecha_local()
        mes = self.consulta_turnos({"estado": "cerrado", "desde": str(hoy.replace(day=1))}, sede).all()
        filas_mes = self.filas_turnos(mes)
        con_diferencia = [f for f in filas_mes if f["diferencia"]]
        # Faltantes seguidos por caja y franja (de lo más reciente hacia atrás)
        cerrados = self.filas_turnos(self.consulta_turnos({"estado": "cerrado"}, sede).limit(200).all())
        rachas = {}
        for f in cerrados:
            clave = (f["caja"], f["franja"])
            racha = rachas.setdefault(clave, {"seguidos": 0, "cortada": False})
            if racha["cortada"]:
                continue
            if (f["diferencia"] or 0) < 0:
                racha["seguidos"] += 1
            else:
                racha["cortada"] = True
        peor = max(rachas.items(), key=lambda x: x[1]["seguidos"], default=None)
        return self.tools.output(200, "Indicadores de turnos.", {
            "cajas_abiertas": len(abiertos), "cajas": len(cajas),
            "abiertas_detalle": [f"{f['caja']}: {(f['cajero'] or '').split(' ')[0]}" for f in filas_abiertos],
            "efectivo_esperado": None if any(e is None for e in esperados) else sum(esperados),
            "descuadre_mes": sum(f["diferencia"] for f in filas_mes), "cierres_mes": len(filas_mes), "cierres_con_diferencia": len(con_diferencia),
            "repetidos": {"caja": peor[0][0], "franja": peor[0][1], "seguidos": peor[1]["seguidos"]} if peor and peor[1]["seguidos"] >= 2 else None,
        })

    def ventas(self, data: dict):
        """ Ventas del turno (botón "Ver ventas del turno") """
        from Models.documento_venta_model import DocumentoVentaModel
        from Models.pago_model import PagoModel
        from Models.metodo_pago_model import MetodoPagoModel
        from Utils.facturacion import NOMBRES, numero_visible
        turno = self.turno_visible(data["turno_id"])
        ventas = self.querys.scoped(VentaModel).filter(VentaModel.turno_id == turno.id, VentaModel.finalizada_en.isnot(None)).order_by(
            VentaModel.finalizada_en).all()
        ids = [v.id for v in ventas] or [None]
        documentos = {d.venta_id: d for d in self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.venta_id.in_(ids),
                                                                                             DocumentoVentaModel.documento_origen_id.is_(None)).all()}
        pagos = {}
        for p, m in self.querys.scoped(PagoModel).join(MetodoPagoModel, MetodoPagoModel.id == PagoModel.metodo_pago_id).with_entities(
                PagoModel, MetodoPagoModel).filter(PagoModel.venta_id.in_(ids)).all():
            pagos.setdefault(p.venta_id, []).append(m.nombre)
        return self.tools.output(200, "Ventas del turno.", [{
            "id": v.id, "hora": v.finalizada_en, "estado": v.estado, "total": v.total,
            "documento": f"{NOMBRES.get(documentos[v.id].tipo, '')} {numero_visible(documentos[v.id]) or ''}".strip() if v.id in documentos else None,
            "metodos": sorted(set(pagos.get(v.id, []))),
        } for v in ventas])

    def exportar(self, data: dict):
        sede = self.sede_de(data)
        filas = self.filas_turnos(self.consulta_turnos(data, sede).limit(5000).all())
        titulos = ["Apertura", "Franja", "Cierre", "Caja", "Cajero", "Estado", "Base", "Ventas", "Efectivo esperado", "Efectivo contado", "Diferencia"]
        local = lambda f: f.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).replace(tzinfo=None) if f else None  # noqa: E731
        contenido = generar_xlsx("Turnos", titulos, [[local(f["abierto_en"]), f["franja"], local(f["cerrado_en"]), f["caja"], f["cajero"],
                                                      f["estado"], f["base"], f["ventas"], f["efectivo_esperado"], f["efectivo_contado"],
                                                      f["diferencia"]] for f in filas])
        self.querys.audit("caja.turnos.exportar", "sede", sede.id, despues={"filas": len(filas)}, commit=True)
        return respuesta_archivo(f"turnos-{fecha_local().isoformat()}", "xlsx", contenido)


def inicio_dia(texto):
    """ 00:00 de la fecha en hora de Colombia """
    dia = date.fromisoformat(str(texto))
    return datetime.combine(dia, time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
