from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, fecha_local, now, DEFAULT_TIMEZONE
from Utils.visibilidad import filtrar
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.inventario import formato
from Utils.alertas import ServicioAlertas
from Querys.base import Querys
from Models.alerta_model import AlertaModel
from Models.categoria_model import GRUPOS_MEDICAMENTO
from Utils.facturacion import NOMBRES

DIAS_PROXIMOS = 7
LOTES_URGENTES = 6
FILAS_INVENTARIO = 5
VENDIDAS = "('finalizada', 'con_devolucion')"


def inicio_de(fecha) -> datetime:
    return datetime.combine(fecha, time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))


def variacion(actual: int, anterior: int):
    """ % contra el mismo día de la semana pasada; sin ventas entonces no hay contra qué comparar """
    return round((actual - anterior) * 100 / anterior, 1) if anterior else None


def alerta_publica(a: AlertaModel) -> dict:
    return {"id": a.id, "clase": a.clase, "tipo": a.tipo, "nivel": a.nivel, "titulo": a.titulo, "detalle": a.detalle, "accion": a.accion,
            "ruta": a.ruta, "consulta": a.consulta or {}, "estado": a.estado, "desde": a.creado_en}


class Tablero:
    """ Tablero del dueño y el regente (10-tablero, boceto 09, F3-01 bloque 7): indicadores del día, alertas, vencimientos,
        inventario que pide acción, ventas por hora, próximos 7 días y farmacia. La utilidad solo se calcula con ver.costos """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.empresa_id = ctx["empresa_id"]
        self.permisos = ctx.get("permisos") or {}

    def sede(self, data: dict):
        from Class.Ubicacion import Ubicacion
        return Ubicacion(self.db, self.ctx).sede(data)

    def sql(self, consulta: str, params: dict):
        return self.db.execute(text(consulta), {"e": self.empresa_id, **params})

    # ---------- Indicadores (7.1) ----------

    def ventas_entre(self, sede_id, desde, hasta) -> tuple:
        fila = self.sql(f"""SELECT count(*), coalesce(sum(total), 0) FROM venta WHERE empresa_id = :e AND sede_id = :s
                            AND estado IN {VENDIDAS} AND finalizada_en >= :d AND finalizada_en < :h""",
                        {"s": sede_id, "d": desde, "h": hasta}).first()
        return int(fila[0]), int(fila[1])

    def utilidad(self, sede_id, desde, hasta) -> dict:
        """ Venta sin impuestos menos el costo de los lotes que salieron. Las líneas sin costo (inventario cargado sin costo) no
            entran y se cuentan, para que la tarjeta explique por qué la cifra puede estar incompleta """
        fila = self.sql(f"""
            WITH lineas AS (
              SELECT vl.total - vl.impuesto_valor AS neto, sum(round(x.unidades * x.costo_unitario_milesimas / 1000.0)) AS costo,
                     p.tipo <> 'servicio' AND (count(x.lote_id) = 0 OR bool_or(x.costo_unitario_milesimas IS NULL)) AS sin_costo
              FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN producto p ON p.id = vl.producto_id
              LEFT JOIN venta_linea_lote x ON x.venta_linea_id = vl.id
              WHERE v.empresa_id = :e AND v.sede_id = :s AND v.estado IN {VENDIDAS} AND v.finalizada_en >= :d AND v.finalizada_en < :h
              GROUP BY vl.id, p.tipo)
            SELECT coalesce(sum(neto) FILTER (WHERE NOT sin_costo), 0), coalesce(sum(coalesce(costo, 0)) FILTER (WHERE NOT sin_costo), 0),
                   count(*) FILTER (WHERE sin_costo), count(*) FROM lineas""", {"s": sede_id, "d": desde, "h": hasta}).first()
        neto, costo, sin_costo, lineas = int(fila[0]), int(fila[1]), int(fila[2]), int(fila[3])
        utilidad = neto - costo
        return {"utilidad_bruta": utilidad, "margen_utilidad": round(utilidad * 100 / neto, 1) if neto else None,
                "lineas_sin_costo": sin_costo, "lineas": lineas}

    def efectivo(self, sede) -> dict:
        from Class.Turno import Turno
        from Models.turno_model import TurnoModel
        from Models.caja_model import CajaModel
        turno = Turno(self.db, self.ctx)
        cajas = self.querys.scoped(CajaModel).filter(CajaModel.sede_id == sede.id, CajaModel.activo.is_(True)).count()
        abiertos = self.querys.scoped(TurnoModel).filter(TurnoModel.sede_id == sede.id, TurnoModel.estado == "abierto").all()
        try:
            filas = turno.filas_turnos(abiertos)
        except CustomException:
            filas = []  # sin método Efectivo activo
        esperados = [f["efectivo_esperado"] for f in filas]
        return {"efectivo_esperado": None if any(e is None for e in esperados) else sum(esperados),
                "cajas_abiertas": len(abiertos), "cajas": cajas}

    def indicadores(self, sede, ahora) -> dict:
        hoy = ahora.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).date()
        inicio = inicio_de(hoy)
        ventas, total = self.ventas_entre(sede.id, inicio, ahora)
        # Mismo día de la semana pasada, hasta la misma hora: comparar el día completo contra medio día engaña
        ventas_antes, total_antes = self.ventas_entre(sede.id, inicio - timedelta(days=7), ahora - timedelta(days=7))
        resultado = {
            "ventas_hoy": total, "ventas_semana_pasada": total_antes, "variacion_ventas": variacion(total, total_antes),
            "ventas_registradas": ventas, "ventas_registradas_semana_pasada": ventas_antes,
            "ticket_promedio": round(total / ventas) if ventas else None, **self.efectivo(sede),
        }
        if self.permisos.get("ver.costos"):
            resultado["rentabilidad"] = self.utilidad(sede.id, inicio, ahora)
        else:
            resultado["rentabilidad"] = None
        return resultado

    # ---------- Tarjetas (7.2) ----------

    def vencimientos(self, sede, hoy) -> dict:
        from Class.Promocion import liquidacion_de_lotes
        semaforo = parametro(self.db, self.empresa_id, "semaforo_vencimiento", defecto=PARAMETROS_EMPRESA["semaforo_vencimiento"])
        rojo, ambar = int(semaforo.get("rojo_dias", 30)), int(semaforo.get("ambar_dias", 90))
        base = """
            WITH filas AS (
              SELECT l.id AS lote_id, l.numero, l.vence_en, p.id AS producto_id, p.nombre, u.nombre AS ubicacion, u.codigo, u.vendible, u.prioridad_venta,
                     e.unidades,
                     round(e.unidades * coalesce(c.costo_unitario_milesimas, 0) / 1000.0)::bigint AS valor,
                     coalesce(CASE WHEN p.fraccionable THEN pc.factor_unidades END,
                              (SELECT max(pr.factor_unidades) FROM presentacion pr WHERE pr.producto_id = p.id AND pr.activo AND pr.es_venta), 1) AS factor,
                     CASE WHEN l.vence_en < :hoy THEN 'vencido' WHEN l.vence_en - :hoy <= :rojo THEN 'rojo' ELSE 'ambar' END AS estado
              FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id JOIN ubicacion u ON u.id = e.ubicacion_id
              LEFT JOIN presentacion pc ON pc.id = p.presentacion_cerrada_id
              LEFT JOIN costo_promedio c ON c.sede_id = e.sede_id AND c.producto_id = e.producto_id
              WHERE e.empresa_id = :e AND e.sede_id = :s AND e.unidades > 0 AND u.vendible AND l.vence_en IS NOT NULL AND l.vence_en - :hoy <= :ambar)"""
        params = {"s": sede.id, "hoy": hoy, "rojo": rojo, "ambar": ambar}
        semaforo_kpis = {k: {"lotes": 0, "unidades": 0, "valor_costo": 0} for k in ("vencido", "rojo", "ambar")}
        for estado, lotes, unidades, valor in self.sql(base + " SELECT estado, count(DISTINCT lote_id), sum(unidades), sum(valor) FROM filas GROUP BY estado",
                                                       params).all():
            semaforo_kpis[estado] = {"lotes": int(lotes), "unidades": int(unidades), "valor_costo": int(valor)}
        # Más de ambar_dias (o sin fecha): "en orden"
        verde = self.sql("""SELECT count(DISTINCT e.lote_id), coalesce(sum(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id
                             JOIN ubicacion u ON u.id = e.ubicacion_id WHERE e.empresa_id = :e AND e.sede_id = :s AND e.unidades > 0 AND u.vendible
                             AND (l.vence_en IS NULL OR l.vence_en - :hoy > :ambar)""", params).first()
        semaforo_kpis["verde"] = {"lotes": int(verde[0]), "unidades": int(verde[1])}
        # Lo urgente que aún se puede vender (los vencidos van en las alertas: no se venden)
        filas = self.sql(base + " SELECT * FROM filas WHERE estado IN ('rojo', 'ambar') ORDER BY vence_en, nombre LIMIT :n",
                         {**params, "n": LOTES_URGENTES}).mappings().all()
        lotes = [{"lote_id": f["lote_id"], "lote": f["numero"], "producto_id": f["producto_id"], "producto": f["nombre"], "vence_en": f["vence_en"],
                  "dias": (f["vence_en"] - hoy).days, "estado": f["estado"], "ubicacion": f["ubicacion"], "codigo_ubicacion": f["codigo"],
                  "vendible": f["vendible"], "en_bodega": f["prioridad_venta"] >= 50, "unidades": f["unidades"], "cantidad": formato(f["unidades"], f["factor"]), "valor_costo": f["valor"]}
                 for f in filas]
        liquidacion_de_lotes(self.db, self.empresa_id, sede.id, lotes, hoy)
        return {"semaforo": semaforo, "kpis": semaforo_kpis, "lotes": lotes}

    def inventario(self, sede) -> dict:
        """ Lo mismo que el pedido sugerido de Compras (11-04 flujo 3): agotados, bajo el mínimo y ventas perdidas """
        from Class.Compra import Compra
        sugerencia = Compra(self.db, self.ctx).calcular_sugerencia({"sede_id": str(sede.id)})
        items = sugerencia["items"]
        agotados = [i for i in items if i["existencia"] <= 0]
        bajos = [i for i in items if i["existencia"] > 0]
        perdidas = self.sql("""
            SELECT p.id, p.nombre, count(*), sum(vp.unidades) FROM venta_perdida vp JOIN producto p ON p.id = vp.producto_id
            WHERE vp.empresa_id = :e AND vp.sede_id = :s AND vp.resultado IN ('nada', 'parcial') AND vp.creado_en >= :d
            GROUP BY p.id, p.nombre ORDER BY count(*) DESC, p.nombre LIMIT :n""",
                            {"s": sede.id, "d": now() - timedelta(days=7), "n": FILAS_INVENTARIO}).all()
        total_perdidas = self.sql("""SELECT count(*), coalesce(sum(unidades), 0) FROM venta_perdida WHERE empresa_id = :e AND sede_id = :s
                                     AND resultado IN ('nada', 'parcial') AND creado_en >= :d""", {"s": sede.id, "d": now() - timedelta(days=7)}).first()

        def fila(i):
            return {"producto_id": i["producto_id"], "producto": i["producto"], "existencia": i["existencia"], "minimo": i["minimo"],
                    "ventas_perdidas": i["ventas_perdidas"], "motivo": i["motivo"]}
        orden = sorted(agotados, key=lambda i: (-i["ventas_perdidas"], i["producto"].lower())) + sorted(
            bajos, key=lambda i: (i["existencia"] / max(i["minimo"] or 1, 1), i["producto"].lower()))
        return {"agotados": len(agotados), "bajo_minimo": len(bajos), "para_pedir": len(items),
                "productos": [fila(i) for i in orden[:FILAS_INVENTARIO]],
                "ventas_perdidas": {"veces": int(total_perdidas[0]), "unidades": int(total_perdidas[1]),
                                    "productos": [{"producto_id": p[0], "producto": p[1], "veces": int(p[2]), "unidades": int(p[3])} for p in perdidas]}}

    def ventas_por_hora(self, sede, ahora) -> dict:
        tz = ZoneInfo(DEFAULT_TIMEZONE)
        hoy = ahora.astimezone(tz).date()
        horas = {int(h): (int(n), int(t)) for h, n, t in self.sql(f"""
            SELECT extract(hour FROM finalizada_en AT TIME ZONE :tz)::int, count(*), sum(total) FROM venta
            WHERE empresa_id = :e AND sede_id = :s AND estado IN {VENDIDAS} AND finalizada_en >= :d AND finalizada_en < :h GROUP BY 1""",
                                                                      {"s": sede.id, "tz": DEFAULT_TIMEZONE, "d": inicio_de(hoy), "h": ahora}).all()}
        # El horario visible: de 7 a 21 o lo que haya tenido ventas por fuera
        desde, hasta = min([7, *horas]), max([21, *horas])
        actual = ahora.astimezone(tz).hour
        filas = [{"hora": h, "ventas": horas.get(h, (0, 0))[0], "total": horas.get(h, (0, 0))[1], "futura": h > actual}
                 for h in range(desde, hasta + 1)]
        pico = max((f for f in filas if f["total"]), key=lambda f: f["total"], default=None)
        return {"horas": filas, "pico": {"hora": pico["hora"], "total": pico["total"]} if pico else None, "hora_actual": actual}

    def proximos(self, sede, hoy) -> list:
        """ Próximos 7 días (y lo que ya está en mora): pagos a proveedores, cobros a clientes, INVIMA y numeraciones por vencer """
        limite = hoy + timedelta(days=DIAS_PROXIMOS)
        eventos = []

        def insignia(fecha):
            return "en_mora" if fecha < hoy else ("hoy" if fecha == hoy else "pendiente")
        if self.permisos.get("cartera.ver"):
            from Class.Cartera import Cartera
            for f in Cartera(self.db, self.ctx).filas_pagar({}):
                if f["saldo"] > 0 and f["vence_en"] <= limite:
                    eventos.append({"fecha": f["vence_en"], "tipo": "pago", "insignia": insignia(f["vence_en"]),
                                    "titulo": f"Pago a {f['proveedor']}", "detalle": f"Factura {f['factura']}", "valor": f["saldo"],
                                    "ruta": "cartera", "consulta": {}})
        if self.permisos.get("creditos.ver"):
            from Class.Credito import Credito
            filas, _ = Credito(self.db, self.ctx).filas({})
            for f in filas:
                proxima = f["proxima"]
                if f["saldo"] > 0 and proxima and proxima["vence_en"] and proxima["vence_en"] <= limite:
                    eventos.append({"fecha": proxima["vence_en"], "tipo": "cobro", "insignia": insignia(proxima["vence_en"]),
                                    "titulo": f"Cobro a {f['cliente']}", "detalle": f"Cuota {proxima['numero']}" if proxima.get("numero") else "Crédito",
                                    "valor": proxima["valor"], "ruta": "creditos", "consulta": {}})
        for producto_id, nombre, vence in self.sql("""
                SELECT id, nombre, registro_invima_vence FROM producto WHERE empresa_id = :e AND activo AND registro_invima_vence IS NOT NULL
                AND registro_invima_vence BETWEEN :hoy AND :limite ORDER BY registro_invima_vence LIMIT 20""", {"hoy": hoy, "limite": limite}).all():
            eventos.append({"fecha": vence, "tipo": "invima", "insignia": "invima", "titulo": f"Registro INVIMA de {nombre}",
                            "detalle": "Vence el registro sanitario", "valor": None, "ruta": "productos", "consulta": {"p": str(producto_id)}})
        if self.permisos.get("facturacion.ver"):
            for tipo, prefijo, vence in self.sql("""
                    SELECT tipo, prefijo, vigente_hasta FROM numeracion WHERE empresa_id = :e AND activo AND vigente_hasta IS NOT NULL
                    AND vigente_hasta BETWEEN :hoy AND :limite AND sede_id = :s""",
                                                   {"hoy": hoy, "limite": limite, "s": sede.id}).all():
                eventos.append({"fecha": vence, "tipo": "numeracion", "insignia": "dian", "titulo": f"Numeración {NOMBRES.get(tipo, tipo)} {prefijo}",
                                "detalle": "Vence la resolución DIAN", "valor": None, "ruta": "config-facturacion", "consulta": {}})
        eventos.sort(key=lambda e: (e["fecha"], e["tipo"]))
        return eventos[:12]

    def farmacia(self, sede, ahora) -> dict:
        """ Productos sin INVIMA, controlados y fórmulas dispensados hoy las tomas de temperatura y el estado del reporte SISMED """
        hoy = ahora.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).date()
        # Medicamento: categoría de un grupo de medicamentos o venta con fórmula o controlada (igual que el filtro de Productos)
        sin_invima = self.sql("""SELECT count(*) FROM producto p LEFT JOIN categoria c ON c.id = p.categoria_id
                                 WHERE p.empresa_id = :e AND p.activo AND (c.grupo = ANY(:grupos) OR p.tipo_venta <> 'libre')
                                 AND (p.registro_invima IS NULL OR p.registro_invima = '')""", {"grupos": list(GRUPOS_MEDICAMENTO)}).scalar()
        invima_vencido = self.sql("""SELECT count(*) FROM producto WHERE empresa_id = :e AND activo AND registro_invima_vence < :hoy""",
                                  {"hoy": hoy}).scalar()
        dispensados = self.sql(f"""
            SELECT p.tipo_venta, count(DISTINCT v.id), coalesce(sum(vl.unidades), 0) FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
            JOIN producto p ON p.id = vl.producto_id
            WHERE v.empresa_id = :e AND v.sede_id = :s AND v.estado IN {VENDIDAS} AND v.finalizada_en >= :d AND p.tipo_venta IN ('controlado', 'formula')
            GROUP BY p.tipo_venta""", {"s": sede.id, "d": inicio_de(hoy)}).all()
        por_tipo = {t: {"ventas": int(n), "unidades": int(u)} for t, n, u in dispensados}
        return {"sin_invima": int(sin_invima), "invima_vencido": int(invima_vencido),
                "controlados_hoy": por_tipo.get("controlado", {"ventas": 0, "unidades": 0}),
                "formula_hoy": por_tipo.get("formula", {"ventas": 0, "unidades": 0}),
                "temperatura": self.temperatura(sede, ahora), "sismed": self.sismed()}

    def sismed(self):
        """ Último periodo terminado del reporte SISMED y si ya se generó (F4-01 bloque 4) """
        if not self.permisos.get("sismed.ver"):
            return None
        from Class.Sismed import Sismed
        return Sismed(self.db, self.ctx).estado_tablero()

    def temperatura(self, sede, ahora):
        """ Tomas de hoy (F4-01 tarea 3.8). None si el módulo no está activo o el usuario no lo ve """
        if not self.permisos.get("temperatura.ver"):
            return None
        from Class.Temperatura import Temperatura
        servicio = Temperatura(self.db, self.ctx)
        if not servicio.activo():
            return None
        return servicio.hoy(sede.id, ahora)

    # ---------- Rutas ----------

    def resumen(self, data: dict):
        sede = self.sede(data)
        ahora = now()
        hoy = fecha_local()
        inventario = self.inventario(sede)
        servicio = ServicioAlertas(self.db, self.ctx)
        servicio.sincronizar(sede, inventario, forzar=bool(data.get("recalcular")))
        alertas = [alerta_publica(a) for a in servicio.abiertas(sede.id)]
        alguna_venta = self.sql("SELECT EXISTS (SELECT 1 FROM venta WHERE empresa_id = :e AND finalizada_en IS NOT NULL)", {}).scalar()
        return self.tools.output(200, "Tablero.", filtrar(self.ctx, {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "generado_en": ahora,
            "indicadores": self.indicadores(sede, ahora),
            "alertas": [a for a in alertas if a["clase"] == "operativa"],
            "revisar": [a for a in alertas if a["clase"] == "inteligente"],
            "vencimientos": self.vencimientos(sede, hoy), "inventario": inventario,
            "ventas_por_hora": self.ventas_por_hora(sede, ahora), "proximos": self.proximos(sede, hoy),
            "farmacia": self.farmacia(sede, ahora), "primeros_pasos": not alguna_venta,
        }))

    def alerta_estado(self, data: dict):
        """ Vista o resuelta (a mano). La resuelta a mano no vuelve mientras no cambie lo que avisa """
        alerta = self.querys.get_own(AlertaModel, data["alerta_id"], "alerta")
        if alerta.sede_id and not any(str(s["id"]) == str(alerta.sede_id) for s in self.ctx.get("sedes") or []) \
                and not self.permisos.get("ver.otras_sedes"):
            raise CustomException("No tienes acceso a esa sede.", 403)
        permiso = (alerta.datos or {}).get("permiso")
        if permiso and not self.permisos.get(permiso):
            raise CustomException("No tienes permiso para esa alerta.", 403)
        estado = data["estado"]
        if alerta.estado == "resuelta":
            raise CustomException("La alerta ya está resuelta.", 409)
        antes = alerta.estado
        momento = now()
        if estado == "vista":
            alerta.estado, alerta.vista_en, alerta.vista_por = "vista", momento, self.ctx["usuario_id"]
        else:
            alerta.estado, alerta.resuelta_en, alerta.resuelta_por = "resuelta", momento, self.ctx["usuario_id"]
        alerta.actualizado_en = momento
        self.querys.audit(f"tablero.alerta.{estado}", "alerta", alerta.id, antes={"estado": antes}, despues={"estado": estado, "titulo": alerta.titulo},
                          commit=False)
        self.db.commit()
        return self.tools.output(200, "Alerta resuelta." if estado == "resuelta" else "Alerta marcada como vista.", alerta_publica(alerta))

    def inicio(self, data: dict):
        """ Inicio por rol (7.5): bodega ve compras por recibir, lotes por ubicar y conteos pendientes; el contador, sus exportes
            (los arma la pantalla con sus permisos). El del regente se completa en la fase 4 """
        sede = self.sede(data)
        resultado = {"sede": {"id": sede.id, "nombre": sede.nombre}}
        if self.permisos.get("compras.ver"):
            borradores = self.sql("""
                SELECT b.id, b.origen, pr.nombre, b.actualizado_en, us.nombre FROM compra_borrador b JOIN usuario us ON us.id = b.usuario_id
                LEFT JOIN proveedor pr ON pr.id::text = b.datos->>'proveedor_id'
                WHERE b.empresa_id = :e AND b.sede_id = :s AND b.estado = 'abierto' ORDER BY b.actualizado_en DESC LIMIT 10""", {"s": sede.id}).all()
            resultado["por_recibir"] = [{"id": b[0], "origen": b[1], "proveedor": b[2], "actualizado_en": b[3], "usuario": b[4]} for b in borradores]
        if self.permisos.get("inventario.ver"):
            por_ubicar = self.sql("""
                SELECT l.id, l.numero, l.vence_en, p.nombre, u.nombre, u.condicion, e.unidades FROM existencia e JOIN lote l ON l.id = e.lote_id
                JOIN producto p ON p.id = e.producto_id JOIN ubicacion u ON u.id = e.ubicacion_id
                WHERE e.empresa_id = :e AND e.sede_id = :s AND e.unidades > 0 AND NOT u.vendible ORDER BY l.vence_en NULLS LAST LIMIT 20""",
                                  {"s": sede.id}).all()
            resultado["por_ubicar"] = [{"lote_id": f[0], "lote": f[1], "vence_en": f[2], "producto": f[3], "ubicacion": f[4], "condicion": f[5],
                                        "unidades": f[6]} for f in por_ubicar]
            conteos = self.sql("""
                SELECT c.id, u.nombre, u.codigo, c.abierto_en FROM conteo c JOIN ubicacion u ON u.id = c.ubicacion_id
                WHERE c.empresa_id = :e AND u.sede_id = :s AND c.estado = 'abierto' ORDER BY c.abierto_en""", {"s": sede.id}).all()
            resultado["conteos"] = [{"id": c[0], "ubicacion": c[1], "codigo": c[2], "abierto_en": c[3]} for c in conteos]
        if data.get("farmacia") and self.permisos.get("controlados.ver"):
            resultado["farmacia"] = self.inicio_regente(sede)
        return self.tools.output(200, "Inicio.", resultado)

    def inicio_regente(self, sede) -> dict:
        """ Inicio del regente (F4-01 tarea 3.8): vencimientos, controlados, temperatura, productos sin INVIMA y fórmulas con
            entregas pendientes de su sede """
        ahora, hoy = now(), fecha_local()
        farmacia = self.farmacia(sede, ahora)
        resultado = {"sin_invima": farmacia["sin_invima"], "invima_vencido": farmacia["invima_vencido"],
                     "formula_hoy": farmacia["formula_hoy"], "temperatura": farmacia["temperatura"],
                     "sismed": farmacia["sismed"]}
        if self.permisos.get("inventario.ver"):
            resultado["vencimientos"] = self.vencimientos(sede, hoy)
        if self.permisos.get("controlados.ver"):
            from Class.LibroControlado import LibroControlado
            resultado["controlados"] = {"hoy": farmacia["controlados_hoy"], **LibroControlado(self.db, self.ctx).diferencias(sede.id),
                                        "alertas": [a for a in LibroControlado(self.db, self.ctx).alertas(sede)
                                                    if a["tipo"] in ("controlados_conteo", "libro_sin_cerrar")]}
        if self.permisos.get("controlados.ver") or self.permisos.get("ver.datos_sensibles"):
            # Entregas parciales de fórmulas recientes (dentro de la vigencia de la fórmula): lo que falta por entregar. Sin datos
            # del paciente (van cifrados): producto, unidades y fecha
            dias = int((parametro(self.db, self.empresa_id, "formula_antiguedad_dias", defecto=PARAMETROS_EMPRESA["formula_antiguedad_dias"])
                        or {}).get("valor") or 30)
            filas = self.sql("""
                SELECT f.id, f.fecha_expedicion, p.nombre, fl.formulada_unidades, fl.dispensada_unidades, fl.controlado, v.finalizada_en
                FROM formula_linea fl JOIN formula f ON f.id = fl.formula_id JOIN venta v ON v.id = f.venta_id JOIN producto p ON p.id = fl.producto_id
                WHERE fl.empresa_id = :e AND v.sede_id = :s AND fl.parcial AND v.estado IN ('finalizada', 'con_devolucion')
                AND f.fecha_expedicion >= :desde ORDER BY v.finalizada_en DESC LIMIT 10""",
                             {"s": sede.id, "desde": hoy - timedelta(days=dias)}).all()
            resultado["formulas_pendientes"] = [{"formula_id": f[0], "expedida": f[1], "producto": f[2], "faltan": int(f[3]) - int(f[4]),
                                                 "controlado": f[5], "dispensada_en": f[6]} for f in filas]
        return filtrar(self.ctx, resultado)
