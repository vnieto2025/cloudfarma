from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now
from Utils.autorizacion import consumir
from Utils.parametros import parametro
from Querys.caja import CajaQuerys
from Models.caja_model import CajaModel
from Models.sede_model import SedeModel
from Models.turno_model import TurnoModel
from Models.arqueo_model import ArqueoModel
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.usuario_model import UsuarioModel
from Models.venta_model import VentaModel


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
        if turno.usuario_id != self.ctx["usuario_id"] and self.ctx["permisos"].get("caja.turnos") != "directo":
            raise CustomException("El turno no existe.", 404)
        return turno

    def resumen_de(self, turno: TurnoModel) -> dict:
        """ Desglose por método. En arqueo ciego (método con conteo manual) el cajero no ve el esperado mientras
            el turno está abierto (RN-TUR-04); quien administra turnos sí """
        dinero = self.querys.dinero_por_metodo(turno.id)
        metodos = {m.id: m for m in self.querys.metodos(solo_activos=False)}
        arqueos = {a.metodo_pago_id: a for a in self.querys.scoped(ArqueoModel).filter(ArqueoModel.turno_id == turno.id).all()}
        administra = self.ctx["permisos"].get("caja.turnos") == "directo"
        filas = []
        for metodo_id in sorted({*dinero.keys(), *arqueos.keys(), *[m.id for m in metodos.values() if m.activo]} - {None},
                                key=lambda i: (metodos[i].orden, metodos[i].nombre)):
            metodo, tipos = metodos[metodo_id], dinero.get(metodo_id, {})
            esperado = sum(t["valor"] for t in tipos.values())
            ocultar = turno.estado == "abierto" and metodo.conteo_manual and not administra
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
            "nota": turno.nota, "metodos": filas, "numero_ventas": ventas.count(),
            "total_ventas": int(ventas.with_entities(func.coalesce(func.sum(VentaModel.total), 0)).scalar()),
        }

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
        if turno.estado != "abierto":
            raise CustomException("El turno ya está cerrado.", 409)
        abiertas = self.querys.ventas_abiertas(turno.caja_id)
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
        for metodo_id in {*{k for k in dinero if k}, *contados, *[m.id for m in metodos.values() if m.activo]}:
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
