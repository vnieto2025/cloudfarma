"""
Reporte SISMED (11-12, boceto 22, F4-01 bloque 4) [POR VERIFICAR: estructura, periodicidad y quién reporta].

- **RN-SIS-01.** Los archivos se arman con las ventas y compras ya registradas de medicamentos (categoría de un grupo de
  medicamentos o venta con fórmula o controlada) en todas las sedes de la empresa. Nadie digita de nuevo.
- **RN-SIS-02.** Las unidades se convierten a la presentación comercial del CUM: 3 tabletas de una caja x30 son 0,1 cajas. Sin
  presentación del CUM se usa la cerrada (fraccionables) o la única presentación del producto.
- **RN-SIS-03.** Un documento se excluye a mano con motivo (sismed_exclusion, solo inserción; manda la acción más reciente).
- Las ventas anuladas no cuentan; las devoluciones se restan de su venta. Las devoluciones al proveedor se restan de su compra.
- El formato (columnas, separador, decimales, nombre y periodicidad) es una plantilla en el parámetro sismed_plantilla porque la
  estructura oficial no está verificada. Cada archivo generado queda en sismed_archivo con su huella: los mismos datos con la
  misma plantilla dan la misma huella.
"""
import hashlib
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.archivos import respuesta_archivo
from Utils import idempotencia
from Querys.base import Querys
from Models.empresa_model import EmpresaModel
from Models.categoria_model import GRUPOS_MEDICAMENTO
from Models.sismed_model import SismedExclusionModel, SismedArchivoModel, TIPOS_ARCHIVO_SISMED
from Class.LibroControlado import periodo_de, etiqueta_periodo

VENDIDAS = "('finalizada', 'con_devolucion')"
MEDICAMENTO = "(c.grupo = ANY(:grupos) OR p.tipo_venta <> 'libre')"
MAX_PERIODOS = 12

# Columnas que puede llevar cada archivo. La plantilla elige cuáles y en qué orden (título del encabezado)
COLUMNAS_SISMED = {
    "nit": "NIT", "periodo": "Periodo", "cum": "CUM", "producto": "Medicamento", "presentacion": "Presentación",
    "nit_proveedor": "NIT proveedor", "proveedor": "Proveedor", "unidades": "Unidades", "valor_total": "Valor total",
    "precio_minimo": "Precio mínimo", "precio_maximo": "Precio máximo", "precio_promedio": "Precio promedio", "documentos": "Documentos",
}
SOLO_COMPRAS = {"nit_proveedor", "proveedor"}


def huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def formato_numero(valor, decimales: int) -> str:
    cuanto = Decimal(1).scaleb(-decimales) if decimales else Decimal(1)
    return str(Decimal(valor).quantize(cuanto, rounding=ROUND_HALF_UP))


def nit_valido(nit, dv) -> bool:
    limpio = "".join(ch for ch in str(nit or "") if ch.isdigit())
    return dv is not None and 6 <= len(limpio) <= 10 and limpio not in ("222222222", "2222222222") and len(set(limpio)) > 1


class Sismed:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def sql(self, consulta: str, params: dict):
        return self.db.execute(text(consulta), {"e": self.empresa_id, "grupos": list(GRUPOS_MEDICAMENTO), **params})

    # ---------- Plantilla y periodo ----------

    def plantilla(self) -> dict:
        defecto = PARAMETROS_EMPRESA["sismed_plantilla"]
        valor = parametro(self.db, self.empresa_id, "sismed_plantilla", defecto=defecto) or defecto
        return {**defecto, **valor}

    def periodo_pedido(self, valor) -> dict:
        meses = int(self.plantilla()["periodicidad_meses"])
        hoy = fecha_local()
        fecha = date.fromisoformat(str(valor)[:10]) if valor else None
        if not fecha:
            # El último periodo terminado; si aún no termina ninguno, el actual
            actual = periodo_de(hoy, meses)
            fecha = actual[0] - timedelta(days=1)
        desde, hasta = periodo_de(fecha, meses)
        return {"desde": desde, "hasta": hasta, "etiqueta": etiqueta_periodo(desde, hasta), "terminado": hasta < hoy,
                "codigo": desde.strftime("%Y%m") if meses == 1 else f"{desde:%Y%m}-{hasta:%Y%m}"}

    def periodos(self) -> list:
        meses = int(self.plantilla()["periodicidad_meses"])
        desde = periodo_de(fecha_local(), meses)[0]
        lista = []
        for _ in range(MAX_PERIODOS):
            p = self.periodo_pedido(desde)
            lista.append({k: p[k] for k in ("desde", "hasta", "etiqueta", "terminado")})
            desde = (desde - timedelta(days=1)).replace(day=1)
            desde = periodo_de(desde, meses)[0]
        return lista

    # ---------- Exclusiones (RN-SIS-03) ----------

    def excluidos(self, tipo: str) -> dict:
        """ {documento_id: fila de la exclusión vigente} """
        filas = self.sql("""
            SELECT DISTINCT ON (x.documento_id) x.documento_id, x.accion, x.motivo, x.creado_en, u.nombre
            FROM sismed_exclusion x JOIN usuario u ON u.id = x.usuario_id
            WHERE x.empresa_id = :e AND x.documento_tipo = :t ORDER BY x.documento_id, x.creado_en DESC""", {"t": tipo}).all()
        return {f[0]: {"motivo": f[2], "en": f[3], "por": f[4]} for f in filas if f[1] == "excluir"}

    # ---------- Armado (RN-SIS-01, RN-SIS-02) ----------

    def lineas_venta(self, periodo: dict) -> list:
        filas = self.sql(f"""
            SELECT v.id, v.finalizada_en, p.id, p.nombre, p.cum, p.cum_presentacion_id, p.presentacion_cerrada_id, vl.presentacion_id,
                   vl.unidades - coalesce(dv.unidades, 0), vl.total - coalesce(dv.valor, 0), vl.precio_unitario, pr.precio_maximo,
                   pr.nombre, (SELECT coalesce(d.prefijo, '') || d.numero FROM documento_venta d WHERE d.venta_id = v.id
                               AND d.documento_origen_id IS NULL ORDER BY d.creado_en LIMIT 1)
            FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN producto p ON p.id = vl.producto_id
            JOIN presentacion pr ON pr.id = vl.presentacion_id LEFT JOIN categoria c ON c.id = p.categoria_id
            LEFT JOIN LATERAL (SELECT sum(dl.unidades) AS unidades, sum(dl.valor) AS valor FROM devolucion_linea dl
                               WHERE dl.venta_linea_id = vl.id) dv ON true
            WHERE v.empresa_id = :e AND v.estado IN {VENDIDAS} AND p.tipo = 'producto' AND {MEDICAMENTO}
            AND (v.finalizada_en AT TIME ZONE 'America/Bogota')::date BETWEEN :d AND :h
            ORDER BY v.finalizada_en""", {"d": periodo["desde"], "h": periodo["hasta"]}).all()
        return [{"documento_id": f[0], "fecha": f[1], "producto_id": f[2], "producto": f[3], "cum": f[4], "cum_presentacion_id": f[5],
                 "cerrada_id": f[6], "presentacion_id": f[7], "unidades": int(f[8]), "valor": int(f[9]), "precio": int(f[10]),
                 "precio_maximo": f[11], "presentacion": f[12], "documento": f[13] or "Venta", "proveedor_id": None} for f in filas]

    def lineas_compra(self, periodo: dict, con_iva: bool) -> list:
        filas = self.sql(f"""
            SELECT co.id, co.fecha_factura, p.id, p.nombre, p.cum, p.cum_presentacion_id, p.presentacion_cerrada_id, cl.presentacion_id,
                   cl.unidades - coalesce(dv.unidades, 0),
                   cl.subtotal + (CASE WHEN :iva THEN cl.impuesto_valor ELSE 0 END) - coalesce(dv.valor, 0),
                   pr.nombre, co.factura_numero, prov.id, prov.nit, prov.dv, prov.nombre
            FROM compra_linea cl JOIN compra co ON co.id = cl.compra_id JOIN producto p ON p.id = cl.producto_id
            JOIN presentacion pr ON pr.id = cl.presentacion_id JOIN proveedor prov ON prov.id = co.proveedor_id
            LEFT JOIN categoria c ON c.id = p.categoria_id
            LEFT JOIN LATERAL (SELECT sum(dl.unidades) AS unidades, sum(dl.valor) AS valor FROM devolucion_proveedor_linea dl
                               WHERE dl.compra_linea_id = cl.id) dv ON true
            WHERE co.empresa_id = :e AND p.tipo = 'producto' AND {MEDICAMENTO} AND co.fecha_factura BETWEEN :d AND :h
            ORDER BY co.fecha_factura""", {"d": periodo["desde"], "h": periodo["hasta"], "iva": con_iva}).all()
        return [{"documento_id": f[0], "fecha": f[1], "producto_id": f[2], "producto": f[3], "cum": f[4], "cum_presentacion_id": f[5],
                 "cerrada_id": f[6], "presentacion_id": f[7], "unidades": int(f[8]), "valor": int(f[9]), "presentacion": f[10],
                 "documento": f"Factura {f[11]}", "proveedor_id": f[12], "nit_proveedor": f[13], "dv_proveedor": f[14], "proveedor": f[15]}
                for f in filas]

    def presentaciones_reporte(self, lineas: list) -> dict:
        """ producto_id -> (presentacion_id, nombre, factor) de la presentación del reporte, o None si no se puede saber """
        ids = list({l["producto_id"] for l in lineas})
        if not ids:
            return {}
        filas = self.sql("""SELECT producto_id, id, nombre, factor_unidades FROM presentacion WHERE empresa_id = :e AND activo
                            AND producto_id = ANY(:ids)""", {"ids": ids}).all()
        por_producto = defaultdict(list)
        for f in filas:
            por_producto[f[0]].append(f)
        resultado = {}
        for l in lineas:
            pid = l["producto_id"]
            if pid in resultado:
                continue
            propias = {f[1]: f for f in por_producto[pid]}
            elegida = propias.get(l["cum_presentacion_id"]) or propias.get(l["cerrada_id"]) or (
                por_producto[pid][0] if len(por_producto[pid]) == 1 else None)
            resultado[pid] = (elegida[1], elegida[2], int(elegida[3])) if elegida else None
        return resultado

    def armar(self, periodo: dict) -> dict:
        """ Líneas del periodo, filas de cada archivo y validaciones """
        plantilla = self.plantilla()
        ventas = self.lineas_venta(periodo)
        compras = self.lineas_compra(periodo, bool(plantilla.get("compras_con_iva", True)))
        excluidos = {"venta": self.excluidos("venta"), "compra": self.excluidos("compra")}
        reporte = self.presentaciones_reporte(ventas + compras)
        sin_cum, sin_presentacion, sobre_maximo, sin_proveedor = {}, {}, [], {}
        archivos = {}
        for tipo, lineas, doc in (("ventas", ventas, "venta"), ("compras", compras, "compra")):
            grupos = {}
            for l in lineas:
                if l["documento_id"] in excluidos[doc] or l["unidades"] <= 0:
                    continue
                if doc == "venta" and l["precio_maximo"] is not None and l["precio"] > l["precio_maximo"]:
                    sobre_maximo.append(l)
                if doc == "compra" and not nit_valido(l["nit_proveedor"], l["dv_proveedor"]):
                    sin_proveedor[l["documento_id"]] = l
                    continue
                if not l["cum"]:
                    sin_cum[l["producto_id"]] = l
                    continue
                pres = reporte.get(l["producto_id"])
                if not pres:
                    sin_presentacion[l["producto_id"]] = l
                    continue
                cantidad = Decimal(l["unidades"]) / Decimal(pres[2])
                llave = (l["cum"], l.get("proveedor_id"))
                g = grupos.setdefault(llave, {"cum": l["cum"], "producto": l["producto"], "presentacion": pres[1], "unidades": Decimal(0),
                                              "valor_total": 0, "precios": [], "documentos": set(),
                                              "nit_proveedor": l.get("nit_proveedor") or "", "proveedor": l.get("proveedor") or ""})
                g["unidades"] += cantidad
                g["valor_total"] += l["valor"]
                g["precios"].append(Decimal(l["valor"]) / cantidad)
                g["documentos"].add(l["documento_id"])
            archivos[tipo] = sorted(grupos.values(), key=lambda g: (g["cum"], g["nit_proveedor"]))
        validaciones = [
            {"clave": "sin_cum", "nombre": "Productos sin código CUM", "detalle": "Medicamentos vendidos o comprados sin código único asignado",
             "registros": len(sin_cum), "estado": "corregir" if sin_cum else "correcto", "accion": "Asignar CUM",
             "filas": [{"producto_id": l["producto_id"], "producto": l["producto"]} for l in sin_cum.values()]},
            {"clave": "excluidas", "nombre": "Documentos excluidos manualmente", "detalle": "No entran al reporte; cada uno con su motivo",
             "registros": sum(1 for d in {l["documento_id"] for l in ventas + compras} if d in excluidos["venta"] or d in excluidos["compra"]),
             "estado": "revisar", "accion": "Ver documentos", "filas": []},
            {"clave": "sin_proveedor", "nombre": "Compras sin proveedor válido", "detalle": "Proveedor sin NIT o con datos incompletos",
             "registros": len(sin_proveedor), "estado": "corregir" if sin_proveedor else "correcto", "accion": "Corregir proveedor",
             "filas": [{"documento_id": l["documento_id"], "documento": l["documento"], "proveedor_id": l["proveedor_id"],
                        "proveedor": l["proveedor"]} for l in sin_proveedor.values()]},
            {"clave": "sobre_maximo", "nombre": "Precios sobre el máximo regulado", "detalle": "Ventas de medicamentos con precio de control directo",
             "registros": len(sobre_maximo), "estado": "corregir" if sobre_maximo else "correcto", "accion": "Ver precios",
             "filas": [{"producto_id": l["producto_id"], "producto": l["producto"], "presentacion": l["presentacion"], "precio": l["precio"],
                        "maximo": l["precio_maximo"], "documento": l["documento"], "documento_id": l["documento_id"]} for l in sobre_maximo[:50]]},
            {"clave": "sin_presentacion", "nombre": "Unidades sin presentación comercial",
             "detalle": "Productos con varias presentaciones sin la del CUM: no se pueden convertir", "registros": len(sin_presentacion),
             "estado": "corregir" if sin_presentacion else "correcto", "accion": "Elegir presentación",
             "filas": [{"producto_id": l["producto_id"], "producto": l["producto"]} for l in sin_presentacion.values()]},
        ]
        for v in validaciones:
            if v["clave"] == "excluidas" and not v["registros"]:
                v["estado"] = "correcto"
        observaciones = sum(v["registros"] for v in validaciones if v["estado"] == "corregir")
        return {"ventas": ventas, "compras": compras, "archivos": archivos, "validaciones": validaciones, "observaciones": observaciones,
                "plantilla": plantilla, "excluidos": excluidos}

    # ---------- Archivos (4.5) ----------

    def contenido(self, tipo: str, filas: list, periodo: dict, plantilla: dict) -> tuple:
        nit = self.db.get(EmpresaModel, self.empresa_id).nit
        columnas = [c for c in plantilla[f"columnas_{tipo}"] if c in COLUMNAS_SISMED and (tipo == "compras" or c not in SOLO_COMPRAS)]
        decimales = int(plantilla.get("decimales", 2))
        separador = plantilla.get("separador") or ","
        lineas = [separador.join(COLUMNAS_SISMED[c] for c in columnas)] if plantilla.get("encabezado", True) else []
        for g in filas:
            valores = {"nit": nit, "periodo": periodo["codigo"], "cum": g["cum"], "producto": g["producto"], "presentacion": g["presentacion"],
                       "nit_proveedor": g["nit_proveedor"], "proveedor": g["proveedor"],
                       "unidades": formato_numero(g["unidades"], decimales), "valor_total": str(g["valor_total"]),
                       "precio_minimo": formato_numero(min(g["precios"]), decimales), "precio_maximo": formato_numero(max(g["precios"]), decimales),
                       "precio_promedio": formato_numero(Decimal(g["valor_total"]) / g["unidades"], decimales),
                       "documentos": str(len(g["documentos"]))}
            lineas.append(separador.join(str(valores[c]).replace(separador, " ") for c in columnas))
        nombre = (plantilla.get("nombre") or "SISMED_{tipo}_{nit}_{periodo}.csv").format(tipo=tipo, nit=nit, periodo=periodo["codigo"])
        return nombre, ("\r\n".join(lineas) + "\r\n").encode("utf-8"), columnas

    def historial(self) -> list:
        filas = self.sql("""
            SELECT a.id, a.desde, a.hasta, a.tipo, a.nombre, a.registros, a.huella, a.observaciones, a.creado_en, u.nombre
            FROM sismed_archivo a JOIN usuario u ON u.id = a.usuario_id WHERE a.empresa_id = :e ORDER BY a.creado_en DESC LIMIT 30""", {}).all()
        return [{"id": f[0], "desde": f[1], "hasta": f[2], "etiqueta": etiqueta_periodo(f[1], f[2]), "tipo": f[3], "nombre": f[4],
                 "registros": f[5], "huella": f[6], "observaciones": f[7], "creado_en": f[8], "usuario": f[9]} for f in filas]

    # ---------- Rutas ----------

    def resumen(self, data: dict):
        periodo = self.periodo_pedido(data.get("desde"))
        armado = self.armar(periodo)
        plantilla = armado["plantilla"]
        historial = self.historial()
        estado_archivos = []
        for tipo in TIPOS_ARCHIVO_SISMED:
            _, contenido, _ = self.contenido(tipo, armado["archivos"][tipo], periodo, plantilla)
            actual = huella(contenido)
            ultimo = next((h for h in historial if h["tipo"] == tipo and h["desde"] == periodo["desde"]), None)
            estado_archivos.append({"tipo": tipo, "nombre": TIPOS_ARCHIVO_SISMED[tipo], "registros": len(armado["archivos"][tipo]),
                                    "estado": "pendiente" if not ultimo else "generado" if ultimo["huella"] == actual else "cambio",
                                    "ultimo": ultimo, "huella": actual})
        return self.tools.output(200, "SISMED.", {
            "periodo": periodo, "periodos": self.periodos(),
            "indicadores": {"ventas": len({l["documento_id"] for l in armado["ventas"]}), "lineas_venta": len(armado["ventas"]),
                            "compras": len({l["documento_id"] for l in armado["compras"]}), "lineas_compra": len(armado["compras"]),
                            "observaciones": armado["observaciones"]},
            "validaciones": armado["validaciones"], "archivos": estado_archivos, "historial": historial,
            "plantilla": {"periodicidad_meses": plantilla["periodicidad_meses"], "separador": plantilla["separador"]},
        })

    def vista_previa(self, data: dict):
        periodo = self.periodo_pedido(data.get("desde"))
        armado = self.armar(periodo)
        tipo = data.get("tipo") or "ventas"
        nombre, contenido, columnas = self.contenido(tipo, armado["archivos"][tipo], periodo, armado["plantilla"])
        lineas = contenido.decode("utf-8").splitlines()
        con_encabezado = armado["plantilla"].get("encabezado", True)
        return self.tools.output(200, "Vista previa.", {
            "tipo": tipo, "nombre": nombre, "columnas": [COLUMNAS_SISMED[c] for c in columnas], "separador": armado["plantilla"]["separador"],
            "lineas": lineas[:51], "registros": len(lineas) - (1 if con_encabezado else 0), "huella": huella(contenido)})

    def generar(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/sismed/generar", data)
        if guardada:
            return guardada
        periodo = self.periodo_pedido(data.get("desde"))
        if not periodo["terminado"]:
            raise CustomException(f"{periodo['etiqueta']} aún no termina: se genera a partir del día siguiente a su último día.", 409,
                                  {"codigo": "periodo_abierto"})
        armado = self.armar(periodo)
        if armado["observaciones"] and data.get("con_observaciones") is not True:
            raise CustomException(f"Hay {armado['observaciones']} observaciones: lo que no tiene CUM, presentación o proveedor válido no "
                                  "entra en los archivos. Corrígelas o confirma que quieres generar así.", 409,
                                  {"codigo": "hay_observaciones", "observaciones": armado["observaciones"]})
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"sismed:{self.empresa_id}:{periodo['desde']}"})
        generados = []
        for tipo in TIPOS_ARCHIVO_SISMED:
            nombre, contenido, _ = self.contenido(tipo, armado["archivos"][tipo], periodo, armado["plantilla"])
            archivo = SismedArchivoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "desde": periodo["desde"], "hasta": periodo["hasta"],
                                          "tipo": tipo, "nombre": nombre, "registros": len(armado["archivos"][tipo]), "huella": huella(contenido),
                                          "contenido": contenido, "plantilla": armado["plantilla"], "observaciones": armado["observaciones"],
                                          "usuario_id": self.ctx["usuario_id"]})
            self.db.add(archivo)
            generados.append(archivo)
        self.db.flush()
        for a in generados:
            self.querys.audit("sismed.archivo.generar", "sismed_archivo", a.id, despues={
                "periodo": periodo["etiqueta"], "tipo": a.tipo, "registros": a.registros, "huella": a.huella,
                "observaciones": a.observaciones}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"Archivos de {periodo['etiqueta'].lower()} generados.",
                                         [{"id": a.id, "tipo": a.tipo, "nombre": a.nombre, "registros": a.registros, "huella": a.huella}
                                          for a in generados])
        self.db.commit()
        return respuesta

    def descargar(self, data: dict):
        archivo = self.querys.get_own(SismedArchivoModel, data["archivo_id"], "archivo")
        self.querys.audit("sismed.archivo.descargar", "sismed_archivo", archivo.id, commit=True)
        nombre, _, extension = archivo.nombre.rpartition(".")
        return respuesta_archivo(nombre or archivo.nombre, extension if extension in ("csv", "txt") else "txt", archivo.contenido)

    def documentos(self, data: dict):
        """ Ventas o compras del periodo con medicamentos, para excluir o volver a incluir (RN-SIS-03) """
        periodo = self.periodo_pedido(data.get("desde"))
        tipo = data.get("tipo") or "venta"
        plantilla = self.plantilla()
        lineas = self.lineas_venta(periodo) if tipo == "venta" else self.lineas_compra(periodo, bool(plantilla.get("compras_con_iva", True)))
        excluidos = self.excluidos(tipo)
        q = (clean_text(data.get("q")) or "").lower()
        docs = {}
        for l in lineas:
            d = docs.setdefault(l["documento_id"], {"documento_id": l["documento_id"], "documento": l["documento"], "fecha": l["fecha"],
                                                    "productos": [], "valor": 0, "proveedor": l.get("proveedor"),
                                                    "exclusion": excluidos.get(l["documento_id"])})
            d["productos"].append(l["producto"])
            d["valor"] += l["valor"]
        filas = [d for d in docs.values() if not q or q in d["documento"].lower() or any(q in p.lower() for p in d["productos"])]
        if data.get("solo_excluidos"):
            filas = [d for d in filas if d["exclusion"]]
        filas.sort(key=lambda d: (d["exclusion"] is None, str(d["fecha"])), reverse=False)
        return self.tools.output(200, "Documentos.", {"tipo": tipo, "documentos": filas[:200], "total": len(filas)})

    def excluir(self, data: dict):
        tipo = data["documento_tipo"]
        documento_id = como_uuid(data["documento_id"])
        tabla = "venta" if tipo == "venta" else "compra"
        if not self.sql(f"SELECT 1 FROM {tabla} WHERE empresa_id = :e AND id = :i", {"i": documento_id}).first():
            raise CustomException("Ese documento no existe.", 404)
        accion = data.get("accion") or "excluir"
        actual = self.excluidos(tipo).get(documento_id)
        if accion == "excluir" and actual:
            raise CustomException("Ese documento ya está excluido.", 409)
        if accion == "incluir" and not actual:
            raise CustomException("Ese documento no está excluido.", 409)
        motivo = clean_text(data["motivo"])
        fila = SismedExclusionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "documento_tipo": tipo, "documento_id": documento_id,
                                     "accion": accion, "motivo": motivo, "usuario_id": self.ctx["usuario_id"]})
        self.db.add(fila)
        self.querys.audit(f"sismed.documento.{accion}", tabla, documento_id, motivo=motivo, commit=False)
        self.db.commit()
        return self.tools.output(200, "Documento excluido del reporte." if accion == "excluir" else "Documento incluido de nuevo.", {"id": fila.id})

    # ---------- Alerta y tablero ----------

    def estado_tablero(self) -> dict:
        """ Para la tarjeta del tablero: el último periodo terminado y si ya se generaron sus archivos """
        periodo = self.periodo_pedido(None)
        generado = self.sql("SELECT max(creado_en) FROM sismed_archivo WHERE empresa_id = :e AND desde = :d", {"d": periodo["desde"]}).scalar()
        return {"periodo": periodo["etiqueta"], "desde": periodo["desde"], "generado_en": generado}

    def alertas(self) -> list:
        """ El último periodo terminado tiene ventas o compras de medicamentos y sus archivos no se han generado """
        estado = self.estado_tablero()
        if estado["generado_en"]:
            return []
        periodo = self.periodo_pedido(estado["desde"])
        hay = self.sql(f"""
            SELECT EXISTS (SELECT 1 FROM venta v JOIN venta_linea vl ON vl.venta_id = v.id JOIN producto p ON p.id = vl.producto_id
                           LEFT JOIN categoria c ON c.id = p.categoria_id
                           WHERE v.empresa_id = :e AND v.estado IN {VENDIDAS} AND {MEDICAMENTO}
                           AND (v.finalizada_en AT TIME ZONE 'America/Bogota')::date BETWEEN :d AND :h)""",
                       {"d": periodo["desde"], "h": periodo["hasta"]}).scalar()
        if not hay:
            return []
        return [{"tipo": "sismed_pendiente", "nivel": "ambar", "sede": None, "permiso": "sismed.ver",
                 "titulo": f"Archivos SISMED de {periodo['etiqueta'].lower()} sin generar",
                 "detalle": "Revisa las validaciones y genera los archivos de ventas y compras.", "accion": "Ir a SISMED",
                 "ruta": "sismed", "consulta": {}, "datos": {"desde": periodo["desde"].isoformat()}}]
