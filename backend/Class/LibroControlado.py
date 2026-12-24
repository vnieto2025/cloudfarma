"""
Libro de movimientos de controlados y de los demás grupos de libro (F4-01 bloque 2; 11-10 RN-CTR-03 y RN-CTR-05).

- El libro **se calcula** desde movimiento_inventario: saldo inicial, entradas, salidas y saldo por producto. No hay una tabla
  que se edite a mano. Los traslados entre ubicaciones de la misma sede no son movimientos del libro (no cambian el saldo).
- **Cierre por periodo** (mensual por defecto; libro_cierre_meses [POR VERIFICAR P-03]): libro_cierre guarda los saldos y la
  huella del contenido. Es de solo inserción y los cierres van seguidos. Un periodo cerrado no cambia: lo que se registra
  después con fecha de ese periodo (una venta sin conexión, por ejemplo) entra al libro en la fecha en que se registró, con nota.
- **Saldos y conteo**: saldo en sistema, último conteo físico y su diferencia. Una diferencia en un producto con libro pide
  motivo al cerrar el conteo y queda como alerta hasta que otro conteo cuadre.
"""
import hashlib
import json
from calendar import monthrange
from datetime import date, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, to_local, DEFAULT_TIMEZONE
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.formulas import descifrar_json
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils import idempotencia
from Querys.base import Querys
from Class.Controlado import Controlado, CONTROLADOS, enmascarar
from Class.Gasto import inicio_dia
from Models.libro_cierre_model import LibroCierreModel
from Models.devolucion_model import MOTIVOS_DEVOLUCION
from Models.usuario_model import UsuarioModel

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MAX_MOVIMIENTOS = 5000
MAX_PERIODOS = 24

CONCEPTOS = {
    "carga_inicial": "Saldo cargado", "compra": "Compra", "devolucion_venta": "Devolución del cliente", "traslado_entrada": "Traslado recibido",
    "ajuste_positivo": "Ajuste", "anulacion": "Traslado anulado", "venta": "Dispensación", "devolucion_proveedor": "Devolución al proveedor",
    "traslado_salida": "Traslado enviado", "ajuste_negativo": "Ajuste", "merma": "Merma",
}

# Columnas que puede llevar el libro en PDF y Excel. La plantilla (parámetro libro_plantilla) elige cuáles y en qué orden, sin
# tocar código, hasta tener el formato oficial [POR VERIFICAR P-03]. (título, ancho en el PDF)
COLUMNAS_LIBRO = {
    "fecha": ("Fecha", 10), "producto": ("Medicamento", 15), "concepto": ("Concepto", 11), "documento": ("Documento", 12),
    "detalle": ("Detalle", 30), "lote": ("Lote", 8), "entradas": ("Entradas", 7), "salidas": ("Salidas", 7), "saldo": ("Saldo", 7),
    "usuario": ("Registró", 10),
}
NUMERICAS = {"entradas", "salidas", "saldo"}


def periodo_de(fecha: date, meses: int) -> tuple:
    """ Periodo de cierre que contiene la fecha: bloques de `meses` desde enero (1, 2, 3, 4, 6 o 12) """
    inicio = ((fecha.month - 1) // meses) * meses + 1
    fin = inicio + meses - 1
    return date(fecha.year, inicio, 1), date(fecha.year, fin, monthrange(fecha.year, fin)[1])


def etiqueta_periodo(desde: date, hasta: date) -> str:
    if desde.day == 1 and hasta == date(hasta.year, hasta.month, monthrange(hasta.year, hasta.month)[1]):
        if (desde.year, desde.month) == (hasta.year, hasta.month):
            return f"{MESES[desde.month - 1].capitalize()} {desde.year}"
        if desde.year == hasta.year:
            return f"{MESES[desde.month - 1].capitalize()} a {MESES[hasta.month - 1]} {desde.year}"
    return f"{desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"


def huella_cierre(contenido: dict) -> str:
    return hashlib.sha256(json.dumps(contenido, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()


def plural(n: int, unidad: str) -> str:
    unidad = unidad or "unidad"
    if n == 1 or n == -1:
        return f"{n} {unidad}"
    return f"{n} {unidad}es" if unidad[-1] in "dlnr" else f"{n} {unidad}s"


class LibroControlado:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]
        self.tools = Tools()
        self.querys = Querys(db, ctx)
        self.controlado = Controlado(db, ctx)

    # ---------- Parámetros ----------

    def valor(self, clave: str):
        defecto = PARAMETROS_EMPRESA[clave]
        return (parametro(self.db, self.empresa_id, clave, defecto=defecto) or defecto).get("valor", defecto.get("valor"))

    def meses(self) -> int:
        return int(self.valor("libro_cierre_meses") or 1)

    def plantilla(self) -> dict:
        defecto = PARAMETROS_EMPRESA["libro_plantilla"]
        valor = parametro(self.db, self.empresa_id, "libro_plantilla", defecto=defecto) or defecto
        columnas = [c for c in valor.get("columnas") or [] if c in COLUMNAS_LIBRO] or defecto["columnas"]
        return {"titulo": valor.get("titulo") or defecto["titulo"], "columnas": columnas, "pie": valor.get("pie") or ""}

    # ---------- Grupo y periodo ----------

    def grupo(self, valor) -> dict:
        nombre = clean_text(valor) or CONTROLADOS
        for g in self.controlado.grupos_de_libro():
            if g["clave"].lower() == nombre.lower():
                return g
        raise CustomException("Ese grupo de libro no existe.", 404)

    @staticmethod
    def filtro_grupo(grupo: dict) -> str:
        return "p.tipo_venta = 'controlado'" if grupo["clave"] == CONTROLADOS else "lower(p.libro_grupo) = lower(:g)"

    def cierres(self, sede_id, grupo: dict) -> list:
        return self.querys.scoped(LibroCierreModel).filter(LibroCierreModel.sede_id == sede_id, LibroCierreModel.grupo == grupo["clave"]).order_by(
            LibroCierreModel.desde).all()

    def primer_movimiento(self, sede_id, grupo: dict):
        fecha = self.db.execute(text(f"""
            SELECT min(m.ocurrido_en) FROM movimiento_inventario m JOIN producto p ON p.id = m.producto_id
            WHERE m.empresa_id = :e AND m.sede_id = :s AND {self.filtro_grupo(grupo)}"""),
                                {"e": self.empresa_id, "s": sede_id, "g": grupo["clave"]}).scalar()
        return to_local(fecha).date() if fecha else None

    def lista_periodos(self, sede_id, grupo: dict) -> list:
        """ Del más reciente al más antiguo: los abiertos (en curso o por cerrar) y los cerrados """
        meses, hoy = self.meses(), fecha_local()
        cierres = self.cierres(sede_id, grupo)
        if cierres:
            inicio = cierres[-1].hasta + timedelta(days=1)
        else:
            inicio = periodo_de(self.primer_movimiento(sede_id, grupo) or hoy, meses)[0]
        abiertos = []
        desde = inicio
        while desde <= hoy:
            hasta = periodo_de(desde, meses)[1]
            abiertos.append({"desde": desde, "hasta": hasta, "estado": "en_curso" if hasta >= hoy else "por_cerrar"})
            desde = hasta + timedelta(days=1)
        abiertos = abiertos[-MAX_PERIODOS:]
        # Se cierran en orden: el primero abierto, o cualquiera si aún no hay cierres (la droguería empieza su libro ahí)
        for i, p in enumerate(abiertos):
            p["puede_cerrar"] = p["estado"] == "por_cerrar" and (i == 0 or not cierres)
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({c.cerrado_por for c in cierres} or {None})).all()}
        cerrados = [{"desde": c.desde, "hasta": c.hasta, "estado": "cerrado", "puede_cerrar": False,
                     "cierre": {"id": c.id, "cerrado_en": c.creado_en, "cerrado_por": usuarios.get(c.cerrado_por), "huella": c.huella,
                                "nota": c.nota, "movimientos": c.movimientos}} for c in cierres[-MAX_PERIODOS:]]
        periodos = list(reversed(cerrados + abiertos))
        for p in periodos:
            p["etiqueta"] = etiqueta_periodo(p["desde"], p["hasta"])
        return periodos

    def periodo_pedido(self, sede_id, grupo: dict, desde_texto) -> dict:
        periodos = self.lista_periodos(sede_id, grupo)
        if not desde_texto:
            return next(p for p in periodos if p["estado"] != "cerrado") if any(p["estado"] != "cerrado" for p in periodos) else periodos[0]
        desde = date.fromisoformat(str(desde_texto)[:10])
        for p in periodos:
            if p["desde"] == desde:
                return p
        # Un periodo anterior al primer cierre (o más viejo que la lista): se calcula igual, sin cierre
        meses = self.meses()
        inicio, hasta = periodo_de(desde, meses)
        if inicio != desde or desde > fecha_local():
            raise CustomException("Ese periodo no existe.", 404)
        return {"desde": desde, "hasta": hasta, "estado": "sin_libro", "puede_cerrar": False, "etiqueta": etiqueta_periodo(desde, hasta)}

    # ---------- Cálculo ----------

    def sql_movimientos(self, grupo: dict, producto: bool) -> str:
        """ Movimientos del grupo en la sede con su fecha en el libro: la del movimiento, o la de su registro si su periodo ya
            estaba cerrado cuando se registró """
        return f"""
            SELECT m.id, m.producto_id, p.nombre AS producto, p.unidad_minima, m.tipo, m.unidades, m.documento_tipo, m.documento_id,
                   m.motivo, l.numero AS lote, m.ocurrido_en, m.creado_en, us.nombre AS usuario,
                   CASE WHEN c.id IS NULL THEN m.ocurrido_en ELSE m.creado_en END AS fecha_libro, c.desde AS cierre_desde
            FROM movimiento_inventario m
            JOIN producto p ON p.id = m.producto_id
            JOIN lote l ON l.id = m.lote_id
            LEFT JOIN usuario us ON us.id = m.usuario_id
            LEFT JOIN LATERAL (
                SELECT c.id, c.desde FROM libro_cierre c
                WHERE c.empresa_id = m.empresa_id AND c.sede_id = m.sede_id AND c.grupo = :clave
                  AND m.ocurrido_en >= (c.desde::timestamp AT TIME ZONE :tz) AND m.ocurrido_en < ((c.hasta + 1)::timestamp AT TIME ZONE :tz)
                  AND m.creado_en > c.creado_en
                LIMIT 1) c ON true
            WHERE m.empresa_id = :e AND m.sede_id = :s AND {self.filtro_grupo(grupo)}{' AND m.producto_id = :p' if producto else ''}
              AND NOT (m.documento_tipo = 'traslado' AND EXISTS (
                  SELECT 1 FROM traslado t JOIN ubicacion o ON o.id = t.origen_ubicacion_id JOIN ubicacion d ON d.id = t.destino_ubicacion_id
                  WHERE t.id = m.documento_id AND o.sede_id = d.sede_id))"""

    def calcular(self, sede_id, grupo: dict, desde: date, hasta: date, producto_id=None, detalle=True) -> dict:
        params = {"e": self.empresa_id, "s": sede_id, "g": grupo["clave"], "clave": grupo["clave"], "tz": DEFAULT_TIMEZONE,
                  "p": producto_id, "d": inicio_dia(desde), "h": inicio_dia(hasta + timedelta(days=1))}
        base = self.sql_movimientos(grupo, producto_id is not None)
        iniciales = {f[0]: (f[1], f[2], int(f[3])) for f in self.db.execute(text(f"""
            SELECT x.producto_id, x.producto, x.unidad_minima, sum(x.unidades) FROM ({base}) x WHERE x.fecha_libro < :d
            GROUP BY x.producto_id, x.producto, x.unidad_minima"""), params).all()}
        filas = self.db.execute(text(f"""
            SELECT * FROM ({base}) x WHERE x.fecha_libro >= :d AND x.fecha_libro < :h
            ORDER BY x.producto, x.producto_id, x.fecha_libro, x.creado_en, x.id LIMIT {MAX_MOVIMIENTOS + 1}"""), params).mappings().all()
        if len(filas) > MAX_MOVIMIENTOS:
            raise CustomException("El periodo tiene demasiados movimientos para mostrarlos juntos: elige un producto.")
        documentos = self.documentos(filas) if detalle else {}
        productos = {}
        for pid, (nombre, unidad, inicial) in iniciales.items():
            productos[pid] = {"producto_id": pid, "producto": nombre, "unidad": unidad, "inicial": inicial, "entradas": 0, "salidas": 0,
                              "dispensaciones": 0, "final": inicial, "movimientos": []}
        ids = []
        for f in filas:
            ids.append(str(f["id"]))
            p = productos.setdefault(f["producto_id"], {"producto_id": f["producto_id"], "producto": f["producto"], "unidad": f["unidad_minima"],
                                                        "inicial": 0, "entradas": 0, "salidas": 0, "dispensaciones": 0, "final": 0, "movimientos": []})
            u = int(f["unidades"])
            if u > 0:
                p["entradas"] += u
            else:
                p["salidas"] += -u
                if f["tipo"] == "venta":
                    p["dispensaciones"] += -u
            p["final"] += u
            if detalle:
                doc = documentos.get((f["documento_tipo"], f["documento_id"], f["producto_id"])) or documentos.get((f["documento_tipo"], f["documento_id"])) or {}
                concepto = CONCEPTOS.get(f["tipo"], f["tipo"])
                if f["tipo"] in ("ajuste_positivo", "ajuste_negativo") and doc.get("conteo"):
                    concepto = "Ajuste por conteo"
                if f["tipo"] == "devolucion_venta" and doc.get("anulacion"):
                    concepto = "Venta anulada"
                nota = None
                if f["cierre_desde"]:
                    nota = (f"Ocurrió el {to_local(f['ocurrido_en']):%d/%m/%Y} y se registró el {to_local(f['creado_en']):%d/%m/%Y}, con el periodo "
                            f"ya cerrado: entra en este periodo.")
                p["movimientos"].append({
                    "id": f["id"], "fecha": f["fecha_libro"], "ocurrido_en": f["ocurrido_en"], "nota": nota, "concepto": concepto, "tipo": f["tipo"],
                    "documento": doc.get("documento") or "", "documento_tipo": f["documento_tipo"], "documento_id": f["documento_id"],
                    "detalle": (f["motivo"] if f["tipo"] == "merma" and f["motivo"] else doc.get("detalle")) or f["motivo"] or "", "lote": f["lote"], "entrada": u if u > 0 else 0, "salida": -u if u < 0 else 0,
                    "saldo": p["final"], "usuario": f["usuario"]})
        lista = sorted(productos.values(), key=lambda x: (x["producto"].lower(), str(x["producto_id"])))
        return {"productos": [p for p in lista if p["inicial"] or p["entradas"] or p["salidas"] or p["final"]], "ids": sorted(ids)}

    def documentos(self, filas) -> dict:
        """ Texto del documento de origen de cada movimiento (enlace en la pantalla) """
        por_tipo = {}
        for f in filas:
            por_tipo.setdefault(f["documento_tipo"], set()).add(f["documento_id"])
        resultado = {}

        def consulta(sql, ids):
            return self.db.execute(text(sql), {"ids": list(ids), "e": self.empresa_id}).all()

        if por_tipo.get("venta"):
            for venta_id, producto_id, numero, medico, registro, cifrado in consulta("""
                    SELECT f.venta_id, fl.producto_id, f.numero, m.nombre, m.registro_profesional, f.paciente_cifrado
                    FROM formula f JOIN formula_linea fl ON fl.formula_id = f.id JOIN medico m ON m.id = f.medico_id
                    WHERE f.empresa_id = :e AND f.venta_id = ANY(:ids)""", por_tipo["venta"]):
                paciente = descifrar_json(cifrado)
                resultado[("venta", venta_id, producto_id)] = {
                    "documento": f"Fórmula N.º {numero}" if numero else "Fórmula",
                    "detalle": f"{paciente.get('tipo_documento') or 'CC'} {enmascarar(paciente.get('documento'), 4)} · {medico} · Reg. {enmascarar(registro, 3)}"}
            for venta_id in por_tipo["venta"]:
                resultado.setdefault(("venta", venta_id), {"documento": "Venta", "detalle": "Sin fórmula registrada"})
        if por_tipo.get("compra"):
            for compra_id, numero, proveedor in consulta("""
                    SELECT c.id, c.factura_numero, pr.nombre FROM compra c JOIN proveedor pr ON pr.id = c.proveedor_id
                    WHERE c.empresa_id = :e AND c.id = ANY(:ids)""", por_tipo["compra"]):
                resultado[("compra", compra_id)] = {"documento": f"Factura {numero}", "detalle": proveedor}
        if por_tipo.get("devolucion"):
            for dev_id, tipo, motivo, observacion in consulta("SELECT id, tipo, motivo, observacion FROM devolucion WHERE empresa_id = :e AND id = ANY(:ids)",
                                                              por_tipo["devolucion"]):
                texto = MOTIVOS_DEVOLUCION.get(motivo, motivo or "") + (f": {observacion}" if observacion else "")
                resultado[("devolucion", dev_id)] = {"documento": "Anulación" if tipo == "anulacion" else "Devolución", "detalle": texto,
                                                     "anulacion": tipo == "anulacion"}
        if por_tipo.get("devolucion_proveedor"):
            from Models.devolucion_proveedor_model import MOTIVOS_DEVOLUCION_PROVEEDOR
            for dev_id, motivo, proveedor in consulta("""
                    SELECT d.id, d.motivo, pr.nombre FROM devolucion_proveedor d JOIN proveedor pr ON pr.id = d.proveedor_id
                    WHERE d.empresa_id = :e AND d.id = ANY(:ids)""", por_tipo["devolucion_proveedor"]):
                resultado[("devolucion_proveedor", dev_id)] = {"documento": "Devolución al proveedor", "detalle": f"{proveedor} · {MOTIVOS_DEVOLUCION_PROVEEDOR.get(motivo, motivo)}"}
        if por_tipo.get("ajuste"):
            from Class.Operaciones import MOTIVOS_POSITIVOS, MOTIVOS_NEGATIVOS, MOTIVOS_MERMA
            motivos = {**MOTIVOS_MERMA, **MOTIVOS_NEGATIVOS, **MOTIVOS_POSITIVOS, "carga_inicial": "Carga inicial"}
            for ajuste_id, tipo, codigo, observacion in consulta("SELECT id, tipo, motivo_codigo, observacion FROM ajuste WHERE empresa_id = :e AND id = ANY(:ids)",
                                                                 por_tipo["ajuste"]):
                texto = motivos.get(codigo, codigo or "") + (f" · {observacion}" if observacion else "")
                resultado[("ajuste", ajuste_id)] = {"documento": {"merma": "Merma", "carga_inicial": "Carga inicial"}.get(tipo, "Ajuste"),
                                                    "detalle": texto, "conteo": codigo == "error_conteo"}
        if por_tipo.get("traslado"):
            for t_id, origen, destino in consulta("""
                    SELECT t.id, so.nombre, sd.nombre FROM traslado t JOIN ubicacion o ON o.id = t.origen_ubicacion_id JOIN sede so ON so.id = o.sede_id
                    JOIN ubicacion d ON d.id = t.destino_ubicacion_id JOIN sede sd ON sd.id = d.sede_id WHERE t.empresa_id = :e AND t.id = ANY(:ids)""",
                                                  por_tipo["traslado"]):
                resultado[("traslado", t_id)] = {"documento": "Traslado", "detalle": f"De {origen} a {destino}"}
        return resultado

    # ---------- Libro ----------

    def libro(self, data: dict):
        sede = self.controlado.sede_de(data.get("sede_id"))
        grupo = self.grupo(data.get("grupo"))
        periodo = self.periodo_pedido(sede.id, grupo, data.get("desde"))
        producto_id = como_uuid(data.get("producto_id"))
        detalle = data.get("detalle") is not False
        calculo = self.calcular(sede.id, grupo, periodo["desde"], periodo["hasta"], producto_id, detalle)
        productos = calculo["productos"]
        integro = None
        if periodo["estado"] == "cerrado":
            # Lo guardado manda; se comprueba que el kardex siga diciendo lo mismo
            cierre = self.db.get(LibroCierreModel, periodo["cierre"]["id"])
            if producto_id is None:
                integro = self.huella(sede.id, grupo, periodo, calculo) == cierre.huella
            guardados = {str(s["producto_id"]): s for s in cierre.saldos}
            for p in productos:
                g = guardados.get(str(p["producto_id"]))
                if g:
                    p.update({k: g[k] for k in ("inicial", "entradas", "salidas", "final")})
        if producto_id:
            conteos = self.ultimos_conteos(sede.id, [producto_id])
            for p in productos:
                p["conteo"] = conteos.get(p["producto_id"])
        return self.tools.output(200, "Libro de movimientos.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "grupo": grupo, "periodo": periodo, "productos": productos, "integro": integro,
            "periodos": self.lista_periodos(sede.id, grupo), "meses": self.meses(),
            "todos": [{"producto_id": f[0], "producto": f[1]} for f in self.productos_con_libro(sede.id, grupo)],
        })

    def periodos(self, data: dict):
        sede = self.controlado.sede_de(data.get("sede_id"))
        grupo = self.grupo(data.get("grupo"))
        return self.tools.output(200, "Periodos del libro.", self.lista_periodos(sede.id, grupo))

    def saldos_de(self, calculo: dict) -> list:
        return [{"producto_id": str(p["producto_id"]), "producto": p["producto"], "unidad": p["unidad"], "inicial": p["inicial"],
                 "entradas": p["entradas"], "salidas": p["salidas"], "final": p["final"]} for p in calculo["productos"]]

    def huella(self, sede_id, grupo: dict, periodo: dict, calculo: dict) -> str:
        return huella_cierre({"sede": str(sede_id), "grupo": grupo["clave"], "desde": periodo["desde"].isoformat(),
                              "hasta": periodo["hasta"].isoformat(), "saldos": self.saldos_de(calculo), "movimientos": calculo["ids"]})

    def cerrar(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/controlado/cerrar_libro", data)
        if guardada:
            return guardada
        sede = self.controlado.sede_de(data.get("sede_id"))
        grupo = self.grupo(data.get("grupo"))
        # Un cierre a la vez por sede y grupo
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"libro:{self.empresa_id}:{sede.id}:{grupo['clave']}"})
        desde = date.fromisoformat(str(data["desde"])[:10])
        periodos = self.lista_periodos(sede.id, grupo)
        periodo = next((p for p in periodos if p["desde"] == desde), None)
        if periodo and periodo["estado"] == "cerrado":
            raise CustomException(f"El libro de {periodo['etiqueta'].lower()} ya está cerrado.", 409)
        if not periodo or periodo["estado"] == "en_curso":
            raise CustomException("Ese periodo aún no termina: se cierra a partir del día siguiente a su último día.", 409)
        if not periodo["puede_cerrar"]:
            pendiente = next(p for p in reversed(periodos) if p["estado"] == "por_cerrar")
            raise CustomException(f"Cierra primero {pendiente['etiqueta'].lower()}: los periodos se cierran en orden.", 409)
        calculo = self.calcular(sede.id, grupo, periodo["desde"], periodo["hasta"], detalle=False)
        nota = clean_text(data.get("nota"))
        cierre = LibroCierreModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede.id, "grupo": grupo["clave"],
                                   "desde": periodo["desde"], "hasta": periodo["hasta"], "saldos": self.saldos_de(calculo),
                                   "movimientos": len(calculo["ids"]), "huella": self.huella(sede.id, grupo, periodo, calculo), "nota": nota,
                                   "cerrado_por": self.ctx["usuario_id"]})
        self.db.add(cierre)
        self.db.flush()
        self.querys.audit("controlados.libro.cerrar", "libro_cierre", cierre.id, despues={
            "sede": sede.nombre, "grupo": grupo["nombre"], "desde": periodo["desde"].isoformat(), "hasta": periodo["hasta"].isoformat(),
            "productos": len(cierre.saldos), "movimientos": cierre.movimientos, "huella": cierre.huella}, motivo=nota, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"Libro de {periodo['etiqueta'].lower()} cerrado.",
                                         {"id": cierre.id, "huella": cierre.huella, "productos": len(cierre.saldos), "movimientos": cierre.movimientos})
        self.db.commit()
        return respuesta

    # ---------- Saldos y conteo (RN-CTR-05) ----------

    def ultimos_conteos(self, sede_id, productos: list) -> dict:
        """ Último conteo cerrado de cada producto en la sede: lo contado y lo que decía el sistema en ese momento """
        if not productos:
            return {}
        filas = self.db.execute(text("""
            WITH ultimo AS (
              SELECT DISTINCT ON (l.producto_id) l.producto_id, c.id AS conteo_id, c.cerrado_en, c.motivo_diferencia, u.nombre AS ubicacion
              FROM conteo_linea cl JOIN conteo c ON c.id = cl.conteo_id JOIN lote l ON l.id = cl.lote_id JOIN ubicacion u ON u.id = c.ubicacion_id
              WHERE c.empresa_id = :e AND c.estado = 'cerrado' AND u.sede_id = :s AND l.producto_id = ANY(:ps)
              ORDER BY l.producto_id, c.cerrado_en DESC)
            SELECT x.producto_id, x.conteo_id, x.cerrado_en, x.motivo_diferencia, x.ubicacion, sum(cl.unidades_contadas), sum(cl.unidades_sistema)
            FROM ultimo x JOIN conteo_linea cl ON cl.conteo_id = x.conteo_id JOIN lote l ON l.id = cl.lote_id AND l.producto_id = x.producto_id
            GROUP BY 1, 2, 3, 4, 5"""), {"e": self.empresa_id, "s": sede_id, "ps": [como_uuid(p) for p in productos]}).all()
        return {f[0]: {"conteo_id": f[1], "fecha": f[2], "motivo": f[3], "ubicacion": f[4], "contado": int(f[5]), "sistema": int(f[6]),
                       "diferencia": int(f[5]) - int(f[6])} for f in filas}

    def productos_con_libro(self, sede_id, grupo: dict = None) -> list:
        """ Productos del grupo (o de cualquier grupo de libro) con su saldo en la sede """
        filtro = self.filtro_grupo(grupo) if grupo else "(p.tipo_venta = 'controlado' OR coalesce(p.libro_grupo, '') <> '')"
        return self.db.execute(text(f"""
            SELECT p.id, p.nombre, p.unidad_minima, p.tipo_venta = 'controlado',
                   coalesce(sum(e.unidades), 0), coalesce(sum(e.unidades) FILTER (WHERE u.condicion = 'control_especial'), 0)
            FROM producto p LEFT JOIN existencia e ON e.producto_id = p.id AND e.sede_id = :s LEFT JOIN ubicacion u ON u.id = e.ubicacion_id
            WHERE p.empresa_id = :e AND {filtro} AND (p.activo OR e.unidades <> 0)
            GROUP BY p.id, p.nombre, p.unidad_minima, p.tipo_venta ORDER BY p.nombre"""),
                               {"e": self.empresa_id, "s": sede_id, "g": grupo["clave"] if grupo else None}).all()

    def saldos(self, data: dict):
        sede = self.controlado.sede_de(data.get("sede_id"))
        grupo = self.grupo(data.get("grupo"))
        dias = int(self.valor("controlados_conteo_dias") or 30)
        hoy = fecha_local()
        productos = self.productos_con_libro(sede.id, grupo)
        conteos = self.ultimos_conteos(sede.id, [p[0] for p in productos])
        cierres = self.cierres(sede.id, grupo)
        resultado = []
        for pid, nombre, unidad, controlado, sistema, en_control in productos:
            c = conteos.get(pid)
            dias_conteo = (hoy - to_local(c["fecha"]).date()).days if c else None
            if c and c["diferencia"]:
                estado = "diferencia"
            elif int(sistema) and (c is None or dias_conteo > dias):
                estado = "conteo_vencido" if c else "sin_conteo"
            else:
                estado = "coincide" if c else "sin_conteo"
            resultado.append({"producto_id": pid, "producto": nombre, "unidad": unidad, "controlado": controlado, "sistema": int(sistema),
                              "fuera_de_control": int(sistema) - int(en_control) if controlado else 0, "conteo": c, "dias_conteo": dias_conteo,
                              "estado": estado})
        ubicaciones = self.db.execute(text("""
            SELECT id, nombre, codigo FROM ubicacion u WHERE empresa_id = :e AND sede_id = :s AND activo AND condicion = 'control_especial'
              AND NOT EXISTS (SELECT 1 FROM ubicacion h WHERE h.padre_id = u.id AND h.activo) ORDER BY nombre"""),
                                      {"e": self.empresa_id, "s": sede.id}).all()
        ultimo = cierres[-1] if cierres else None
        return self.tools.output(200, "Saldos por producto.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "grupo": grupo, "conteo_dias": dias, "productos": resultado,
            "ultimo_cierre": {"desde": ultimo.desde, "hasta": ultimo.hasta, "etiqueta": etiqueta_periodo(ultimo.desde, ultimo.hasta),
                              "cerrado_en": ultimo.creado_en} if ultimo else None,
            "ubicaciones_control": [{"id": u[0], "nombre": u[1], "codigo": u[2]} for u in ubicaciones],
        })

    def diferencias(self, sede_id) -> dict:
        """ Para los indicadores: productos con libro cuyo último conteo no cuadró, y la fecha del último conteo """
        productos = self.productos_con_libro(sede_id)
        conteos = self.ultimos_conteos(sede_id, [p[0] for p in productos])
        con_diferencia = [c for c in conteos.values() if c["diferencia"]]
        ultimo = max((c["fecha"] for c in conteos.values()), default=None)
        return {"productos": len(con_diferencia), "ultimo_conteo": ultimo}

    # ---------- Alertas (F4-01 tarea 2.7) ----------

    def alertas(self, sede) -> list:
        """ Diferencia en el último conteo, conteo vencido según la periodicidad y periodo del libro sin cerrar. Las ve quien
            tiene controlados.ver """
        alertas = []
        hoy = fecha_local()
        dias = int(self.valor("controlados_conteo_dias") or 30)
        productos = self.productos_con_libro(sede.id)
        if not productos:
            return alertas
        conteos = self.ultimos_conteos(sede.id, [p[0] for p in productos])
        nombres = {p[0]: p[1] for p in productos}
        diferencia = sorted((nombres[pid], c) for pid, c in conteos.items() if c["diferencia"])
        if diferencia:
            n = len(diferencia)
            primero = diferencia[0]
            alertas.append({
                "tipo": "controlados_diferencia", "nivel": "rojo",
                "titulo": f"Diferencia en el conteo de {primero[0]}" if n == 1 else f"{n} medicamentos con libro tienen diferencia en el conteo",
                "detalle": (f"Contado {primero[1]['contado']}, sistema {primero[1]['sistema']}. " if n == 1 else "") +
                           "Revisa el motivo y vuelve a contar; la alerta se quita con un conteo que cuadre.",
                "accion": "Ver saldos", "ruta": "controlados", "consulta": {"t": "saldos"},
                "datos": {"productos": n, "firma": ",".join(sorted(str(c["conteo_id"]) for _, c in diferencia))}})
        vencidos = [p for p in productos if int(p[4]) and (p[0] not in conteos or (hoy - to_local(conteos[p[0]]["fecha"]).date()).days > dias)]
        if vencidos:
            n = len(vencidos)
            alertas.append({
                "tipo": "controlados_conteo", "nivel": "ambar",
                "titulo": f"{n} {'medicamento con libro sin contar' if n == 1 else 'medicamentos con libro sin contar'} en {dias} días",
                "detalle": "El conteo físico se compara con el libro (RN-CTR-05).", "accion": "Ver saldos", "ruta": "controlados",
                "consulta": {"t": "saldos"}, "datos": {"productos": n}})
        for g in self.controlado.grupos_de_libro():
            if not g["productos"]:
                continue
            pendientes = [p for p in self.lista_periodos(sede.id, g) if p["estado"] == "por_cerrar"]
            if pendientes:
                mas_viejo = pendientes[-1]
                alertas.append({
                    "tipo": "libro_sin_cerrar", "nivel": "ambar", "clave_extra": g["clave"].lower(),
                    "titulo": f"Libro de {g['nombre'].lower()} de {mas_viejo['etiqueta'].lower()} sin cerrar"
                    if len(pendientes) == 1 else f"Libro de {g['nombre'].lower()}: {len(pendientes)} periodos sin cerrar",
                    "detalle": "Al cerrarlo, los saldos del periodo quedan firmados y ya no cambian.", "accion": "Ver libro",
                    "ruta": "controlados", "consulta": {"t": "libro", "grupo": g["clave"]},
                    "datos": {"periodos": [p["desde"].isoformat() for p in pendientes]}})
        for a in alertas:
            a["permiso"] = "controlados.ver"
        return alertas

    # ---------- Exportar (F4-01 tarea 2.6) ----------

    def exportar(self, data: dict):
        sede = self.controlado.sede_de(data.get("sede_id"))
        grupo = self.grupo(data.get("grupo"))
        periodo = self.periodo_pedido(sede.id, grupo, data.get("desde"))
        producto_id = como_uuid(data.get("producto_id"))
        calculo = self.calcular(sede.id, grupo, periodo["desde"], periodo["hasta"], producto_id)
        if periodo["estado"] == "cerrado":
            cierre = self.db.get(LibroCierreModel, periodo["cierre"]["id"])
            guardados = {str(s["producto_id"]): s for s in cierre.saldos}
            for p in calculo["productos"]:
                g = guardados.get(str(p["producto_id"]))
                if g:
                    p.update({k: g[k] for k in ("inicial", "entradas", "salidas", "final")})
        plantilla = self.plantilla()
        columnas = plantilla["columnas"]
        zona = ZoneInfo(DEFAULT_TIMEZONE)

        def fila(valores: dict) -> list:
            return [valores.get(c, "") for c in columnas]

        cuerpo = []
        for p in calculo["productos"]:
            cuerpo.append(fila({"fecha": periodo["desde"].strftime("%Y-%m-%d"), "producto": p["producto"], "concepto": "Saldo inicial",
                                "saldo": p["inicial"]}))
            for m in p["movimientos"]:
                detalle = m["detalle"] + (f" ({m['nota']})" if m["nota"] else "")
                cuerpo.append(fila({"fecha": m["fecha"].astimezone(zona).strftime("%Y-%m-%d %H:%M"), "producto": p["producto"],
                                    "concepto": m["concepto"], "documento": m["documento"], "detalle": detalle, "lote": m["lote"],
                                    "entradas": m["entrada"] or "", "salidas": m["salida"] or "", "saldo": m["saldo"], "usuario": m["usuario"] or ""}))
            cuerpo.append(fila({"fecha": periodo["hasta"].strftime("%Y-%m-%d"), "producto": p["producto"], "concepto": "Saldo final",
                                "entradas": p["entradas"], "salidas": p["salidas"], "saldo": p["final"]}))
        estado = (f"Cerrado el {to_local(periodo['cierre']['cerrado_en']):%Y-%m-%d} por {periodo['cierre']['cerrado_por']} · huella "
                  f"{periodo['cierre']['huella'][:16]}") if periodo["estado"] == "cerrado" else "Periodo abierto: puede cambiar"
        subtitulo = f"{sede.nombre} · {grupo['nombre']} · {periodo['etiqueta']} · {estado}"
        self.querys.audit("controlados.libro.exportar", "sede", sede.id, despues={"grupo": grupo["clave"], "desde": periodo["desde"].isoformat(),
                                                                                  "formato": data.get("formato") or "xlsx"}, commit=True)
        nombre = f"libro-{grupo['nombre'].lower().replace(' ', '-')}-{periodo['desde'].isoformat()}"
        titulos = [COLUMNAS_LIBRO[c][0] for c in columnas]
        if data.get("formato") == "pdf":
            from Utils.pdf import generar_pdf
            notas = [t for t in (plantilla["pie"],) if t]
            return respuesta_archivo(nombre, "pdf", generar_pdf(plantilla["titulo"], subtitulo, titulos, cuerpo,
                                                                anchos=[COLUMNAS_LIBRO[c][1] for c in columnas],
                                                                numericas={i for i, c in enumerate(columnas) if c in NUMERICAS},
                                                                vacio="Sin movimientos en el periodo.", notas=notas))
        return respuesta_archivo(nombre, "xlsx", generar_xlsx(plantilla["titulo"][:31], titulos, cuerpo))
