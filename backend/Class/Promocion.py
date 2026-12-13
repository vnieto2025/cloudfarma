import re
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, now, DEFAULT_TIMEZONE
from Utils.autorizacion import consumir
from Utils import idempotencia
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils import promociones as motor
from Querys.base import Querys
from Models.promocion_model import PromocionModel, TIPOS_PROMOCION, ESCALONES_LIQUIDACION
from Models.producto_model import ProductoModel, POBLACIONES
from Models.presentacion_model import PresentacionModel
from Models.categoria_model import CategoriaModel
from Models.laboratorio_model import LaboratorioModel
from Models.sede_model import SedeModel

ESTADOS_VISIBLES = {"activa": "Activa", "programada": "Programada", "vencida": "Vencida", "pausada": "Pausada", "terminada": "Terminada"}
NOMBRES_POBLACION = {"pediatrico": "Pediátrico", "adulto": "Adulto", "geriatrico": "Geriátrico", "general": "General"}
# Plantillas de la pantalla (F3-01 tarea 6.7): la pantalla precarga el formulario con esto
PLANTILLAS = [
    {"clave": "liquidar", "nombre": "Liquidar próximos a vencer", "tipo": "liquidacion",
     "descripcion": "Descuento escalonado solo en el lote que vence: menos días, más descuento."},
    {"clave": "laboratorio", "nombre": "Descuento por laboratorio", "tipo": "descuento",
     "descripcion": "Un porcentaje en todo lo de uno o varios laboratorios."},
    {"clave": "temporada", "nombre": "Promo de temporada", "tipo": "descuento",
     "descripcion": "Un porcentaje en una categoría entre dos fechas."},
    {"clave": "franja", "nombre": "Día o franja horaria", "tipo": "descuento",
     "descripcion": "Un porcentaje ciertos días de la semana o en un horario."},
]
HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MAX_PISO = 50


def pesos(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


class Promocion:
    """ Promociones básicas y liquidación por vencimiento (12-promociones, F3-01 bloque 6). La promoción es maestra: se edita con
        auditoría y no se borra (se termina). El motor que calcula el descuento es Utils/promociones (igual en la caja) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.empresa_id = ctx["empresa_id"]

    # ---------- Apoyos ----------

    @staticmethod
    def estado_visible(p: PromocionModel, hoy: date) -> str:
        if p.estado != "activa":
            return p.estado
        if p.desde and p.desde > hoy:
            return "programada"
        if p.hasta and p.hasta < hoy:
            return "vencida"
        return "activa"

    def margen_minimo(self) -> int:
        valor = parametro(self.db, self.empresa_id, "promocion_margen_minimo_pct", defecto=PARAMETROS_EMPRESA["promocion_margen_minimo_pct"])
        return int((valor or {}).get("valor", 0))

    def promocion(self, promocion_id, lock=False) -> PromocionModel:
        query = self.querys.scoped(PromocionModel).filter(PromocionModel.id == como_uuid(promocion_id))
        p = (query.with_for_update() if lock else query).first()
        if not p:
            raise CustomException("La promoción no existe.", 404)
        return p

    def resultados(self, ids=None) -> dict:
        """ {promocion_id: {lineas, descuento, ventas (lo cobrado en esas líneas)}} de las ventas finalizadas """
        filas = self.db.execute(text("""
            SELECT a->>'id', count(*), coalesce(sum((a->>'descuento')::bigint), 0), coalesce(sum(vl.total), 0)
            FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id, jsonb_array_elements(vl.promociones) a
            WHERE jsonb_typeof(vl.promociones) = 'array' AND v.estado IN ('finalizada', 'con_devolucion') AND v.empresa_id = :e
            GROUP BY a->>'id'"""), {"e": self.empresa_id}).all()
        return {f[0]: {"lineas": int(f[1]), "descuento": int(f[2]), "ventas": int(f[3])} for f in filas if not ids or f[0] in ids}

    def publica(self, p: PromocionModel, hoy: date, resultados: dict, nombres: dict) -> dict:
        alcance = p.alcance or {}
        partes = []
        for campo, etiqueta in (("productos", "Productos"), ("laboratorios", "Laboratorios"), ("categorias", "Categorías")):
            valores = alcance.get(campo) or []
            if valores:
                partes.append(f"{etiqueta}: " + ", ".join(nombres.get(str(v), "—") for v in valores[:3]) + (f" y {len(valores) - 3} más" if len(valores) > 3 else ""))
        if alcance.get("poblaciones"):
            partes.append("Población: " + ", ".join(NOMBRES_POBLACION.get(x, x) for x in alcance["poblaciones"]))
        if p.tipo == "descuento":
            valor = f"−{p.porcentaje} %"
        elif p.tipo == "precio":
            valor = f"{pesos(p.precio or 0)} c/u"
        else:
            valor = " · ".join(f"≤{e['dias']} d −{e['porcentaje']} %" for e in sorted(p.escalones or [], key=lambda e: -int(e["dias"])))
        return {
            **motor.promocion_publica(p), "estado": p.estado, "estado_visible": self.estado_visible(p, hoy),
            "estado_nombre": ESTADOS_VISIBLES[self.estado_visible(p, hoy)], "tipo_nombre": TIPOS_PROMOCION[p.tipo], "valor_texto": valor,
            "alcance_texto": " · ".join(partes) or "Todos los productos" + ("" if p.incluye_controlados else " (sin controlados)"),
            "sedes_texto": ", ".join(nombres.get(str(s), "—") for s in p.sedes) if p.sedes else "Todas las sedes",
            "creado_en": p.creado_en, "terminada_en": p.terminada_en,
            "resultados": resultados.get(str(p.id), {"lineas": 0, "descuento": 0, "ventas": 0}),
        }

    def nombres(self) -> dict:
        nombres = {str(x.id): x.nombre for x in self.querys.scoped(LaboratorioModel).all()}
        nombres |= {str(x.id): x.nombre for x in self.querys.scoped(CategoriaModel).all()}
        nombres |= {str(x.id): x.nombre for x in self.querys.scoped(SedeModel).all()}
        return nombres

    # ---------- Pantalla ----------

    def contexto(self, data: dict):
        """ Opciones del formulario: laboratorios, categorías, productos con sus presentaciones de venta, sedes y plantillas """
        productos = self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True)).order_by(ProductoModel.nombre).all()
        presentaciones = {}
        for x in self.querys.scoped(PresentacionModel).filter(PresentacionModel.activo.is_(True), PresentacionModel.es_venta.is_(True)).all():
            presentaciones.setdefault(x.producto_id, []).append({"id": x.id, "nombre": x.nombre, "precio": x.precio_base})
        return self.tools.output(200, "Opciones de promociones.", {
            "laboratorios": [{"id": x.id, "nombre": x.nombre} for x in self.querys.scoped(LaboratorioModel).filter(
                LaboratorioModel.activo.is_(True)).order_by(LaboratorioModel.nombre)],
            "categorias": [{"id": x.id, "nombre": x.nombre} for x in self.querys.scoped(CategoriaModel).filter(
                CategoriaModel.activo.is_(True)).order_by(CategoriaModel.orden, CategoriaModel.nombre)],
            "productos": [{"id": p.id, "nombre": p.nombre, "controlado": p.tipo_venta == "controlado",
                           "presentaciones": presentaciones.get(p.id, [])} for p in productos if presentaciones.get(p.id)],
            "sedes": [{"id": s.id, "nombre": s.nombre} for s in self.querys.scoped(SedeModel).filter(SedeModel.activo.is_(True)).order_by(SedeModel.nombre)],
            "poblaciones": [{"id": k, "nombre": v} for k, v in NOMBRES_POBLACION.items()],
            "tipos": TIPOS_PROMOCION, "plantillas": PLANTILLAS, "escalones": ESCALONES_LIQUIDACION, "margen_minimo": self.margen_minimo(),
            "estados": ESTADOS_VISIBLES,
        })

    def listar(self, data: dict):
        hoy = fecha_local()
        filtro = data.get("estado") or "todas"
        filas = self.querys.scoped(PromocionModel).order_by(PromocionModel.creado_en.desc()).all()
        resultados, nombres = self.resultados(), self.nombres()
        lista = [self.publica(p, hoy, resultados, nombres) for p in filas]
        conteo = {k: sum(1 for x in lista if x["estado_visible"] == k) for k in ESTADOS_VISIBLES}
        if filtro != "todas":
            lista = [x for x in lista if x["estado_visible"] == filtro]
        if data.get("q"):
            q = clean_text(data["q"]).lower()
            lista = [x for x in lista if q in x["nombre"].lower()]
        mes = self.resumen_mes()
        return self.tools.output(200, "Promociones.", {"promociones": lista, "conteo": conteo, "mes": mes})

    def detalle(self, data: dict):
        p = self.promocion(data["promocion_id"])
        return self.tools.output(200, "Promoción.", self.publica(p, fecha_local(), self.resultados({str(p.id)}), self.nombres()))

    # ---------- Crear y editar ----------

    def leer(self, data: dict, actual: PromocionModel = None) -> dict:
        """ Valida y normaliza lo que llega del formulario. Devuelve los campos de la promoción """
        nombre = clean_text(data["nombre"])
        if not nombre or len(nombre) < 3:
            raise CustomException("Escribe el nombre de la promoción.")
        tipo = data["tipo"]
        if actual and tipo != actual.tipo:
            raise CustomException("El tipo de una promoción no se cambia: termina esta y crea otra.")
        campos = {"nombre": nombre, "tipo": tipo, "porcentaje": None, "precio": None, "presentacion_id": None, "escalones": None}
        alcance = data.get("alcance") or {}
        if tipo == "descuento":
            porcentaje = int(data.get("porcentaje") or 0)
            if not 1 <= porcentaje <= 100:
                raise CustomException("El descuento va de 1 % a 100 %.")
            campos["porcentaje"] = porcentaje
        elif tipo == "precio":
            presentacion = self.querys.scoped(PresentacionModel).filter(PresentacionModel.id == como_uuid(data.get("presentacion_id"))).first()
            if not presentacion or not presentacion.activo or not presentacion.es_venta:
                raise CustomException("Elige la presentación del precio especial.")
            precio = int(data.get("precio") if data.get("precio") not in (None, "") else -1)
            if precio < 0:
                raise CustomException("Escribe el precio especial.")
            if presentacion.precio_base is not None and precio >= presentacion.precio_base:
                raise CustomException(f"El precio especial debe ser menor que el precio normal ({pesos(presentacion.precio_base)}).")
            campos.update(precio=precio, presentacion_id=presentacion.id)
            alcance = {"productos": [str(presentacion.producto_id)]}
        else:
            escalones = data.get("escalones") or []
            if not 1 <= len(escalones) <= 5:
                raise CustomException("La liquidación lleva de 1 a 5 escalones.")
            limpios = []
            for e in escalones:
                dias, pct = int(e.get("dias") or 0), int(e.get("porcentaje") or 0)
                if not 1 <= dias <= 365 or not 1 <= pct <= 100:
                    raise CustomException("Cada escalón: de 1 a 365 días y de 1 % a 100 %.")
                limpios.append({"dias": dias, "porcentaje": pct})
            if len({e["dias"] for e in limpios}) != len(limpios):
                raise CustomException("Hay dos escalones con los mismos días.")
            limpios.sort(key=lambda e: -e["dias"])
            # Menos días, más descuento: si no, el escalón más cercano a vencer daría menos
            if any(a["porcentaje"] > b["porcentaje"] for a, b in zip(limpios, limpios[1:])):
                raise CustomException("Con menos días el descuento debe ser igual o mayor.")
            campos["escalones"] = limpios
        campos["alcance"] = self.alcance(alcance)
        sedes_validas = {str(s.id) for s in self.querys.scoped(SedeModel).all()}
        sedes = [str(s) for s in data.get("sedes") or []]
        if any(s not in sedes_validas for s in sedes):
            raise CustomException("Una de las sedes no existe.")
        desde = date.fromisoformat(data["desde"]) if data.get("desde") else None
        hasta = date.fromisoformat(data["hasta"]) if data.get("hasta") else None
        if desde and hasta and hasta < desde:
            raise CustomException("La fecha final es anterior a la inicial.")
        if hasta and hasta < fecha_local() and not actual:
            raise CustomException("La fecha final ya pasó.")
        dias = sorted({int(d) for d in data.get("dias") or []})
        if any(not 1 <= d <= 7 for d in dias):
            raise CustomException("Los días van de lunes (1) a domingo (7).")
        hora_desde, hora_hasta = data.get("hora_desde") or None, data.get("hora_hasta") or None
        for h in (hora_desde, hora_hasta):
            if h and not HORA.match(h):
                raise CustomException("Las horas van en formato HH:MM.")
        if hora_desde and hora_hasta and hora_hasta <= hora_desde:
            raise CustomException("La hora final debe ser después de la inicial.")
        prioridad = int(data.get("prioridad") or 0)
        if not 0 <= prioridad <= 100:
            raise CustomException("La prioridad va de 0 a 100.")
        campos.update(sedes=sedes, desde=desde, hasta=hasta, dias=dias, hora_desde=hora_desde, hora_hasta=hora_hasta,
                      acumulable=data.get("acumulable") is True, prioridad=prioridad, incluye_controlados=data.get("incluye_controlados") is True)
        return campos

    def alcance(self, alcance: dict) -> dict:
        limpio = {}
        for campo, modelo, etiqueta in (("productos", ProductoModel, "producto"), ("laboratorios", LaboratorioModel, "laboratorio"),
                                        ("categorias", CategoriaModel, "categoría")):
            ids = list(dict.fromkeys(str(x) for x in alcance.get(campo) or []))
            if ids:
                existen = {str(x.id) for x in self.querys.scoped(modelo).filter(modelo.id.in_([como_uuid(i) for i in ids]))}
                if len(existen) != len(ids):
                    raise CustomException(f"Un {etiqueta} del alcance no existe.")
                limpio[campo] = ids
        poblaciones = list(dict.fromkeys(alcance.get("poblaciones") or []))
        if any(x not in POBLACIONES for x in poblaciones):
            raise CustomException("La población no es válida.")
        if poblaciones:
            limpio["poblaciones"] = poblaciones
        return limpio

    def bajo_piso(self, campos: dict) -> dict:
        """ RN-PRM-02: productos del alcance que con la promoción quedan bajo el costo (o el margen mínimo). Se compara con el costo
            promedio más alto entre las sedes donde aplica. La liquidación no tiene piso: recuperar algo es mejor que la merma """
        if campos["tipo"] == "liquidacion":
            return {"total": 0, "productos": [], "margen_minimo": self.margen_minimo()}
        margen = self.margen_minimo()
        alcance = campos["alcance"]
        query = self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True))
        if alcance.get("productos"):
            query = query.filter(ProductoModel.id.in_([como_uuid(x) for x in alcance["productos"]]))
        if alcance.get("laboratorios"):
            query = query.filter(ProductoModel.laboratorio_id.in_([como_uuid(x) for x in alcance["laboratorios"]]))
        if alcance.get("categorias"):
            query = query.filter(ProductoModel.categoria_id.in_([como_uuid(x) for x in alcance["categorias"]]))
        if alcance.get("poblaciones"):
            query = query.filter(ProductoModel.poblacion_objetivo.in_(alcance["poblaciones"]))
        if not campos["incluye_controlados"]:
            query = query.filter(ProductoModel.tipo_venta != "controlado")
        productos = {p.id: p for p in query.all()}
        if not productos:
            return {"total": 0, "productos": [], "margen_minimo": margen}
        sedes = [como_uuid(s) for s in campos["sedes"]]
        filtro_sede = "AND sede_id = ANY(:s)" if sedes else ""
        filas = self.db.execute(text(f"""
            SELECT producto_id, max(costo_unitario_milesimas) FROM costo_promedio
            WHERE producto_id = ANY(:p) {filtro_sede} GROUP BY producto_id"""), {"p": list(productos), "s": sedes}).all()
        costos = {f[0]: f[1] for f in filas if f[1]}
        presentaciones = self.querys.scoped(PresentacionModel).filter(PresentacionModel.producto_id.in_(list(costos)),
                                                                      PresentacionModel.activo.is_(True), PresentacionModel.es_venta.is_(True)).all()
        bajo = []
        for x in presentaciones:
            if x.precio_base is None:
                continue
            if campos["tipo"] == "descuento":
                precio = x.precio_base - motor.redondear(x.precio_base * campos["porcentaje"] / 100)
            elif str(x.id) == str(campos["presentacion_id"]):
                precio = campos["precio"]
            else:
                continue
            piso_milesimas = costos[x.producto_id] * x.factor_unidades * (100 + margen) / 100
            if precio * 1000 < piso_milesimas:
                bajo.append({"producto": productos[x.producto_id].nombre, "presentacion": x.nombre, "precio": x.precio_base, "con_promocion": precio,
                             "costo": round(costos[x.producto_id] * x.factor_unidades / 1000)})
        bajo.sort(key=lambda b: (b["producto"], b["presentacion"]))
        return {"total": len(bajo), "productos": bajo[:MAX_PISO], "margen_minimo": margen}

    def revisar(self, data: dict):
        """ Antes de guardar: qué productos quedarían bajo el costo o el margen mínimo (la pantalla lo muestra y pide supervisor) """
        actual = self.promocion(data["promocion_id"]) if data.get("promocion_id") else None
        campos = self.leer(data, actual)
        return self.tools.output(200, "Revisión de la promoción.", self.bajo_piso(campos))

    def guardar(self, data: dict):
        previa = idempotencia.reservar(self.db, self.ctx, "/promocion/guardar", data)
        if previa:
            return previa
        actual = self.promocion(data["promocion_id"], lock=True) if data.get("promocion_id") else None
        if actual and actual.estado == "terminada":
            raise CustomException("La promoción ya terminó: no se edita. Crea otra.", 409)
        campos = self.leer(data, actual)
        promocion_id = actual.id if actual else nuevo_id()
        piso = self.bajo_piso(campos)
        autorizacion_id, bajo_costo = None, False
        if piso["total"]:
            # RN-PRM-02: por debajo del costo o del margen mínimo solo con autorización
            autorizacion_id = consumir(self.db, self.ctx, "promociones.bajo_costo", "promocion", promocion_id)
            bajo_costo = True
        campos.update(bajo_costo_autorizado=bajo_costo, autorizacion_id=autorizacion_id)
        if actual:
            antes = {k: getattr(actual, k) for k in campos}
            for k, v in campos.items():
                setattr(actual, k, v)
            actual.actualizado_en = now()
            promocion = actual
            self.db.flush()
            self.querys.audit("promociones.editar", "promocion", promocion.id, antes=self.auditable(antes), despues=self.auditable(campos),
                              autorizacion_id=autorizacion_id, commit=False)
        else:
            promocion = PromocionModel({**campos, "id": promocion_id, "empresa_id": self.empresa_id, "estado": "activa",
                                        "creado_por": self.ctx["usuario_id"]})
            self.db.add(promocion)
            self.db.flush()
            self.querys.audit("promociones.crear", "promocion", promocion.id, despues=self.auditable(campos), autorizacion_id=autorizacion_id,
                              commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 200 if actual else 201, "Promoción guardada." if actual else "Promoción creada.",
                                         {"promocion_id": promocion.id, "bajo_costo": piso["total"]})
        self.db.commit()
        return respuesta

    @staticmethod
    def auditable(campos: dict) -> dict:
        return {k: (v.isoformat() if isinstance(v, (date, datetime)) else str(v) if k in ("presentacion_id", "autorizacion_id") and v else v)
                for k, v in campos.items()}

    def cambiar_estado(self, data: dict):
        """ pausar | activar | terminar. Terminar es para siempre (la promoción no se borra: queda con sus resultados) """
        previa = idempotencia.reservar(self.db, self.ctx, "/promocion/estado", data)
        if previa:
            return previa
        p = self.promocion(data["promocion_id"], lock=True)
        accion = data["accion"]
        if p.estado == "terminada":
            raise CustomException("La promoción ya terminó.", 409)
        nuevo = {"pausar": "pausada", "activar": "activa", "terminar": "terminada"}[accion]
        if p.estado == nuevo:
            raise CustomException(f"La promoción ya está {ESTADOS_VISIBLES[nuevo].lower()}.", 409)
        antes = p.estado
        p.estado = nuevo
        p.actualizado_en = now()
        if nuevo == "terminada":
            p.terminada_en = now()
        self.db.flush()
        self.querys.audit(f"promociones.{accion}", "promocion", p.id, antes={"estado": antes}, despues={"estado": nuevo},
                          motivo=clean_text(data.get("motivo")), commit=False)
        mensajes = {"pausar": "Promoción pausada.", "activar": "Promoción activada.", "terminar": "Promoción terminada."}
        respuesta = idempotencia.guardar(self.db, self.ctx, 200, mensajes[accion], {"promocion_id": p.id, "estado": nuevo})
        self.db.commit()
        return respuesta

    # ---------- Liquidación automática (panel de Lotes, boceto 15) ----------

    def resumen_mes(self, sede_id=None) -> dict:
        """ Este mes: lo recuperado con liquidación (lo cobrado en líneas con liquidación), las mermas por vencimiento (al costo) y lo
            devuelto a proveedores por vencimiento """
        hoy = fecha_local()
        inicio = datetime.combine(hoy.replace(day=1), time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
        p = {"e": self.empresa_id, "i": inicio, "s": como_uuid(sede_id)}
        sede = "AND v.sede_id = :s" if sede_id else ""
        recuperado = self.db.execute(text(f"""
            SELECT coalesce(sum(vl.total), 0), coalesce(sum(vl.descuento_promocion), 0), count(*) FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
            WHERE v.empresa_id = :e AND v.estado IN ('finalizada', 'con_devolucion') AND v.finalizada_en >= :i {sede}
              AND vl.promociones @> '[{{"tipo": "liquidacion"}}]'::jsonb"""), p).first()
        mermas = self.db.execute(text(f"""
            SELECT coalesce(sum(round(-m.unidades * coalesce(m.costo_unitario_milesimas, 0) / 1000.0)), 0)
            FROM movimiento_inventario m JOIN ajuste a ON a.id = m.documento_id
            WHERE m.empresa_id = :e AND m.tipo = 'merma' AND m.documento_tipo = 'ajuste' AND a.motivo_codigo = 'vencido'
              AND m.ocurrido_en >= :i {sede.replace('v.', 'm.')}"""), p).scalar()
        devuelto = self.db.execute(text(f"""
            SELECT coalesce(sum(d.total), 0) FROM devolucion_proveedor d
            WHERE d.empresa_id = :e AND d.motivo = 'vencido' AND d.creado_en >= :i {sede.replace('v.', 'd.')}"""), p).scalar()
        return {"recuperado": int(recuperado[0]), "descuento_liquidacion": int(recuperado[1]), "lineas_liquidacion": int(recuperado[2]),
                "mermas_vencimiento": int(mermas or 0), "devuelto_proveedores": int(devuelto or 0)}

    def liquidacion(self, data: dict):
        """ Panel "Liquidación automática" de Lotes: las reglas activas y lo de este mes """
        hoy = fecha_local()
        reglas = [p for p in self.querys.scoped(PromocionModel).filter(PromocionModel.tipo == "liquidacion",
                                                                       PromocionModel.estado.in_(["activa", "pausada"])).order_by(PromocionModel.creado_en)]
        nombres = self.nombres()
        return self.tools.output(200, "Liquidación automática.", {
            "reglas": [self.publica(p, hoy, {}, nombres) for p in reglas], "mes": self.resumen_mes(data.get("sede_id")),
            "escalones_defecto": ESCALONES_LIQUIDACION,
        })


def liquidacion_de_lotes(db, empresa_id, sede_id, lotes: list, hoy: date) -> None:
    """ Agrega a cada lote de la pantalla de Lotes la liquidación que tiene hoy (badge "Liquidación −30 %"): la mayor de las
        promociones de liquidación activas que alcanzan su producto. Usa el mismo motor que la caja """
    vigentes = [p for p in motor.promociones_vigentes(db, empresa_id, hoy) if p["tipo"] == "liquidacion"]
    momento = {"fecha": hoy.isoformat(), "dia": hoy.isoweekday(), "hora": "12:00"}
    if not vigentes or not lotes:
        for lote in lotes:
            lote["liquidacion"] = None
        return
    productos = {p.id: p for p in db.query(ProductoModel).filter(ProductoModel.id.in_({l["producto_id"] for l in lotes})).all()}
    for lote in lotes:
        producto = productos.get(lote["producto_id"])
        mejor = None
        if producto and lote["vendible"] and lote["dias"] is not None and lote["dias"] >= 0:
            linea = {"producto_id": str(producto.id), "laboratorio_id": str(producto.laboratorio_id), "categoria_id": str(producto.categoria_id),
                     "poblacion": producto.poblacion_objetivo, "controlado": producto.tipo_venta == "controlado"}
            for p in vigentes:
                if not motor.alcanza(p, linea) or not motor.vigente({**p, "dias": [], "hora_desde": None, "hora_hasta": None}, sede_id, momento):
                    continue
                pct = motor.porcentaje_liquidacion(p["escalones"], lote["dias"])
                if pct and (not mejor or pct > mejor["porcentaje"]):
                    mejor = {"porcentaje": pct, "promocion_id": p["id"], "nombre": p["nombre"]}
        lote["liquidacion"] = mejor
