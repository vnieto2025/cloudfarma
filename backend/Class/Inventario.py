from datetime import date
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, fecha_local, normalize_text
from Utils.inventario import ServicioInventario, formato, estado_lote
from Utils.parametros import parametro
from Utils.visibilidad import filtrar
from Utils import idempotencia
from Querys.base import Querys
from Models.ubicacion_model import UbicacionModel
from Models.lote_model import LoteModel
from Models.ajuste_model import AjusteModel
from Models.traslado_model import TrasladoModel
from Models.presentacion_model import PresentacionModel
from Class.Ubicacion import Ubicacion

FILTROS_LOTES = ["todos", "por_vencer", "vencidos", "cuarentena"]


class Inventario:
    """ Existencias, lotes y vencimientos, carga inicial y movimientos entre ubicaciones (F1-04) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.servicio = ServicioInventario(db, ctx)

    def semaforo(self):
        return parametro(self.db, self.ctx["empresa_id"], "semaforo_vencimiento", defecto={"rojo_dias": 30, "ambar_dias": 90})

    # ---------- Existencias de un producto (pestaña Lotes de la ficha) ----------

    def existencias(self, data: dict):
        producto = self.servicio.producto(como_uuid(data["producto_id"]))
        ver_otras = bool(self.ctx["permisos"].get("ver.otras_sedes"))
        sedes = [s["id"] for s in self.ctx["sedes"]]
        filas = self.db.execute(text("""
            SELECT e.lote_id, l.numero, l.vence_en, e.ubicacion_id, u.nombre, u.codigo, u.vendible, e.sede_id, s.nombre, e.unidades,
                   e.unidades_caja_abierta
            FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id JOIN sede s ON s.id = e.sede_id
            WHERE e.producto_id = :p AND e.unidades <> 0 ORDER BY s.nombre, l.vence_en NULLS LAST, u.prioridad_venta"""), {"p": producto.id}).all()
        f = self.servicio.factor_mostrar(producto)
        semaforo = self.semaforo()
        resultado, totales = [], {}
        for fila in filas:
            if fila[7] not in sedes and not ver_otras:
                continue
            estado = estado_lote(fila[2], semaforo)
            resultado.append({"lote_id": fila[0], "lote": fila[1], "vence_en": fila[2], "ubicacion_id": fila[3], "ubicacion": fila[4],
                              "codigo_ubicacion": fila[5], "vendible": fila[6], "sede_id": fila[7], "sede": fila[8], "unidades": fila[9],
                              "caja_abierta": fila[10], "cantidad": formato(fila[9], f), "estado": estado})
            if fila[6] and estado != "vencido":
                totales[fila[8]] = totales.get(fila[8], 0) + fila[9]
        costo = self.servicio.costo(producto.id, sedes[0]) if sedes else None
        return self.tools.output(200, "Existencias.", filtrar(self.ctx, {
            "producto_id": producto.id, "factor": f, "fraccionable": bool(self.servicio.factor_caja(producto)), "existencias": resultado,
            "vendible_por_sede": [{"sede": k, "unidades": v, "cantidad": formato(v, f)} for k, v in totales.items()],
            "costo_promedio": round(costo / 1000, 2) if costo is not None else None,
        }))

    # ---------- Lotes y vencimientos (modulos/11-05) ----------

    def lotes(self, data: dict):
        sede = Ubicacion(self.db, self.ctx).sede(data)
        filtro = data.get("filtro") or "todos"
        if filtro not in FILTROS_LOTES:
            raise CustomException("El filtro no es válido.")
        hoy = fecha_local()
        semaforo = self.semaforo()
        filas = self.db.execute(text("""
            SELECT l.id, l.numero, l.vence_en, p.id, p.nombre, p.tipo_venta, u.id, u.nombre, u.codigo, u.vendible, u.condicion,
                   e.unidades, coalesce(c.costo_unitario_milesimas, 0)
            FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id JOIN ubicacion u ON u.id = e.ubicacion_id
            LEFT JOIN costo_promedio c ON c.sede_id = e.sede_id AND c.producto_id = e.producto_id
            WHERE e.sede_id = :s AND e.unidades > 0 ORDER BY l.vence_en NULLS LAST, p.nombre"""), {"s": sede.id}).all()
        factores = {}
        q = normalize_text(data.get("q") or "")
        kpis = {k: {"lotes": 0, "valor": 0} for k in ("vencido", "rojo", "ambar", "verde")}
        resultado = []
        for (lote_id, numero, vence, producto_id, nombre, tipo_venta, ubicacion_id, ubicacion, codigo, vendible, condicion,
             unidades, costo) in filas:
            estado = estado_lote(vence, semaforo, hoy)
            valor = round(unidades * costo / 1000)
            if vendible:
                kpis[estado]["lotes"] += 1
                kpis[estado]["valor"] += valor
            if q and q not in normalize_text(nombre) and q not in normalize_text(numero):
                continue
            if filtro == "por_vencer" and not (vendible and estado in ("rojo", "ambar")):
                continue
            if filtro == "vencidos" and estado != "vencido":
                continue
            if filtro == "cuarentena" and vendible:
                continue
            if producto_id not in factores:
                factores[producto_id] = self.servicio.factor_mostrar(self.servicio.producto(producto_id))
            resultado.append({
                "lote_id": lote_id, "lote": numero, "vence_en": vence, "dias": (vence - hoy).days if vence else None, "estado": estado,
                "producto_id": producto_id, "producto": nombre, "controlado": tipo_venta == "controlado", "ubicacion_id": ubicacion_id,
                "ubicacion": ubicacion, "codigo_ubicacion": codigo, "vendible": vendible, "en_cuarentena": condicion == "cuarentena",
                "unidades": unidades, "cantidad": formato(unidades, factores[producto_id]), "valor_costo": valor,
            })
        activos = sum(v["lotes"] for v in kpis.values())
        return self.tools.output(200, "Lotes.", filtrar(self.ctx, {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "lotes": resultado[:500], "total": len(resultado), "activos": activos,
            "kpis": {k: ({"lotes": v["lotes"], "valor_costo": v["valor"]}) for k, v in kpis.items()}, "semaforo": semaforo,
        }))

    # ---------- Carga inicial (F1-04 §9.1) ----------

    def carga_inicial(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/inventario/carga_inicial", data)
        if guardada:
            return guardada
        sede = Ubicacion(self.db, self.ctx).sede(data)
        lineas = data.get("lineas") or []
        if not lineas:
            raise CustomException("Agrega al menos una línea.")
        ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id, "tipo": "carga_inicial",
                              "motivo_codigo": "carga_inicial", "observacion": clean_text(data.get("observacion")),
                              "usuario_id": self.ctx["usuario_id"]})
        self.db.add(ajuste)
        self.db.flush()
        advertencias, total = [], 0
        for posicion, linea in enumerate(lineas, start=1):
            producto = self.servicio.producto(como_uuid(linea.get("producto_id")))
            if not producto.activo:
                raise CustomException(f"Línea {posicion}: «{producto.nombre}» está inactivo.")
            ubicacion = self.servicio.ubicacion(como_uuid(linea.get("ubicacion_id")))
            if ubicacion.sede_id != sede.id:
                raise CustomException(f"Línea {posicion}: la ubicación es de otra sede.")
            vence = date.fromisoformat(linea["vence_en"]) if linea.get("vence_en") else None
            if producto.maneja_lote and vence and vence < fecha_local() and ubicacion.vendible:
                advertencias.append(f"Línea {posicion}: el lote {linea.get('lote')} ya venció; quedó en {ubicacion.nombre} sin poderse vender. "
                                    f"Muévelo a cuarentena.")
            if producto.maneja_lote and self.servicio.mismo_numero_otra_fecha(producto, linea.get("lote"), vence):
                advertencias.append(f"Línea {posicion}: el lote {linea.get('lote')} ya existe con otra fecha de vencimiento. Revisa que esté bien escrita.")
            lote = self.servicio.lote(producto, linea.get("lote"), vence)
            unidades, _ = self.servicio.a_unidades(producto, como_uuid(linea.get("presentacion_id")), linea.get("cantidad"),
                                                   linea.get("cajas"), linea.get("sueltas"))
            if unidades <= 0:
                raise CustomException(f"Línea {posicion}: la cantidad debe ser mayor que cero.")
            costo = self.costo_milesimas(producto, linea)
            self.servicio.registrar_entrada(producto, lote, ubicacion, unidades, "carga_inicial", "ajuste", ajuste.id, costo_milesimas=costo)
            total += unidades
        self.querys.audit("inventario.carga_inicial.crear", "ajuste", ajuste.id, despues={"lineas": len(lineas), "unidades": total}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"Carga inicial registrada: {len(lineas)} líneas.",
                                         {"ajuste_id": ajuste.id, "advertencias": advertencias})
        self.db.commit()
        return respuesta

    def costo_milesimas(self, producto, linea):
        """ El costo se escribe por presentación (la caja como llega en la factura) y se guarda por unidad mínima """
        if linea.get("costo") in (None, ""):
            return None
        costo = int(linea["costo"])
        if costo < 0:
            raise CustomException("El costo no puede ser negativo.")
        factor = 1
        if linea.get("costo_presentacion_id"):
            presentacion = self.db.query(PresentacionModel).filter(PresentacionModel.id == como_uuid(linea["costo_presentacion_id"]),
                                                                   PresentacionModel.producto_id == producto.id).first()
            if not presentacion:
                raise CustomException("La presentación del costo no es de este producto.")
            factor = presentacion.factor_unidades
        return round(costo * 1000 / factor)

    # ---------- Mover entre ubicaciones de la sede (mover a cuarentena, pasar a exhibición) ----------

    def mover(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/inventario/mover", data)
        if guardada:
            return guardada
        lote = self.querys.get_own(LoteModel, data["lote_id"], "lote")
        producto = self.servicio.producto(lote.producto_id)
        origen = self.servicio.ubicacion(como_uuid(data["origen_id"]))
        destino = self.servicio.ubicacion(como_uuid(data["destino_id"]))
        if origen.sede_id != destino.sede_id:
            raise CustomException("Para llevar mercancía a otra sede usa un traslado entre sedes.")
        if data.get("unidades") in (None, ""):
            fila = self.db.execute(text("SELECT unidades FROM existencia WHERE lote_id = :l AND ubicacion_id = :u"),
                                   {"l": lote.id, "u": origen.id}).scalar()
            unidades = fila or 0
        else:
            unidades = int(data["unidades"])
        if unidades <= 0:
            raise CustomException("No hay nada que mover de ese lote en esa ubicación.")
        motivo = clean_text(data.get("motivo")) or ("Mover a cuarentena" if destino.condicion == "cuarentena" else "Movimiento interno")
        traslado = TrasladoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "origen_ubicacion_id": origen.id,
                                  "destino_ubicacion_id": destino.id, "estado": "recibido", "motivo": motivo, "enviado_por": self.ctx["usuario_id"],
                                  "recibido_por": self.ctx["usuario_id"], "recibido_en": now()})
        self.db.add(traslado)
        self.db.flush()
        self.servicio.trasladar(producto, lote, origen, destino, unidades, traslado.id, motivo)
        self.querys.audit("inventario.traslado.crear", "traslado", traslado.id, motivo=motivo,
                          despues={"producto": producto.nombre, "lote": lote.numero, "origen": origen.codigo, "destino": destino.codigo,
                                   "unidades": unidades}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"{formato(unidades, self.servicio.factor_mostrar(producto))} movidas a {destino.nombre}.",
                                         {"traslado_id": traslado.id})
        self.db.commit()
        return respuesta

    # ---------- Simular una salida (para la caja y las pruebas) ----------

    def simular_salida(self, data: dict):
        producto = self.servicio.producto(como_uuid(data["producto_id"]))
        sede = Ubicacion(self.db, self.ctx).sede(data)
        unidades, factor = self.servicio.a_unidades(producto, como_uuid(data.get("presentacion_id")), data.get("cantidad") or 1)
        try:
            asignaciones = self.servicio.asignar_salida(producto, sede.id, unidades,
                                                        por_caja=factor is not None and factor == self.servicio.factor_caja(producto),
                                                        lote_preferido=como_uuid(data.get("lote_id")))
            resultado = [{"lote": a[1].numero, "vence_en": a[1].vence_en, "ubicacion": a[2].nombre, "unidades": a[3]} for a in asignaciones]
        finally:
            self.db.rollback()
        return self.tools.output(200, "Así saldría.", {"unidades": unidades, "asignaciones": resultado})
