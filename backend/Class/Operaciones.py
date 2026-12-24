"""
Operaciones de inventario de la fase 1 (F1-04 §9): ajustes y mermas, traslados, conteos y kardex.
Todas las escrituras pasan por el servicio único, exigen Idempotency-Key y quedan en la auditoría.
"""
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, DEFAULT_TIMEZONE, normalize_text
from Utils.inventario import ServicioInventario, formato
from Utils.autorizacion import consumir
from Utils.visibilidad import filtrar
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils import idempotencia
from Querys.base import Querys
from Models.ajuste_model import AjusteModel
from Models.traslado_model import TrasladoModel
from Models.conteo_model import ConteoModel
from Models.conteo_linea_model import ConteoLineaModel
from Models.lote_model import LoteModel
from Models.ubicacion_model import UbicacionModel
from Models.movimiento_inventario_model import MovimientoInventarioModel
from Class.Ubicacion import Ubicacion

MOTIVOS_POSITIVOS = {"error_conteo": "Error de conteo", "encontrado": "Encontrado", "correccion": "Corrección"}
MOTIVOS_NEGATIVOS = {"error_conteo": "Error de conteo", "correccion": "Corrección"}
MOTIVOS_MERMA = {"vencido": "Vencido", "averiado": "Averiado", "roto": "Roto", "robo": "Robo", "devolucion_no_apta": "Devolución no apta",
                 "otro": "Otro"}
CON_OBSERVACION = {"otro", "robo"}
MAX_KARDEX = 2000


def inicio_dia(texto):
    return datetime.combine(date.fromisoformat(texto), time(0, 0), tzinfo=ZoneInfo(DEFAULT_TIMEZONE))


class Operaciones:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.servicio = ServicioInventario(db, ctx)

    # ---------- Ajustes y mermas (§9.2) ----------

    def ajuste(self, data: dict):
        return self.registrar(data, "ajuste")

    def merma(self, data: dict):
        return self.registrar(data, "merma")

    def registrar(self, data: dict, tipo: str):
        ruta = f"/inventario/{tipo}"
        guardada = idempotencia.reservar(self.db, self.ctx, ruta, data)
        if guardada:
            return guardada
        permiso = "inventario.ajustar" if tipo == "ajuste" else "inventario.merma"
        autorizacion_id = consumir(self.db, self.ctx, permiso, tipo)
        motivo = data["motivo_codigo"]
        catalogo = MOTIVOS_MERMA if tipo == "merma" else {**MOTIVOS_POSITIVOS, **MOTIVOS_NEGATIVOS}
        if motivo not in catalogo:
            raise CustomException("El motivo no es válido.")
        observacion = clean_text(data.get("observacion"))
        if motivo in CON_OBSERVACION and (not observacion or len(observacion) < 5):
            raise CustomException(f"Con el motivo «{catalogo[motivo]}» la observación es obligatoria.")
        sede = Ubicacion(self.db, self.ctx).sede(data)
        lineas = data.get("lineas") or []
        if not lineas:
            raise CustomException("Agrega al menos una línea.")
        ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id, "tipo": tipo, "motivo_codigo": motivo,
                              "observacion": observacion, "autorizacion_id": autorizacion_id, "usuario_id": self.ctx["usuario_id"]})
        self.db.add(ajuste)
        self.db.flush()
        texto_motivo = f"{catalogo[motivo]}{': ' + observacion if observacion else ''}"
        costo_perdido, resumen = 0, []
        for posicion, linea in enumerate(lineas, start=1):
            producto = self.servicio.producto(como_uuid(linea.get("producto_id")))
            ubicacion = self.servicio.ubicacion(como_uuid(linea.get("ubicacion_id")))
            if ubicacion.sede_id != sede.id:
                raise CustomException(f"Línea {posicion}: la ubicación es de otra sede.")
            unidades, _ = self.servicio.a_unidades(producto, como_uuid(linea.get("presentacion_id")), linea.get("cantidad"),
                                                   linea.get("cajas"), linea.get("sueltas"))
            if unidades <= 0:
                raise CustomException(f"Línea {posicion}: la cantidad debe ser mayor que cero.")
            entra = tipo == "ajuste" and linea.get("sentido") == "+"
            if entra:
                if motivo not in MOTIVOS_POSITIVOS:
                    raise CustomException("Ese motivo no aplica para un ajuste positivo.")
                if linea.get("lote_id"):
                    lote = self.querys.get_own(LoteModel, linea["lote_id"], "lote")
                else:
                    vence = date.fromisoformat(linea["vence_en"]) if linea.get("vence_en") else None
                    lote = self.servicio.lote(producto, linea.get("lote"), vence)
                self.servicio.registrar_entrada(producto, lote, ubicacion, unidades, "ajuste_positivo", "ajuste", ajuste.id, motivo=texto_motivo)
            else:
                if tipo == "ajuste" and motivo not in MOTIVOS_NEGATIVOS:
                    raise CustomException("Ese motivo no aplica para un ajuste negativo.")
                lote = self.querys.get_own(LoteModel, linea.get("lote_id"), "lote")
                movimiento = self.servicio.salida_de(producto, lote, ubicacion, unidades, "merma" if tipo == "merma" else "ajuste_negativo",
                                                     "ajuste", ajuste.id, texto_motivo)
                # La merma registra el costo perdido: unidades × costo promedio
                costo_perdido += round(unidades * (movimiento.costo_unitario_milesimas or 0) / 1000)
            resumen.append({"producto": producto.nombre, "lote": lote.numero, "ubicacion": ubicacion.codigo, "unidades": unidades if entra else -unidades})
        self.querys.audit(f"inventario.{tipo}.crear", "ajuste", ajuste.id, motivo=texto_motivo, despues={"lineas": resumen},
                          autorizacion_id=autorizacion_id, commit=False)
        datos = {"ajuste_id": ajuste.id, "costo_perdido": costo_perdido if tipo == "merma" else None}
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Merma registrada." if tipo == "merma" else "Ajuste registrado.",
                                         filtrar(self.ctx, datos))
        self.db.commit()
        return respuesta

    def motivos(self, data: dict):
        return self.tools.output(200, "Motivos.", {"positivos": MOTIVOS_POSITIVOS, "negativos": MOTIVOS_NEGATIVOS, "merma": MOTIVOS_MERMA,
                                                   "con_observacion": sorted(CON_OBSERVACION)})

    # ---------- Traslados (§9.3) ----------

    def traslado(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/inventario/traslado", data)
        if guardada:
            return guardada
        origen = self.servicio.ubicacion(como_uuid(data["origen_id"]))
        destino = self.servicio.ubicacion(como_uuid(data["destino_id"]))
        if origen.id == destino.id:
            raise CustomException("El origen y el destino son la misma ubicación.")
        if not any(s["id"] == origen.sede_id for s in self.ctx["sedes"]):
            raise CustomException("Solo puedes enviar desde una sede tuya.", 403)
        entre_sedes = origen.sede_id != destino.sede_id
        motivo = clean_text(data.get("motivo")) or ("Traslado entre sedes" if entre_sedes else "Traslado interno")
        traslado = TrasladoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "origen_ubicacion_id": origen.id,
                                  "destino_ubicacion_id": destino.id, "estado": "en_transito" if entre_sedes else "recibido", "motivo": motivo,
                                  "enviado_por": self.ctx["usuario_id"], "recibido_por": None if entre_sedes else self.ctx["usuario_id"],
                                  "recibido_en": None if entre_sedes else now()})
        self.db.add(traslado)
        self.db.flush()
        lineas = data.get("lineas") or []
        if not lineas:
            raise CustomException("Agrega al menos un lote.")
        resumen = []
        for linea in lineas:
            lote = self.querys.get_own(LoteModel, linea["lote_id"], "lote")
            producto = self.servicio.producto(lote.producto_id)
            unidades, _ = self.servicio.a_unidades(producto, como_uuid(linea.get("presentacion_id")), linea.get("cantidad"),
                                                   linea.get("cajas"), linea.get("sueltas"))
            if unidades <= 0:
                raise CustomException("La cantidad debe ser mayor que cero.")
            # Entre sedes se valida el destino al enviar: no tiene sentido despachar algo que no podrá entrar
            self.servicio.validar_destino(producto, destino)
            self.servicio.trasladar(producto, lote, origen, destino, unidades, traslado.id, motivo, en_transito=entre_sedes)
            resumen.append({"producto": producto.nombre, "lote": lote.numero, "unidades": unidades})
        self.querys.audit("inventario.traslado.crear", "traslado", traslado.id, motivo=motivo,
                          despues={"origen": origen.codigo, "destino": destino.codigo, "lineas": resumen, "estado": traslado.estado}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Traslado enviado: queda en tránsito hasta que lo reciban." if entre_sedes
                                         else "Traslado registrado.", {"traslado_id": traslado.id, "estado": traslado.estado})
        self.db.commit()
        return respuesta

    def lineas_traslado(self, traslado_id):
        return self.querys.scoped(MovimientoInventarioModel).filter(MovimientoInventarioModel.documento_tipo == "traslado",
                                                                    MovimientoInventarioModel.documento_id == traslado_id,
                                                                    MovimientoInventarioModel.tipo == "traslado_salida").all()

    def recibir(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/inventario/traslado_recibir", data)
        if guardada:
            return guardada
        traslado = self.querys.get_own(TrasladoModel, data["traslado_id"], "traslado", lock=True)
        if traslado.estado != "en_transito":
            raise CustomException("El traslado no está en tránsito.")
        destino = self.servicio.ubicacion(traslado.destino_ubicacion_id)
        if not any(s["id"] == destino.sede_id for s in self.ctx["sedes"]):
            raise CustomException("Lo recibe alguien de la sede de destino.", 403)
        for salida in self.lineas_traslado(traslado.id):
            producto = self.servicio.producto(salida.producto_id)
            lote = self.db.get(LoteModel, salida.lote_id)
            # Mismo lote y vencimiento; el costo viaja con la mercancía
            self.servicio.registrar_entrada(producto, lote, destino, -salida.unidades, "traslado_entrada", "traslado", traslado.id,
                                            motivo=traslado.motivo, costo_milesimas=salida.costo_unitario_milesimas)
        traslado.estado, traslado.recibido_por, traslado.recibido_en = "recibido", self.ctx["usuario_id"], now()
        self.querys.audit("inventario.traslado.recibir", "traslado", traslado.id, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 200, "Traslado recibido.", {"traslado_id": traslado.id})
        self.db.commit()
        return respuesta

    def anular(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/inventario/traslado_anular", data)
        if guardada:
            return guardada
        traslado = self.querys.get_own(TrasladoModel, data["traslado_id"], "traslado", lock=True)
        if traslado.estado != "en_transito":
            raise CustomException("Solo se anula un traslado que sigue en tránsito.")
        motivo = clean_text(data["motivo"])
        origen = self.servicio.ubicacion(traslado.origen_ubicacion_id)
        for salida in self.lineas_traslado(traslado.id):
            producto = self.servicio.producto(salida.producto_id)
            lote = self.db.get(LoteModel, salida.lote_id)
            self.servicio.registrar_entrada(producto, lote, origen, -salida.unidades, "anulacion", "traslado", traslado.id,
                                            motivo=f"Traslado anulado: {motivo}", costo_milesimas=salida.costo_unitario_milesimas, origen_id=salida.id)
        traslado.estado = "anulado"
        self.querys.audit("inventario.traslado.anular", "traslado", traslado.id, motivo=motivo, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 200, "Traslado anulado: las unidades volvieron al origen.", {"traslado_id": traslado.id})
        self.db.commit()
        return respuesta

    def traslados(self, data: dict):
        filas = self.db.execute(text("""
            SELECT t.id, t.estado, t.motivo, t.enviado_en, t.recibido_en, uo.nombre, uo.codigo, so.nombre, ud.nombre, ud.codigo, sd.nombre,
                   sd.id, so.id, ue.nombre
            FROM traslado t JOIN ubicacion uo ON uo.id = t.origen_ubicacion_id JOIN sede so ON so.id = uo.sede_id
            JOIN ubicacion ud ON ud.id = t.destino_ubicacion_id JOIN sede sd ON sd.id = ud.sede_id
            JOIN usuario ue ON ue.id = t.enviado_por
            WHERE t.estado = 'en_transito' OR t.enviado_en > now() - interval '30 days'
            ORDER BY (t.estado = 'en_transito') DESC, t.enviado_en DESC LIMIT 100""")).all()
        mis_sedes = {s["id"] for s in self.ctx["sedes"]}
        resultado = []
        for f in filas:
            if f[11] not in mis_sedes and f[12] not in mis_sedes and not self.ctx["permisos"].get("ver.otras_sedes"):
                continue
            lineas = [{"producto": self.db.execute(text("SELECT nombre FROM producto WHERE id = :p"), {"p": m.producto_id}).scalar(),
                       "lote": self.db.get(LoteModel, m.lote_id).numero, "unidades": -m.unidades} for m in self.lineas_traslado(f[0])]
            resultado.append({"id": f[0], "estado": f[1], "motivo": f[2], "enviado_en": f[3], "recibido_en": f[4],
                              "origen": f"{f[7]} · {f[5]}", "destino": f"{f[10]} · {f[8]}", "entre_sedes": f[11] != f[12],
                              "puedo_recibir": f[1] == "en_transito" and f[11] in mis_sedes, "enviado_por": f[13], "lineas": lineas})
        return self.tools.output(200, "Traslados.", resultado)

    # ---------- Conteos (§9.4) ----------

    def abrir_conteo(self, data: dict):
        ubicacion = self.servicio.ubicacion(como_uuid(data["ubicacion_id"]))
        if not any(s["id"] == ubicacion.sede_id for s in self.ctx["sedes"]):
            raise CustomException("Solo se cuenta en una sede tuya.", 403)
        if self.db.query(UbicacionModel).filter(UbicacionModel.padre_id == ubicacion.id, UbicacionModel.activo.is_(True)).first():
            raise CustomException("Esta ubicación tiene otras adentro: cuenta cada vitrina, estante o nivel por separado.")
        abierto = self.querys.scoped(ConteoModel).filter(ConteoModel.ubicacion_id == ubicacion.id, ConteoModel.estado == "abierto").first()
        if abierto:
            return self.tools.output(200, "Ya hay un conteo abierto en esta ubicación.", {"conteo_id": abierto.id})
        conteo = ConteoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "ubicacion_id": ubicacion.id,
                              "ciego": data.get("ciego") is not False, "abierto_por": self.ctx["usuario_id"]})
        self.db.add(conteo)
        self.querys.audit("inventario.conteo.abrir", "conteo", conteo.id, despues={"ubicacion": ubicacion.codigo, "ciego": conteo.ciego}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Conteo abierto.", {"conteo_id": conteo.id})

    def conteo(self, data: dict):
        """ Conteo ciego: mientras esté abierto, la API no entrega lo que dice el sistema (prueba obligatoria §12.10) """
        conteo = self.querys.get_own(ConteoModel, data["conteo_id"], "conteo")
        ubicacion = self.servicio.ubicacion(conteo.ubicacion_id)
        mostrar_sistema = not conteo.ciego or conteo.estado != "abierto"
        filas = self.db.execute(text("""
            SELECT cl.lote_id, l.numero, l.vence_en, p.id, p.nombre, cl.unidades_contadas, cl.unidades_sistema, cl.cajas_cerradas_contadas,
                   cl.sueltas_contadas
            FROM conteo_linea cl JOIN lote l ON l.id = cl.lote_id JOIN producto p ON p.id = l.producto_id
            WHERE cl.conteo_id = :c ORDER BY p.nombre, l.vence_en"""), {"c": conteo.id}).all()
        lineas = []
        for f in filas:
            producto = self.servicio.producto(f[3])
            factor = self.servicio.factor_mostrar(producto)
            linea = {"lote_id": f[0], "lote": f[1], "vence_en": f[2], "producto_id": f[3], "producto": f[4], "contadas": f[5],
                     "contado": formato(f[5], factor) if f[5] else "0", "cajas": f[7], "sueltas": f[8]}
            if mostrar_sistema:
                linea.update({"sistema": f[6], "diferencia": f[5] - f[6] if conteo.estado == "cerrado" else None})
            lineas.append(linea)
        if mostrar_sistema and conteo.estado == "abierto":
            sistema = self.db.execute(text("""
                SELECT e.lote_id, l.numero, p.nombre, e.unidades FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id
                WHERE e.ubicacion_id = :u AND e.unidades <> 0"""), {"u": ubicacion.id}).all()
            contados = {line["lote_id"] for line in lineas}
            for lote_id, numero, nombre, unidades in sistema:
                if lote_id not in contados:
                    lineas.append({"lote_id": lote_id, "lote": numero, "producto": nombre, "contadas": None, "sistema": unidades})
        # Si hay medicamentos con libro, el cierre pide motivo cuando hay diferencia (RN-CTR-05)
        con_libro = bool(self.db.execute(text("""
            SELECT 1 FROM producto p WHERE (p.tipo_venta = 'controlado' OR coalesce(p.libro_grupo, '') <> '') AND p.id IN (
              SELECT l.producto_id FROM conteo_linea cl JOIN lote l ON l.id = cl.lote_id WHERE cl.conteo_id = :c
              UNION SELECT e.producto_id FROM existencia e WHERE e.ubicacion_id = :u AND e.unidades <> 0) LIMIT 1"""),
                                         {"c": conteo.id, "u": ubicacion.id}).first())
        return self.tools.output(200, "Conteo.", {
            "id": conteo.id, "estado": conteo.estado, "ciego": conteo.ciego, "abierto_en": conteo.abierto_en, "cerrado_en": conteo.cerrado_en,
            "con_libro": con_libro, "motivo_diferencia": conteo.motivo_diferencia,
            "ubicacion": {"id": ubicacion.id, "nombre": ubicacion.nombre, "codigo": ubicacion.codigo}, "lineas": lineas,
        })

    def linea_conteo(self, data: dict):
        """ Registra (o corrige) lo contado de un lote. Fraccionables: cajas cerradas + sueltas """
        conteo = self.querys.get_own(ConteoModel, data["conteo_id"], "conteo", lock=True)
        if conteo.estado != "abierto":
            raise CustomException("El conteo ya está cerrado.")
        producto = self.servicio.producto(como_uuid(data["producto_id"]))
        ubicacion = self.servicio.ubicacion(conteo.ubicacion_id)
        if data.get("lote_id"):
            lote = self.querys.get_own(LoteModel, data["lote_id"], "lote")
            if lote.producto_id != producto.id:
                raise CustomException("El lote no es de este producto.")
        else:
            vence = date.fromisoformat(data["vence_en"]) if data.get("vence_en") else None
            lote = self.servicio.lote(producto, data.get("lote"), vence)
        self.servicio.validar_destino(producto, ubicacion)
        cajas, sueltas = data.get("cajas"), data.get("sueltas")
        if cajas is not None or sueltas is not None:
            contadas = int(cajas or 0) * self.servicio.factor_mostrar(producto) + int(sueltas or 0)
        else:
            contadas = int(data.get("unidades") or 0)
        if contadas < 0:
            raise CustomException("Lo contado no puede ser negativo.")
        linea = self.db.query(ConteoLineaModel).filter(ConteoLineaModel.conteo_id == conteo.id, ConteoLineaModel.lote_id == lote.id).first()
        if linea:
            linea.unidades_contadas, linea.cajas_cerradas_contadas, linea.sueltas_contadas = contadas, cajas, sueltas
        else:
            self.db.add(ConteoLineaModel({"empresa_id": self.ctx["empresa_id"], "conteo_id": conteo.id, "lote_id": lote.id, "unidades_sistema": 0,
                                          "unidades_contadas": contadas, "cajas_cerradas_contadas": cajas, "sueltas_contadas": sueltas}))
        self.db.commit()
        return self.tools.output(200, f"{producto.nombre} · lote {lote.numero}: {formato(contadas, self.servicio.factor_mostrar(producto)) if contadas else '0'}.",
                                 {"lote_id": lote.id})

    def quitar_linea(self, data: dict):
        conteo = self.querys.get_own(ConteoModel, data["conteo_id"], "conteo", lock=True)
        if conteo.estado != "abierto":
            raise CustomException("El conteo ya está cerrado.")
        self.db.query(ConteoLineaModel).filter(ConteoLineaModel.conteo_id == conteo.id, ConteoLineaModel.lote_id == como_uuid(data["lote_id"])).delete()
        self.db.commit()
        return self.tools.output(200, "Línea quitada.")

    def cerrar_conteo(self, data: dict):
        """ Toma la foto del sistema y genera un ajuste por las diferencias (motivo error_conteo). Los lotes que el sistema
            tenía en la ubicación y no se contaron cuentan como 0 """
        guardada = idempotencia.reservar(self.db, self.ctx, "/conteo/cerrar", data)
        if guardada:
            return guardada
        conteo = self.querys.get_own(ConteoModel, data["conteo_id"], "conteo", lock=True)
        if conteo.estado != "abierto":
            raise CustomException("El conteo ya está cerrado.")
        ubicacion = self.servicio.ubicacion(conteo.ubicacion_id)
        lineas = {l.lote_id: l for l in self.db.query(ConteoLineaModel).filter(ConteoLineaModel.conteo_id == conteo.id).all()}
        sistema = dict(self.db.execute(text("SELECT lote_id, unidades FROM existencia WHERE ubicacion_id = :u AND unidades <> 0"),
                                       {"u": ubicacion.id}).all())
        # RN-CTR-05: una diferencia en un medicamento con libro (controlados u otro grupo) pide motivo. No se dice cuál ni cuánto
        # (el conteo es ciego): se ve al cerrar
        motivo = clean_text(data.get("motivo"))
        con_libro = self.diferencia_con_libro(lineas, sistema)
        if con_libro and (not motivo or len(motivo) < 5):
            raise CustomException("Hay diferencias en medicamentos con libro de control. Escribe qué pasó para cerrar el conteo: "
                                  "el motivo queda en el libro y en la auditoría.", 409, {"codigo": "motivo_libro"})
        autorizacion_id = consumir(self.db, self.ctx, "inventario.cerrar_conteo", "conteo", conteo.id)
        for lote_id, unidades in sistema.items():
            if lote_id not in lineas:
                linea = ConteoLineaModel({"empresa_id": self.ctx["empresa_id"], "conteo_id": conteo.id, "lote_id": lote_id, "unidades_sistema": 0,
                                          "unidades_contadas": 0})
                self.db.add(linea)
                lineas[lote_id] = linea
        self.db.flush()
        ajuste = None
        diferencias = []
        texto_motivo = "Error de conteo" + (f": {motivo}" if motivo else "")
        for lote_id, linea in lineas.items():
            linea.unidades_sistema = sistema.get(lote_id, 0)
            diferencia = linea.unidades_contadas - linea.unidades_sistema
            if not diferencia:
                continue
            if ajuste is None:
                ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": ubicacion.sede_id, "tipo": "ajuste",
                                      "motivo_codigo": "error_conteo",
                                      "observacion": f"Conteo de {ubicacion.codigo}" + (f" · {motivo}" if motivo else ""),
                                      "autorizacion_id": autorizacion_id, "usuario_id": self.ctx["usuario_id"]})
                self.db.add(ajuste)
                self.db.flush()
            lote = self.db.get(LoteModel, lote_id)
            producto = self.servicio.producto(lote.producto_id)
            if diferencia > 0:
                self.servicio.registrar_entrada(producto, lote, ubicacion, diferencia, "ajuste_positivo", "ajuste", ajuste.id, motivo=texto_motivo)
            else:
                self.servicio.salida_de(producto, lote, ubicacion, -diferencia, "ajuste_negativo", "ajuste", ajuste.id, texto_motivo)
            diferencias.append({"producto": producto.nombre, "lote": lote.numero, "sistema": linea.unidades_sistema,
                                "contado": linea.unidades_contadas, "diferencia": diferencia})
        conteo.estado, conteo.cerrado_por, conteo.cerrado_en = "cerrado", self.ctx["usuario_id"], now()
        conteo.motivo_diferencia = motivo if diferencias else None
        self.querys.audit("inventario.conteo.cerrar", "conteo", conteo.id, despues={"diferencias": diferencias, "ajuste_id": str(ajuste.id) if ajuste else None},
                          motivo=motivo if diferencias else None, autorizacion_id=autorizacion_id, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 200, "Conteo cerrado sin diferencias." if not diferencias
                                         else f"Conteo cerrado con {len(diferencias)} diferencia{'s' if len(diferencias) != 1 else ''}; se ajustó el inventario.",
                                         {"diferencias": diferencias, "ajuste_id": ajuste.id if ajuste else None})
        self.db.commit()
        return respuesta

    def diferencia_con_libro(self, lineas: dict, sistema: dict) -> bool:
        """ ¿Algún lote de un producto con libro (controlado o con grupo de libro) quedaría con diferencia? """
        lotes = [lote_id for lote_id in set(lineas) | set(sistema)
                 if (lineas[lote_id].unidades_contadas if lote_id in lineas else 0) != sistema.get(lote_id, 0)]
        if not lotes:
            return False
        return bool(self.db.execute(text("""
            SELECT 1 FROM lote l JOIN producto p ON p.id = l.producto_id
            WHERE l.id = ANY(:lotes) AND (p.tipo_venta = 'controlado' OR coalesce(p.libro_grupo, '') <> '') LIMIT 1"""), {"lotes": lotes}).first())

    def anular_conteo(self, data: dict):
        conteo = self.querys.get_own(ConteoModel, data["conteo_id"], "conteo", lock=True)
        if conteo.estado != "abierto":
            raise CustomException("Solo se anula un conteo abierto.")
        conteo.estado = "anulado"
        self.querys.audit("inventario.conteo.anular", "conteo", conteo.id, motivo=clean_text(data.get("motivo")), commit=False)
        self.db.commit()
        return self.tools.output(200, "Conteo anulado: no cambió el inventario.")

    def conteos(self, data: dict):
        query = self.querys.scoped(ConteoModel)
        if data.get("ubicacion_id"):
            query = query.filter(ConteoModel.ubicacion_id == como_uuid(data["ubicacion_id"]))
        filas = query.order_by(ConteoModel.abierto_en.desc()).limit(30).all()
        resultado = []
        for c in filas:
            dif = self.db.execute(text("SELECT count(*) FILTER (WHERE unidades_contadas <> unidades_sistema) FROM conteo_linea WHERE conteo_id = :c"),
                                  {"c": c.id}).scalar() if c.estado == "cerrado" else None
            u = self.db.get(UbicacionModel, c.ubicacion_id)
            resultado.append({"id": c.id, "estado": c.estado, "ubicacion": u.nombre, "codigo": u.codigo, "abierto_en": c.abierto_en,
                              "cerrado_en": c.cerrado_en, "diferencias": dif})
        return self.tools.output(200, "Conteos.", resultado)

    # ---------- Kardex (§9.5) ----------

    def kardex_filas(self, data: dict):
        producto = self.servicio.producto(como_uuid(data["producto_id"]))
        filtros, params = ["m.producto_id = :p"], {"p": producto.id}
        for campo, columna in (("sede_id", "m.sede_id"), ("ubicacion_id", "m.ubicacion_id"), ("lote_id", "m.lote_id")):
            if como_uuid(data.get(campo)):
                filtros.append(f"{columna} = :{campo}")
                params[campo] = como_uuid(data[campo])
        if not self.ctx["permisos"].get("ver.otras_sedes"):
            filtros.append("m.sede_id = ANY(:mis_sedes)")
            params["mis_sedes"] = [s["id"] for s in self.ctx["sedes"]]
        donde = " AND ".join(filtros)
        desde = inicio_dia(data["desde"]) if data.get("desde") else None
        hasta = inicio_dia(data["hasta"]) + timedelta(days=1) if data.get("hasta") else None
        saldo_inicial = self.db.execute(text(f"SELECT coalesce(sum(m.unidades), 0) FROM movimiento_inventario m WHERE {donde} AND m.ocurrido_en < :desde"),
                                        {**params, "desde": desde}).scalar() if desde else 0
        rango = (" AND m.ocurrido_en >= :desde" if desde else "") + (" AND m.ocurrido_en < :hasta" if hasta else "")
        filas = self.db.execute(text(f"""
            SELECT m.ocurrido_en, m.tipo, m.documento_tipo, m.documento_id, l.numero, u.nombre, u.codigo, m.unidades, m.costo_unitario_milesimas,
                   us.nombre, m.motivo, s.nombre
            FROM movimiento_inventario m JOIN lote l ON l.id = m.lote_id JOIN ubicacion u ON u.id = m.ubicacion_id JOIN sede s ON s.id = m.sede_id
            LEFT JOIN usuario us ON us.id = m.usuario_id
            WHERE {donde}{rango} ORDER BY m.ocurrido_en, m.creado_en, m.id LIMIT {MAX_KARDEX + 1}"""), {**params, "desde": desde, "hasta": hasta}).all()
        factor = self.servicio.factor_mostrar(producto)
        saldo, movimientos = saldo_inicial, []
        for f in filas[:MAX_KARDEX]:
            saldo += f[7]
            movimientos.append({"fecha": f[0], "tipo": f[1], "documento": f[2], "documento_id": f[3], "lote": f[4], "ubicacion": f[5],
                                "codigo_ubicacion": f[6], "entrada": f[7] if f[7] > 0 else None, "salida": -f[7] if f[7] < 0 else None,
                                "saldo": saldo, "costo_unitario": round(f[8] / 1000, 2) if f[8] is not None else None, "usuario": f[9],
                                "motivo": f[10], "sede": f[11]})
        return producto, factor, saldo_inicial, saldo, movimientos, len(filas) > MAX_KARDEX

    def kardex(self, data: dict):
        producto, factor, inicial, final, movimientos, truncado = self.kardex_filas(data)
        return self.tools.output(200, "Kardex.", filtrar(self.ctx, {
            "producto": {"id": producto.id, "nombre": producto.nombre, "unidad_minima": producto.unidad_minima}, "factor": factor,
            "saldo_inicial": inicial, "saldo_final": final, "saldo_final_texto": formato(final, factor), "movimientos": movimientos,
            "truncado": truncado}))

    def kardex_exportar(self, data: dict):
        producto, _, inicial, final, movimientos, _ = self.kardex_filas(data)
        ver_costos = bool(self.ctx["permisos"].get("ver.costos"))
        titulos = ["Fecha", "Sede", "Tipo", "Documento", "Lote", "Ubicación", "Entrada", "Salida", "Saldo", "Usuario", "Motivo"]
        if ver_costos:
            titulos.append("Costo unitario")
        filas = [[None, None, "Saldo inicial", None, None, None, None, None, inicial, None, None] + ([None] if ver_costos else [])]
        for m in movimientos:
            fila = [m["fecha"].astimezone(ZoneInfo(DEFAULT_TIMEZONE)).replace(tzinfo=None), m["sede"], m["tipo"].replace("_", " "), m["documento"],
                    m["lote"], m["codigo_ubicacion"], m["entrada"], m["salida"], m["saldo"], m["usuario"], m["motivo"]]
            if ver_costos:
                fila.append(m["costo_unitario"])
            filas.append(fila)
        self.querys.audit("inventario.kardex.exportar", "producto", producto.id, commit=True)
        nombre = re.sub(r"[^a-z0-9]+", "-", normalize_text(producto.nombre))[:40].strip("-")
        return respuesta_archivo(f"kardex-{nombre}", "xlsx", generar_xlsx("Kardex", titulos, filas))
