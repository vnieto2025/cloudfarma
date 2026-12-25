"""
Alertas del tablero (13-alertas §13.1 y §13.2, F3-01 tareas 7.3 y 7.4).
- Operativas: lo que pide una acción hoy (lotes vencidos en exhibición, agotados, INVIMA por vencer, rangos DIAN, documentos sin
  transmitir, pagos y cobros en mora). Una por tipo y sede, con el conteo en el título.
- Inteligentes ("Para revisar esta semana"): comparan los últimos 7 días con el promedio semanal de las 4 semanas anteriores
  (días 8 a 35) y solo avisan lo anormal. Los umbrales están en el parámetro alertas_inteligentes [POR VERIFICAR con pilotos].
Las reglas son funciones puras (se prueban sin base de datos). La sincronización guarda cada alerta por clave para llevar su
estado (nueva → vista → resuelta): la que desaparece la resuelve el sistema; la resuelta a mano no vuelve mientras no cambie
lo que avisa (su "firma").
"""
import time as reloj
from datetime import timedelta
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from Utils.tools import now, fecha_local, nuevo_id
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Models.alerta_model import AlertaModel

SEMANAS_PREVIAS = 4
NIVELES = ["rojo", "ambar", "info"]
MAX_POR_TIPO = 5  # alertas inteligentes por tipo (las más fuertes): la lista es para revisar, no un reporte
REFRESCO_SEGUNDOS = 300
_ultima = {}  # (empresa_id, sede_id) -> momento de la última sincronización


# ---------- Reglas (puras) ----------

def sube(actual: float, promedio: float, pct: int) -> bool:
    """ Mermas por vencimiento: la semana supera el promedio en más de pct % (sin historia no hay contra qué comparar) """
    return promedio > 0 and actual > promedio * (1 + pct / 100)


def descuadre_repetido(diferencias: list, turnos: int) -> bool:
    """ Diferencias de los cierres, del más reciente hacia atrás: los últimos `turnos` todos con diferencia """
    return len(diferencias) >= turnos and all(d for d in diferencias[:turnos])


def dejo_de_venderse(actual: float, promedio: float, existencia: int, pct: int, minimo: int) -> bool:
    """ Se vendía (promedio semanal ≥ mínimo), hay existencia y esta semana vendió menos del pct % de su promedio """
    return promedio >= minimo and existencia > 0 and actual < promedio * pct / 100


def anormal(actual: float, promedio: float, veces: int) -> bool:
    """ Descuentos manuales o anulaciones de un usuario: más de `veces` su promedio. Sin historia se compara contra 1 por semana
        (si no, quien nunca anulaba y de pronto anula mucho no aparecería) """
    return actual > max(promedio, 1) * veces


def perdidas_crecen(actual: int, promedio: float, minimo: int) -> bool:
    """ Producto buscado sin existencia al menos `minimo` veces en la semana, y más que su promedio """
    return actual >= minimo and actual > promedio


def umbrales(db, empresa_id) -> dict:
    defecto = PARAMETROS_EMPRESA["alertas_inteligentes"]
    valor = parametro(db, empresa_id, "alertas_inteligentes", defecto=defecto) or {}
    return {k: int(valor.get(k, v)) for k, v in defecto.items()}


def semana_iso(fecha) -> str:
    anio, semana, _ = fecha.isocalendar()
    return f"{anio}-S{semana:02d}"


def unidades_texto(n: int) -> str:
    return f"{n} {'unidad' if n == 1 else 'unidades'}"


def veces_texto(n: int) -> str:
    return f"{n} {'vez' if n == 1 else 'veces'}"


def promedio_texto(p: float) -> str:
    return f"{p:.1f}".replace(".", ",").replace(",0", "")


# ---------- Cálculo ----------

def normalizar_operativa(a: dict, sede) -> dict:
    """ Clase, sede (None si es de la empresa), clave estable, permiso y firma de una alerta operativa """
    a["clase"] = "operativa"
    sede_id = None if "sede" in a else sede.id
    a["sede_id"] = sede_id
    a["clave"] = f"op:{a['tipo']}:{sede_id or 'empresa'}" + (f":{a.pop('clave_extra')}" if "clave_extra" in a else "")
    a.pop("sede", None)
    if a.get("permiso"):
        a["datos"]["permiso"] = a.pop("permiso")
    a["datos"].setdefault("firma", str(sorted(a["datos"].items())))
    return a


class ServicioAlertas:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]

    def ventanas(self, ahora=None) -> dict:
        ahora = ahora or now()
        return {"ahora": ahora, "semana": ahora - timedelta(days=7), "previo": ahora - timedelta(days=7 + 7 * SEMANAS_PREVIAS)}

    def consulta(self, sql: str, params: dict):
        return self.db.execute(text(sql), {"e": self.empresa_id, **params}).all()

    # ----- Inteligentes -----

    def inteligentes(self, sede, ahora=None) -> list:
        u = umbrales(self.db, self.empresa_id)
        v = self.ventanas(ahora)
        semana = semana_iso(v["ahora"].date())
        p = {"s": sede.id, "a": v["ahora"], "w": v["semana"], "i": v["previo"]}
        alertas = []

        # Mermas por vencimiento (unidades; el valor a costo lo ve quien tiene ver.costos en Lotes)
        fila = self.consulta("""
            SELECT coalesce(sum(-m.unidades) FILTER (WHERE m.ocurrido_en >= :w), 0), coalesce(sum(-m.unidades) FILTER (WHERE m.ocurrido_en < :w), 0)
            FROM movimiento_inventario m JOIN ajuste a ON a.id = m.documento_id
            WHERE m.empresa_id = :e AND m.sede_id = :s AND m.tipo = 'merma' AND m.documento_tipo = 'ajuste' AND a.motivo_codigo = 'vencido'
              AND m.ocurrido_en >= :i AND m.ocurrido_en < :a""", p)[0]
        actual, promedio = int(fila[0]), int(fila[1]) / SEMANAS_PREVIAS
        if sube(actual, promedio, u["mermas_pct"]):
            alertas.append({
                "tipo": "mermas_suben", "clave": f"mermas:{sede.id}:{semana}", "nivel": "ambar",
                "titulo": f"Mermas por vencimiento suben {round((actual / promedio - 1) * 100)} %",
                "detalle": f"{unidades_texto(actual)} esta semana; el promedio de las 4 anteriores es {promedio_texto(promedio)}.",
                "accion": "Ver lotes", "ruta": "lotes", "consulta": {"filtro": "por_vencer"}, "datos": {"actual": actual, "promedio": promedio}})

        # Descuadres repetidos: misma caja o mismo cajero con diferencia en N cierres seguidos
        turnos = self.consulta("""
            SELECT t.id, t.caja_id, c.nombre, t.usuario_id, us.nombre FROM turno t JOIN caja c ON c.id = t.caja_id JOIN usuario us ON us.id = t.usuario_id
            WHERE t.empresa_id = :e AND t.sede_id = :s AND t.estado = 'cerrado' ORDER BY t.cerrado_en DESC LIMIT 300""", p)
        if turnos:
            from Class.Turno import Turno
            arqueos = Turno(self.db, self.ctx).arqueos_vigentes([t[0] for t in turnos])
            por_caja, por_cajero = {}, {}
            for turno_id, caja_id, caja, usuario_id, usuario in turnos:
                diferencia = sum(a.diferencia for a in arqueos.get(turno_id, []))
                por_caja.setdefault((caja_id, caja), []).append(diferencia)
                por_cajero.setdefault((usuario_id, usuario), []).append(diferencia)
            for grupo, (quien, nombre), diferencias in [("caja", k, d) for k, d in por_caja.items()] + [("cajero", k, d) for k, d in por_cajero.items()]:
                n = u["descuadres_turnos"]
                if descuadre_repetido(diferencias, n):
                    alertas.append({
                        "tipo": "descuadres", "clave": f"descuadres:{grupo}:{quien}", "nivel": "rojo",
                        "titulo": f"Descuadres repetidos en {nombre}" if grupo == "caja" else f"Descuadres repetidos de {nombre}",
                        "detalle": f"Diferencia en los últimos {n} cierres seguidos (suman ${sum(diferencias[:n]):,}).".replace(",", "."),
                        "accion": "Revisar turnos", "ruta": "turnos", "consulta": {"solo_diferencia": "1"},
                        "datos": {"grupo": grupo, "id": str(quien), "diferencias": diferencias[:n], "firma": str(diferencias[:n])}})

        # Producto que dejó de venderse (con existencia vendible y sin vencer)
        filas = self.consulta("""
            WITH vendido AS (
              SELECT vl.producto_id, sum(vl.unidades) FILTER (WHERE v.finalizada_en >= :w) AS semana,
                     sum(vl.unidades) FILTER (WHERE v.finalizada_en < :w) AS previo
              FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
              WHERE v.empresa_id = :e AND v.sede_id = :s AND v.estado IN ('finalizada', 'con_devolucion')
                AND v.finalizada_en >= :i AND v.finalizada_en < :a
              GROUP BY vl.producto_id),
            existencia AS (
              SELECT e.producto_id, sum(e.unidades) AS unidades FROM existencia e JOIN ubicacion u ON u.id = e.ubicacion_id JOIN lote l ON l.id = e.lote_id
              WHERE e.empresa_id = :e AND e.sede_id = :s AND u.vendible AND e.unidades > 0 AND (l.vence_en IS NULL OR l.vence_en >= :hoy)
              GROUP BY e.producto_id)
            SELECT p.id, p.nombre, coalesce(x.semana, 0), coalesce(x.previo, 0), coalesce(ex.unidades, 0)
            FROM vendido x JOIN producto p ON p.id = x.producto_id LEFT JOIN existencia ex ON ex.producto_id = x.producto_id
            WHERE coalesce(x.previo, 0) >= :minimo * 4""", {**p, "hoy": fecha_local(), "minimo": u["dejo_de_venderse_minimo"]})
        candidatos = []
        for producto_id, nombre, actual, previo, existencia in filas:
            promedio = int(previo) / SEMANAS_PREVIAS
            if dejo_de_venderse(int(actual), promedio, int(existencia), u["dejo_de_venderse_pct"], u["dejo_de_venderse_minimo"]):
                candidatos.append((promedio, producto_id, nombre, int(actual), int(existencia)))
        for promedio, producto_id, nombre, actual, existencia in sorted(candidatos, key=lambda c: c[0], reverse=True)[:MAX_POR_TIPO]:
            alertas.append({
                "tipo": "dejo_de_venderse", "clave": f"dejo:{sede.id}:{producto_id}:{semana}", "nivel": "ambar",
                "titulo": f"{nombre} dejó de venderse",
                "detalle": f"{unidades_texto(actual)} esta semana; vendía {promedio_texto(promedio)} por semana y hay {unidades_texto(existencia)}.",
                "accion": "Ver producto", "ruta": "productos", "consulta": {"p": str(producto_id)},
                "datos": {"producto_id": str(producto_id), "actual": actual, "promedio": promedio, "existencia": existencia}})

        # Descuentos manuales y anulaciones anormales, por usuario
        descuentos = self.consulta("""
            SELECT v.usuario_id, count(DISTINCT v.id) FILTER (WHERE v.finalizada_en >= :w), count(DISTINCT v.id) FILTER (WHERE v.finalizada_en < :w)
            FROM venta v JOIN venta_linea vl ON vl.venta_id = v.id
            WHERE v.empresa_id = :e AND v.sede_id = :s AND v.finalizada_en >= :i AND v.finalizada_en < :a AND vl.descuento > vl.descuento_promocion
            GROUP BY v.usuario_id""", p)
        anulaciones = self.consulta("""
            SELECT d.usuario_id, count(*) FILTER (WHERE d.creado_en >= :w), count(*) FILTER (WHERE d.creado_en < :w)
            FROM devolucion d WHERE d.empresa_id = :e AND d.sede_id = :s AND d.tipo = 'anulacion' AND d.creado_en >= :i AND d.creado_en < :a
            GROUP BY d.usuario_id""", p)
        usuarios = {}
        ids = {f[0] for f in descuentos} | {f[0] for f in anulaciones}
        if ids:
            usuarios = dict(self.consulta("SELECT id, nombre FROM usuario WHERE id = ANY(:ids)", {"ids": list(ids)}))
        for tipo, filas_tipo, nombre_tipo, accion in (("descuentos", descuentos, "descuentos manuales", "descuento"),
                                                      ("anulaciones", anulaciones, "anulaciones", "anulacion")):
            for usuario_id, actual, previo in filas_tipo:
                promedio = int(previo) / SEMANAS_PREVIAS
                if anormal(int(actual), promedio, u["descuentos_veces"]):
                    alertas.append({
                        "tipo": f"{tipo}_anormales", "clave": f"{tipo}:{sede.id}:{usuario_id}:{semana}", "nivel": "rojo",
                        "titulo": f"{nombre_tipo.capitalize()} fuera de lo normal: {usuarios.get(usuario_id, 'usuario')}",
                        "detalle": f"Ventas con {nombre_tipo} esta semana: {int(actual)}; su promedio es {promedio_texto(promedio)}."
                        if tipo == "descuentos" else f"{int(actual)} anulaciones esta semana; su promedio es {promedio_texto(promedio)}.",
                        "accion": "Ver auditoría", "ruta": "auditoria", "consulta": {"usuario_id": str(usuario_id)},
                        "datos": {"usuario_id": str(usuario_id), "actual": int(actual), "promedio": promedio, "firma": str(int(actual))}})

        # Ventas perdidas que crecen (producto buscado sin existencia)
        perdidas = self.consulta("""
            SELECT vp.producto_id, p.nombre, count(*) FILTER (WHERE vp.creado_en >= :w), count(*) FILTER (WHERE vp.creado_en < :w)
            FROM venta_perdida vp JOIN producto p ON p.id = vp.producto_id
            WHERE vp.empresa_id = :e AND vp.sede_id = :s AND vp.resultado IN ('nada', 'parcial') AND vp.creado_en >= :i AND vp.creado_en < :a
            GROUP BY vp.producto_id, p.nombre""", p)
        candidatos = []
        for producto_id, nombre, actual, previo in perdidas:
            promedio = int(previo) / SEMANAS_PREVIAS
            if perdidas_crecen(int(actual), promedio, u["ventas_perdidas_minimo"]):
                candidatos.append((int(actual), producto_id, nombre, promedio))
        for actual, producto_id, nombre, promedio in sorted(candidatos, key=lambda c: c[0], reverse=True)[:MAX_POR_TIPO]:
            alertas.append({
                "tipo": "ventas_perdidas", "clave": f"perdidas:{sede.id}:{producto_id}:{semana}", "nivel": "ambar",
                "titulo": f"Piden {nombre} y no hay",
                "detalle": f"Se dejó de vender {veces_texto(actual)} esta semana; el promedio es {promedio_texto(promedio)}.",
                "accion": "Armar pedido", "ruta": "compras", "consulta": {"sugerido": "1"},
                "datos": {"producto_id": str(producto_id), "actual": actual, "promedio": promedio, "firma": str(actual)}})
        for a in alertas:
            a["clase"] = "inteligente"
        return alertas

    # ----- Operativas -----

    def operativas(self, sede, inventario: dict = None) -> list:
        """ inventario: lo que ya calculó el tablero (agotados y bajo el mínimo), para no repetir la consulta """
        hoy = fecha_local()
        alertas = []
        semaforo = parametro(self.db, self.empresa_id, "semaforo_vencimiento", defecto=PARAMETROS_EMPRESA["semaforo_vencimiento"])
        vencidos, rojos = self.consulta("""
            SELECT count(DISTINCT l.id) FILTER (WHERE l.vence_en < :hoy), count(DISTINCT l.id) FILTER (WHERE l.vence_en >= :hoy)
            FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id
            WHERE e.empresa_id = :e AND e.sede_id = :s AND e.unidades > 0 AND u.vendible AND l.vence_en IS NOT NULL AND l.vence_en - :hoy <= :rojo""",
                                        {"s": sede.id, "hoy": hoy, "rojo": int(semaforo.get("rojo_dias", 30))})[0]
        if vencidos:
            alertas.append({"tipo": "lotes_vencidos", "nivel": "rojo", "titulo": f"{vencidos} {'lote vencido' if vencidos == 1 else 'lotes vencidos'} en exhibición",
                            "detalle": "No se pueden vender: pásalos a cuarentena o regístralos como merma.", "accion": "Ver lotes",
                            "ruta": "lotes", "consulta": {"filtro": "vencidos"}, "datos": {"lotes": vencidos}})
        if rojos:
            alertas.append({"tipo": "lotes_por_vencer", "nivel": "ambar",
                            "titulo": f"{rojos} {'lote vence' if rojos == 1 else 'lotes vencen'} en {int(semaforo.get('rojo_dias', 30))} días o menos",
                            "detalle": "Muévelos primero o ponles una liquidación.", "accion": "Ver lotes", "ruta": "lotes",
                            "consulta": {"filtro": "por_vencer"}, "datos": {"lotes": rojos}})
        if inventario:
            if inventario["agotados"]:
                alertas.append({"tipo": "agotados", "nivel": "rojo", "titulo": f"{inventario['agotados']} {'producto agotado' if inventario['agotados'] == 1 else 'productos agotados'}",
                                "detalle": "Tienen mínimo o se dejaron de vender por falta de existencia.", "accion": "Armar pedido",
                                "ruta": "compras", "consulta": {"sugerido": "1"}, "datos": {"productos": inventario["agotados"]}})
            if inventario["bajo_minimo"]:
                alertas.append({"tipo": "bajo_minimo", "nivel": "ambar", "titulo": f"{inventario['bajo_minimo']} bajo el mínimo",
                                "detalle": "Aún hay existencia, pero llegaron al mínimo.", "accion": "Armar pedido", "ruta": "compras",
                                "consulta": {"sugerido": "1"}, "datos": {"productos": inventario["bajo_minimo"]}})
        dias = int((parametro(self.db, self.empresa_id, "alerta_vencimiento_dias", defecto=PARAMETROS_EMPRESA["alerta_vencimiento_dias"]) or {}).get("valor", 90))
        invima = self.consulta("""
            SELECT count(*) FILTER (WHERE registro_invima_vence < :hoy), count(*) FROM producto
            WHERE empresa_id = :e AND activo AND registro_invima_vence IS NOT NULL AND registro_invima_vence - :hoy <= :dias""", {"hoy": hoy, "dias": dias})[0]
        if invima[1]:
            alertas.append({"tipo": "invima", "nivel": "rojo" if invima[0] else "ambar", "sede": None,
                            "titulo": f"{invima[1]} {'registro INVIMA vence' if invima[1] == 1 else 'registros INVIMA vencen'} en {dias} días o menos",
                            "detalle": f"{invima[0]} ya vencido{'s' if invima[0] != 1 else ''}." if invima[0] else "Pide al proveedor el registro renovado.",
                            "accion": "Ver productos", "ruta": "productos", "consulta": {}, "datos": {"productos": invima[1]}})
        # Las de la empresa se calculan siempre (no según quién abre el tablero); al mostrarlas se filtran por permiso
        from Class.Facturacion import Facturacion
        f = Facturacion(self.db, self.ctx).calcular_alertas()
        if f["contingencia"]["documentos"]:
            n = f["contingencia"]["documentos"]
            alertas.append({"tipo": "sin_transmitir", "nivel": "rojo" if f["contingencia"]["alarma"] else "ambar", "sede": None,
                            "titulo": f"{n} {'documento sin transmitir' if n == 1 else 'documentos sin transmitir'} a la DIAN",
                            "detalle": "Se reintentan solos; revisa la conexión del proveedor tecnológico.", "accion": "Ver facturación",
                            "ruta": "config-facturacion", "consulta": {}, "datos": {"documentos": n}, "permiso": "facturacion.ver"})
        if f["rechazados"]:
            alertas.append({"tipo": "rechazados", "nivel": "rojo", "sede": None, "titulo": f"{f['rechazados']} rechazado{'s' if f['rechazados'] != 1 else ''} por la DIAN",
                            "detalle": "Corrígelos y vuelve a enviarlos.", "accion": "Ver facturación", "ruta": "config-facturacion",
                            "consulta": {}, "datos": {"documentos": f["rechazados"]}, "permiso": "facturacion.ver"})
        for r in f["rangos"]:
            alertas.append({"tipo": "numeracion", "nivel": "rojo" if "cargue" in r["alerta"] else "ambar", "sede": None,
                            "clave_extra": r["numeracion"], "titulo": f"Numeración {r['numeracion']}", "detalle": r["alerta"],
                            "accion": "Ver numeraciones", "ruta": "config-facturacion", "consulta": {}, "datos": {"firma": r["alerta"]}, "permiso": "facturacion.ver"})
        from Class.Cartera import Cartera
        mora = [f for f in Cartera(self.db, self.ctx).filas_pagar({}) if f["saldo"] > 0 and f["estado"] == "en_mora"]
        if mora:
            alertas.append({"tipo": "pagos_mora", "nivel": "rojo", "sede": None,
                            "titulo": f"{len(mora)} {'factura' if len(mora) == 1 else 'facturas'} de proveedor en mora",
                            "detalle": f"Suman ${sum(f['saldo'] for f in mora):,}.".replace(",", "."), "accion": "Ver por pagar",
                            "ruta": "cartera", "consulta": {"filtro": "en_mora"}, "datos": {"facturas": len(mora)}, "permiso": "cartera.ver"})
        from Class.Credito import Credito
        mora, _ = Credito(self.db, self.ctx).filas({})
        mora = [f for f in mora if f["estado"] == "en_mora"]
        if mora:
            alertas.append({"tipo": "cobros_mora", "nivel": "ambar", "sede": None,
                            "titulo": f"{len(mora)} {'crédito' if len(mora) == 1 else 'créditos'} de clientes en mora",
                            "detalle": f"Suman ${sum(f['saldo'] for f in mora):,}.".replace(",", "."), "accion": "Ver créditos",
                            "ruta": "creditos", "consulta": {"filtro": "en_mora"}, "datos": {"creditos": len(mora)}, "permiso": "creditos.ver"})
        # Controlados y demás grupos de libro (F4-01 tarea 2.7): diferencia en conteo, conteo vencido y periodo sin cerrar
        from Class.LibroControlado import LibroControlado
        alertas += LibroControlado(self.db, self.ctx).alertas(sede)
        # Temperatura y humedad (F4-01 tarea 3.4): toma pendiente pasada la hora más el margen y lecturas fuera de rango hoy
        from Class.Temperatura import Temperatura
        alertas += Temperatura(self.db, self.ctx).alertas(sede)
        # SISMED (F4-01 bloque 4): el último periodo terminado sin archivos generados
        from Class.Sismed import Sismed
        alertas += Sismed(self.db, self.ctx).alertas()
        for a in alertas:
            normalizar_operativa(a, sede)
        return alertas

    # ---------- Sincronización ----------

    def guardar(self, vigentes: list, momento) -> set:
        claves = set()
        for a in vigentes:
            a["datos"].setdefault("firma", a["clave"])
            claves.add(a["clave"])
            campos = {k: a.get(k) for k in ("sede_id", "clase", "tipo", "nivel", "titulo", "detalle", "accion", "ruta", "consulta", "datos")}
            self.db.execute(insert(AlertaModel).values(id=nuevo_id(), empresa_id=self.empresa_id,
                                                       clave=a["clave"], estado="nueva", creado_en=momento, actualizado_en=momento, **campos)
                            .on_conflict_do_nothing(constraint="uq_alerta_clave"))
            alerta = self.db.query(AlertaModel).filter(AlertaModel.empresa_id == self.empresa_id, AlertaModel.clave == a["clave"]).one()
            cambio = (alerta.datos or {}).get("firma") != a["datos"]["firma"]
            if alerta.estado == "resuelta" and (alerta.resuelta_por is None or cambio):
                alerta.estado, alerta.resuelta_en, alerta.resuelta_por = "nueva", None, None
            elif alerta.estado == "vista" and cambio:
                alerta.estado = "nueva"
            for k, valor in campos.items():
                setattr(alerta, k, valor)
            alerta.actualizado_en = momento
        return claves

    def reemplazar(self, sede, tipos: list, vigentes: list) -> None:
        """ Actualiza solo las alertas operativas de esos tipos (por ejemplo, al registrar una toma de temperatura), sin esperar
            la sincronización completa """
        momento = now()
        for a in vigentes:
            normalizar_operativa(a, sede)
        claves = self.guardar(vigentes, momento)
        abiertas = self.db.query(AlertaModel).filter(AlertaModel.empresa_id == self.empresa_id, AlertaModel.estado != "resuelta",
                                                     AlertaModel.sede_id == sede.id, AlertaModel.tipo.in_(tipos)).all()
        for alerta in abiertas:
            if alerta.clave not in claves:
                alerta.estado, alerta.resuelta_en, alerta.resuelta_por, alerta.actualizado_en = "resuelta", momento, None, momento
        self.db.commit()

    def sincronizar(self, sede, inventario: dict = None, forzar: bool = False) -> None:
        """ Guarda las alertas vigentes y resuelve las que ya no aplican. Se hace al abrir el tablero, como mucho cada 5 minutos
            por sede (el cálculo de las inteligentes mira 5 semanas de ventas) """
        llave = (str(self.empresa_id), str(sede.id))
        if not forzar and reloj.monotonic() - _ultima.get(llave, -REFRESCO_SEGUNDOS) < REFRESCO_SEGUNDOS:
            return
        vigentes = self.operativas(sede, inventario) + self.inteligentes(sede)
        for a in vigentes:
            a.setdefault("sede_id", sede.id)
        momento = now()
        claves = self.guardar(vigentes, momento)
        # Lo que ya no aplica en esta sede (y lo de la empresa) lo resuelve el sistema
        abiertas = self.db.query(AlertaModel).filter(AlertaModel.empresa_id == self.empresa_id, AlertaModel.estado != "resuelta",
                                                     (AlertaModel.sede_id == sede.id) | AlertaModel.sede_id.is_(None)).all()
        for alerta in abiertas:
            if alerta.clave not in claves:
                alerta.estado, alerta.resuelta_en, alerta.resuelta_por, alerta.actualizado_en = "resuelta", momento, None, momento
        self.db.commit()
        _ultima[llave] = reloj.monotonic()

    def abiertas(self, sede_id) -> list:
        """ Las de la sede y las de la empresa, sin las que piden un permiso que el usuario no tiene; primero lo rojo """
        permisos = self.ctx.get("permisos") or {}
        alertas = self.db.query(AlertaModel).filter(AlertaModel.empresa_id == self.empresa_id, AlertaModel.estado != "resuelta",
                                                    (AlertaModel.sede_id == sede_id) | AlertaModel.sede_id.is_(None)).order_by(
            AlertaModel.creado_en.desc()).all()
        alertas = [a for a in alertas if not (a.datos or {}).get("permiso") or permisos.get(a.datos["permiso"])]
        return sorted(alertas, key=lambda a: NIVELES.index(a.nivel))


def olvidar_sincronizacion() -> None:
    """ Para las pruebas: la próxima apertura del tablero recalcula """
    _ultima.clear()
