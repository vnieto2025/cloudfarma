"""
Consultas de los reportes (F4-01 bloque 5). Cada método recibe los filtros ya validados por el motor (Class/Reportes.py) y
devuelve {"filas": [dict], "totales": {...}?, "resumen": [...]?}. Las claves de cada fila son las columnas de Utils/reportes.py.

Filtros: d y h (fechas locales), ti y tf (los mismos límites como instantes, para usar los índices por fecha), sedes (lista),
u (usuario o None), p (producto o None), agrupar, orden, dias, limite y hoy.

- Ventas que cuentan: finalizadas o con devolución. Las anuladas no cuentan (se ven en devoluciones y anulaciones y por cajero).
- Una devolución se resta de su línea (unidades y valor) en los reportes por producto, y por su fecha en los de periodo.
- El costo de una línea es el de los lotes que salieron (venta_linea_lote); las líneas sin costo no entran al margen y se cuentan.
"""
from datetime import timedelta
from sqlalchemy import text
from Querys.base import Querys
from Models.devolucion_model import MOTIVOS_DEVOLUCION

ZONA = "America/Bogota"
VENDIDAS = "('finalizada', 'con_devolucion')"
SEDES = "ANY(CAST(:sedes AS uuid[]))"
USUARIO = "(CAST(:u AS uuid) IS NULL OR {col} = CAST(:u AS uuid))"
PRODUCTO = "(CAST(:p AS uuid) IS NULL OR {col} = CAST(:p AS uuid))"
VENTA = (f"v.empresa_id = :e AND v.sede_id = {SEDES} AND v.estado IN {VENDIDAS} AND v.finalizada_en >= :ti AND v.finalizada_en < :tf"
         f" AND {USUARIO.format(col='v.usuario_id')}")
# Lo devuelto de cada línea (las anulaciones dejan la venta anulada: no hace falta restarlas)
DEVUELTO = """LEFT JOIN LATERAL (SELECT coalesce(sum(dl.unidades), 0) AS u, coalesce(sum(dl.valor), 0) AS valor
                FROM devolucion_linea dl JOIN devolucion d ON d.id = dl.devolucion_id
                WHERE dl.venta_linea_id = vl.id AND d.tipo = 'devolucion') dv ON true"""
COSTO = """LEFT JOIN LATERAL (SELECT count(*) AS n, count(*) FILTER (WHERE x.costo_unitario_milesimas IS NULL) AS nulos,
                sum(round(x.unidades * x.costo_unitario_milesimas / 1000.0)) AS costo
                FROM venta_linea_lote x WHERE x.venta_linea_id = vl.id) lc ON true"""
GRUPO_PRODUCTO = {
    "producto": ("p.id::text", "p.nombre"),
    "categoria": ("coalesce(c.id::text, '')", "coalesce(c.nombre, 'Sin categoría')"),
    "laboratorio": ("coalesce(lab.id::text, '')", "coalesce(lab.nombre, 'Sin laboratorio')"),
    "marca": ("coalesce(nullif(trim(p.marca), ''), '')", "coalesce(nullif(trim(p.marca), ''), 'Sin marca')"),
}
DE_PRODUCTO = """JOIN producto p ON p.id = vl.producto_id LEFT JOIN categoria c ON c.id = p.categoria_id
                 LEFT JOIN laboratorio lab ON lab.id = p.laboratorio_id"""
TRUNCAR = {"dia": "day", "semana": "week", "mes": "month"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MEDIOS = {"mismos_medios": "Mismos medios", "efectivo": "Efectivo", "saldo_favor": "Saldo a favor", "abono_credito": "Abono al crédito"}
TIPOS_PROMOCION = {"descuento": "Descuento", "precio": "Precio especial", "liquidacion": "Liquidación"}
ESTADOS_PROMOCION = {"activa": "Activa", "pausada": "Pausada", "terminada": "Terminada"}


def pct(parte, todo, decimales=1):
    return round(parte * 100 / todo, decimales) if todo else None


def participacion(filas, campo):
    total = sum(f[campo] or 0 for f in filas)
    for f in filas:
        f["participacion"] = pct(f[campo] or 0, total)
    return filas


def etiqueta_periodo(fecha, agrupar):
    mes = MESES[fecha.month - 1]
    if agrupar == "mes":
        return f"{mes.capitalize()} {fecha.year}"
    if agrupar == "semana":
        return f"Semana del {fecha.day} {mes[:3]} {fecha.year}"
    return f"{fecha.day} {mes[:3]} {fecha.year}"


class QuerysReportes(Querys):

    def sql(self, consulta: str, f: dict, **extra):
        params = {"e": self.empresa_id, "tz": ZONA, "sedes": [str(s) for s in f["sedes"]], "u": f.get("u"), "p": f.get("p"),
                  "d": f.get("d"), "h": f.get("h"), "ti": f.get("ti"), "tf": f.get("tf"), **extra}
        return self.db.execute(text(consulta), params).mappings().all()

    # ---------- Ventas ----------

    def neto_entre(self, f, ti, tf) -> int:
        fila = self.sql(f"""
            SELECT (SELECT coalesce(sum(v.total), 0) FROM venta v WHERE {VENTA})
                 - (SELECT coalesce(sum(d.total), 0) FROM devolucion d JOIN venta v ON v.id = d.venta_id
                    WHERE d.empresa_id = :e AND d.tipo = 'devolucion' AND d.sede_id = {SEDES} AND d.creado_en >= :ti AND d.creado_en < :tf
                      AND {USUARIO.format(col='v.usuario_id')}) AS neto""", {**f, "ti": ti, "tf": tf})
        return int(fila[0]["neto"])

    def ventas_periodo(self, f):
        g = TRUNCAR[f["agrupar"]]
        filas = self.sql(f"""
            WITH ventas AS (
              SELECT date_trunc('{g}', v.finalizada_en AT TIME ZONE :tz)::date AS periodo, count(*) AS ventas, sum(v.total) AS vendido
              FROM venta v WHERE {VENTA} GROUP BY 1),
            dev AS (
              SELECT date_trunc('{g}', d.creado_en AT TIME ZONE :tz)::date AS periodo, sum(d.total) AS devuelto
              FROM devolucion d JOIN venta v ON v.id = d.venta_id
              WHERE d.empresa_id = :e AND d.tipo = 'devolucion' AND d.sede_id = {SEDES} AND d.creado_en >= :ti AND d.creado_en < :tf
                AND {USUARIO.format(col='v.usuario_id')} GROUP BY 1)
            SELECT coalesce(a.periodo, b.periodo) AS periodo, coalesce(a.ventas, 0) AS ventas, coalesce(a.vendido, 0) AS vendido,
                   coalesce(b.devuelto, 0) AS devuelto
            FROM ventas a FULL JOIN dev b ON b.periodo = a.periodo ORDER BY 1""", f)
        resultado, anterior = [], None
        for x in filas:
            neto = int(x["vendido"]) - int(x["devuelto"])
            resultado.append({"periodo": etiqueta_periodo(x["periodo"], f["agrupar"]), "ventas": x["ventas"], "vendido": int(x["vendido"]),
                              "devuelto": int(x["devuelto"]), "neto": neto, "ticket": int(x["vendido"]) // x["ventas"] if x["ventas"] else None,
                              "variacion": pct(neto - anterior, abs(anterior)) if anterior else None})
            anterior = neto
        neto = sum(r["neto"] for r in resultado)
        ventas = sum(r["ventas"] for r in resultado)
        largo = f["tf"] - f["ti"]
        previo = self.neto_entre(f, f["ti"] - largo, f["ti"])
        return {"filas": resultado, "totales": {"ticket": sum(r["vendido"] for r in resultado) // ventas if ventas else None},
                "resumen": [{"titulo": "Neto del periodo", "valor": neto, "tipo": "dinero"},
                            {"titulo": "Periodo anterior", "valor": previo, "tipo": "dinero",
                             "nota": f"{(f['d'] - (f['h'] - f['d']) - timedelta(days=1)).isoformat()} a {(f['d'] - timedelta(days=1)).isoformat()}"},
                            {"titulo": "Variación", "valor": pct(neto - previo, abs(previo)) if previo else None, "tipo": "porcentaje"}]}

    def ventas_hora(self, f):
        filas = self.sql(f"""
            SELECT extract(hour FROM v.finalizada_en AT TIME ZONE :tz)::int AS hora, count(*) AS ventas, sum(v.total) AS vendido
            FROM venta v WHERE {VENTA} GROUP BY 1 ORDER BY 1""", f)
        resultado = [{"hora": f"{x['hora']:02d}:00 a {x['hora']:02d}:59", "ventas": x["ventas"], "vendido": int(x["vendido"]),
                      "ticket": int(x["vendido"]) // x["ventas"]} for x in filas]
        ventas = sum(r["ventas"] for r in resultado)
        return {"filas": participacion(resultado, "vendido"),
                "totales": {"ticket": sum(r["vendido"] for r in resultado) // ventas if ventas else None, "participacion": 100 if ventas else None}}

    def lineas_por_producto(self, f, agrupar):
        clave, nombre = GRUPO_PRODUCTO[agrupar]
        return self.sql(f"""
            SELECT {clave} AS clave, {nombre} AS nombre, min(lab.nombre) AS laboratorio, count(DISTINCT vl.venta_id) AS ventas,
                   sum(vl.unidades - dv.u) AS unidades, sum(vl.descuento) AS descuentos, sum(vl.total - dv.valor) AS neto
            FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id {DE_PRODUCTO} {DEVUELTO}
            WHERE {VENTA} AND {PRODUCTO.format(col='vl.producto_id')}
            GROUP BY 1, 2 ORDER BY neto DESC, nombre""", f)

    def ventas_producto(self, f):
        filas = [{"nombre": x["nombre"], "ventas": x["ventas"], "unidades": int(x["unidades"]), "descuentos": int(x["descuentos"]),
                  "neto": int(x["neto"])} for x in self.lineas_por_producto(f, f["agrupar"])]
        return {"filas": participacion(filas, "neto"), "totales": {"participacion": 100 if filas else None}}

    def mas_vendidos(self, f):
        filas = [{"nombre": x["nombre"], "laboratorio": x["laboratorio"], "unidades": int(x["unidades"]), "neto": int(x["neto"])}
                 for x in self.lineas_por_producto({**f, "p": None}, "producto")]
        participacion(filas, "neto")
        filas.sort(key=lambda r: (-(r["unidades"] if f["orden"] == "unidades" else r["neto"]), r["nombre"]))
        filas = filas[:f["limite"]]
        for posicion, fila in enumerate(filas, start=1):
            fila["posicion"] = posicion
        return {"filas": filas, "totales": {"posicion": None}}

    def ventas_cajero(self, f):
        quien = "v.usuario_id" if f["agrupar"] == "cajero" else "coalesce(v.vendedor_id, v.usuario_id)"
        filas = self.sql(f"""
            SELECT u.nombre, count(*) FILTER (WHERE v.estado IN {VENDIDAS}) AS ventas,
                   coalesce(sum(v.total) FILTER (WHERE v.estado IN {VENDIDAS}), 0) AS vendido,
                   coalesce(sum(dv.total) FILTER (WHERE v.estado IN {VENDIDAS}), 0) AS devuelto,
                   coalesce(sum(v.descuentos) FILTER (WHERE v.estado IN {VENDIDAS}), 0) AS descuentos,
                   count(*) FILTER (WHERE v.estado = 'anulada') AS anuladas
            FROM venta v JOIN usuario u ON u.id = {quien}
            LEFT JOIN LATERAL (SELECT sum(d.total) AS total FROM devolucion d WHERE d.venta_id = v.id AND d.tipo = 'devolucion') dv ON true
            WHERE v.empresa_id = :e AND v.sede_id = {SEDES} AND v.estado IN ('finalizada', 'con_devolucion', 'anulada')
              AND v.finalizada_en >= :ti AND v.finalizada_en < :tf AND {USUARIO.format(col=quien)}
            GROUP BY u.id, u.nombre ORDER BY vendido DESC, u.nombre""", f)
        resultado = [{"nombre": x["nombre"], "ventas": x["ventas"], "vendido": int(x["vendido"]), "devuelto": int(x["devuelto"]),
                      "neto": int(x["vendido"]) - int(x["devuelto"]), "ticket": int(x["vendido"]) // x["ventas"] if x["ventas"] else None,
                      "descuentos": int(x["descuentos"]), "anuladas": x["anuladas"]} for x in filas]
        ventas = sum(r["ventas"] for r in resultado)
        return {"filas": resultado, "totales": {"ticket": sum(r["vendido"] for r in resultado) // ventas if ventas else None}}

    def ventas_forma_pago(self, f):
        filas = self.sql(f"""
            WITH pagos AS (
              SELECT pg.metodo_pago_id AS id, count(*) AS pagos, sum(pg.valor) AS valor
              FROM pago pg JOIN venta v ON v.id = pg.venta_id WHERE {VENTA} GROUP BY 1),
            reembolsos AS (
              SELECT (r->>'metodo_pago_id')::uuid AS id, sum((r->>'valor')::bigint) AS valor
              FROM devolucion d JOIN venta v ON v.id = d.venta_id CROSS JOIN LATERAL jsonb_array_elements(d.reembolsos) r
              WHERE d.empresa_id = :e AND d.tipo = 'devolucion' AND d.sede_id = {SEDES} AND d.creado_en >= :ti AND d.creado_en < :tf
                AND {USUARIO.format(col='v.usuario_id')} AND r->>'metodo_pago_id' IS NOT NULL GROUP BY 1)
            SELECT m.nombre, coalesce(p.pagos, 0) AS pagos, coalesce(p.valor, 0) AS recibido, coalesce(r.valor, 0) AS devuelto
            FROM metodo_pago m LEFT JOIN pagos p ON p.id = m.id LEFT JOIN reembolsos r ON r.id = m.id
            WHERE m.empresa_id = :e AND (p.id IS NOT NULL OR r.id IS NOT NULL) ORDER BY m.orden, m.nombre""", f)
        resultado = [{"metodo": x["nombre"], "pagos": x["pagos"], "recibido": int(x["recibido"]), "devuelto": int(x["devuelto"]),
                      "neto": int(x["recibido"]) - int(x["devuelto"])} for x in filas]
        return {"filas": participacion(resultado, "neto"), "totales": {"participacion": 100 if resultado else None}}

    def devoluciones(self, f):
        filas = self.sql(f"""
            SELECT d.creado_en, d.tipo, d.motivo, d.medio, d.total, u.nombre AS usuario, s.nombre AS sede,
                   (SELECT coalesce(dv.prefijo, '') || dv.numero FROM documento_venta dv
                    WHERE dv.venta_id = d.venta_id AND dv.documento_origen_id IS NULL AND dv.numero IS NOT NULL
                    ORDER BY dv.creado_en LIMIT 1) AS documento
            FROM devolucion d JOIN usuario u ON u.id = d.usuario_id JOIN sede s ON s.id = d.sede_id
            WHERE d.empresa_id = :e AND d.sede_id = {SEDES} AND d.creado_en >= :ti AND d.creado_en < :tf
              AND {USUARIO.format(col='d.usuario_id')}
            ORDER BY d.creado_en""", f)
        resultado = [{"fecha": x["creado_en"], "tipo": "Anulación" if x["tipo"] == "anulacion" else "Devolución", "documento": x["documento"],
                      "motivo": MOTIVOS_DEVOLUCION.get(x["motivo"], x["motivo"]), "medio": MEDIOS.get(x["medio"], x["medio"]),
                      "total": int(x["total"]), "usuario": x["usuario"], "sede": x["sede"]} for x in filas]
        return {"filas": resultado, "resumen": [
            {"titulo": "Devoluciones", "valor": sum(1 for r in resultado if r["tipo"] == "Devolución"), "tipo": "entero"},
            {"titulo": "Anulaciones", "valor": sum(1 for r in resultado if r["tipo"] == "Anulación"), "tipo": "entero"},
            {"titulo": "Valor", "valor": sum(r["total"] for r in resultado), "tipo": "dinero"}]}

    def descuentos(self, f):
        base = f"""FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN producto p ON p.id = vl.producto_id
                   LEFT JOIN promocion pr ON pr.id = vl.promocion_id JOIN usuario u ON u.id = v.usuario_id
                   WHERE {VENTA} AND vl.descuento > 0 AND {PRODUCTO.format(col='vl.producto_id')}"""
        medidas = """count(*) AS lineas, sum(vl.bruto) AS bruto, sum(vl.descuento - vl.descuento_promocion) AS manual,
                     sum(vl.descuento_promocion) AS promocion"""
        if f["agrupar"] == "origen":
            consulta = f"""
                SELECT CASE WHEN vl.descuento_promocion > 0 THEN coalesce(pr.nombre, 'Promoción') ELSE 'Descuento manual' END AS nombre,
                       {medidas} {base} GROUP BY 1 ORDER BY sum(vl.descuento) DESC"""
        else:
            nombre = "u.nombre" if f["agrupar"] == "cajero" else "p.nombre"
            llave = "u.id" if f["agrupar"] == "cajero" else "p.id"
            consulta = f"SELECT {nombre} AS nombre, {medidas} {base} GROUP BY {llave}, {nombre} ORDER BY sum(vl.descuento) DESC"
        resultado = []
        for x in self.sql(consulta, f):
            descuento = int(x["manual"]) + int(x["promocion"])
            resultado.append({"nombre": x["nombre"], "lineas": x["lineas"], "bruto": int(x["bruto"]), "manual": int(x["manual"]),
                              "promocion": int(x["promocion"]), "descuento": descuento, "porcentaje": pct(descuento, int(x["bruto"]))})
        bruto = sum(r["bruto"] for r in resultado)
        return {"filas": resultado, "totales": {"porcentaje": pct(sum(r["descuento"] for r in resultado), bruto)}}

    # ---------- Rentabilidad ----------

    def lineas_con_costo(self, f, agrupar="producto"):
        clave, nombre = GRUPO_PRODUCTO[agrupar]
        # Proporción que queda después de las devoluciones: el neto y el costo se reducen igual
        return self.sql(f"""
            WITH l AS (
              SELECT {clave} AS clave, {nombre} AS nombre, vl.unidades, vl.unidades - dv.u AS quedan,
                     (vl.total - vl.impuesto_valor) AS neto, coalesce(lc.costo, 0) AS costo,
                     p.tipo <> 'servicio' AND (lc.n = 0 OR lc.nulos > 0) AS sin_costo
              FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id {DE_PRODUCTO} {DEVUELTO} {COSTO}
              WHERE {VENTA} AND {PRODUCTO.format(col='vl.producto_id')})
            SELECT clave, nombre, sum(quedan) AS unidades,
                   coalesce(round(sum(neto * quedan::numeric / unidades) FILTER (WHERE NOT sin_costo)), 0) AS neto,
                   coalesce(round(sum(costo * quedan::numeric / unidades) FILTER (WHERE NOT sin_costo)), 0) AS costo,
                   coalesce(round(sum(neto * quedan::numeric / unidades) FILTER (WHERE sin_costo)), 0) AS neto_sin_costo,
                   count(*) FILTER (WHERE sin_costo) AS sin_costo
            FROM l GROUP BY 1, 2""", f)

    def margen(self, f):
        resultado = []
        for x in self.lineas_con_costo(f, f["agrupar"]):
            neto, costo = int(x["neto"]), int(x["costo"])
            resultado.append({"nombre": x["nombre"], "unidades": int(x["unidades"]), "neto": neto, "costo": costo, "utilidad": neto - costo,
                              "margen": pct(neto - costo, neto), "sin_costo": x["sin_costo"]})
        if f["orden"] == "utilidad":
            resultado.sort(key=lambda r: (-r["utilidad"], r["nombre"]))
        else:
            signo = -1 if f["orden"] == "mejor" else 1
            resultado.sort(key=lambda r: (r["margen"] is None, signo * (r["margen"] or 0), r["nombre"]))
        neto = sum(r["neto"] for r in resultado)
        return {"filas": resultado, "totales": {"margen": pct(sum(r["utilidad"] for r in resultado), neto)}}

    def resultados(self, f):
        lineas = self.lineas_con_costo({**f, "u": None, "p": None})
        neto = sum(int(x["neto"]) for x in lineas)
        sin_costo = sum(int(x["neto_sin_costo"]) for x in lineas)
        costo = sum(int(x["costo"]) for x in lineas)
        gastos = self.sql(f"""SELECT coalesce(sum(g.valor), 0) AS total FROM gasto g WHERE g.empresa_id = :e AND g.sede_id = {SEDES}
                              AND g.fecha BETWEEN :d AND :h AND NOT EXISTS (SELECT 1 FROM gasto_anulacion ga WHERE ga.gasto_id = g.id)""", f)
        gastos = int(gastos[0]["total"])
        ventas = neto + sin_costo
        utilidad = ventas - costo - sin_costo
        filas = [("Ventas sin IVA (menos devoluciones)", ventas), ("Costo de ventas", -costo)]
        if sin_costo:
            filas.append(("Ventas sin costo registrado (no entran a la utilidad)", -sin_costo))
        filas += [("Utilidad bruta", utilidad), ("Gastos", -gastos), ("Resultado", utilidad - gastos)]
        return {"filas": [{"concepto": c, "valor": v, "porcentaje": pct(v, ventas)} for c, v in filas]}

    # ---------- Inventario ----------

    def existencias(self, f):
        filas = self.sql(f"""
            SELECT p.nombre AS producto, coalesce(c.nombre, '') AS categoria, coalesce(lab.nombre, '') AS laboratorio, s.nombre AS sede,
                   sum(e.unidades) AS unidades, p.unidad_minima, p.minimo_u, max(cp.costo_unitario_milesimas) AS costo_m
            FROM existencia e JOIN producto p ON p.id = e.producto_id JOIN sede s ON s.id = e.sede_id
            LEFT JOIN categoria c ON c.id = p.categoria_id LEFT JOIN laboratorio lab ON lab.id = p.laboratorio_id
            LEFT JOIN costo_promedio cp ON cp.sede_id = e.sede_id AND cp.producto_id = e.producto_id
            WHERE e.empresa_id = :e AND e.sede_id = {SEDES} AND e.unidades <> 0 AND {PRODUCTO.format(col='e.producto_id')}
            GROUP BY p.id, p.nombre, c.nombre, lab.nombre, s.id, s.nombre, p.unidad_minima, p.minimo_u
            ORDER BY p.nombre, s.nombre""", f)
        resultado = []
        for x in filas:
            unidades = int(x["unidades"])
            costo = x["costo_m"]
            estado = "Negativo" if unidades < 0 else "Bajo el mínimo" if x["minimo_u"] and unidades < x["minimo_u"] else ""
            resultado.append({"producto": x["producto"], "categoria": x["categoria"], "laboratorio": x["laboratorio"], "sede": x["sede"],
                              "unidades": unidades, "unidad": x["unidad_minima"], "estado": estado,
                              "costo_unitario": round(costo / 1000, 2) if costo is not None else None,
                              "valor_costo": round(unidades * costo / 1000) if costo is not None else 0})
        return {"filas": resultado}

    def rotacion(self, f):
        filas = self.sql(f"""
            WITH vend AS (
              SELECT vl.producto_id, sum(vl.unidades - dv.u) AS u
              FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id {DEVUELTO}
              WHERE {VENTA} AND {PRODUCTO.format(col='vl.producto_id')} GROUP BY 1),
            ex AS (
              SELECT e.producto_id, sum(e.unidades) AS u FROM existencia e
              WHERE e.empresa_id = :e AND e.sede_id = {SEDES} AND e.unidades <> 0 AND {PRODUCTO.format(col='e.producto_id')} GROUP BY 1)
            SELECT p.nombre, coalesce(vend.u, 0) AS vendidas, coalesce(ex.u, 0) AS existencia
            FROM producto p LEFT JOIN vend ON vend.producto_id = p.id LEFT JOIN ex ON ex.producto_id = p.id
            WHERE p.empresa_id = :e AND (vend.u IS NOT NULL OR ex.u IS NOT NULL)
            ORDER BY coalesce(vend.u, 0) DESC, p.nombre""", {**f, "u": None})
        dias = (f["h"] - f["d"]).days + 1
        resultado = []
        for x in filas:
            vendidas, existencia = int(x["vendidas"]), int(x["existencia"])
            promedio = vendidas / dias
            resultado.append({"producto": x["nombre"], "vendidas": vendidas, "existencia": existencia, "promedio_diario": round(promedio, 1),
                              "dias_inventario": round(existencia / promedio) if promedio > 0 and existencia > 0 else None})
        return {"filas": resultado, "totales": {"promedio_diario": round(sum(r["vendidas"] for r in resultado) / dias, 1)}}

    def quietos(self, f):
        corte = f["hoy"] - timedelta(days=f["dias"])
        filas = self.sql(f"""
            WITH ex AS (
              SELECT e.producto_id, sum(e.unidades) AS u,
                     round(sum(e.unidades * coalesce(cp.costo_unitario_milesimas, 0)) / 1000.0) AS valor
              FROM existencia e LEFT JOIN costo_promedio cp ON cp.sede_id = e.sede_id AND cp.producto_id = e.producto_id
              WHERE e.empresa_id = :e AND e.sede_id = {SEDES} AND e.unidades <> 0 GROUP BY 1 HAVING sum(e.unidades) > 0)
            SELECT p.nombre, ex.u, ex.valor,
                   (SELECT max(v.finalizada_en) FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
                    WHERE vl.empresa_id = :e AND vl.producto_id = ex.producto_id AND v.sede_id = {SEDES} AND v.estado IN {VENDIDAS}) AS ultima
            FROM ex JOIN producto p ON p.id = ex.producto_id
            WHERE p.tipo <> 'servicio' AND (p.creado_en AT TIME ZONE :tz)::date < :corte
            ORDER BY ex.valor DESC, p.nombre""", f, corte=corte)
        resultado = []
        for x in filas:
            ultima = x["ultima"].astimezone(f["zona"]).date() if x["ultima"] else None
            if ultima and ultima >= corte:
                continue
            resultado.append({"producto": x["nombre"], "existencia": int(x["u"]), "ultima_venta": ultima,
                              "dias_sin_venta": (f["hoy"] - ultima).days if ultima else None, "valor_costo": int(x["valor"])})
        return {"filas": resultado, "resumen": [{"titulo": "Productos quietos", "valor": len(resultado), "tipo": "entero"},
                                                {"titulo": "Sin ventas desde", "valor": corte, "tipo": "fecha"}]}

    def vencimientos(self, f):
        rojo = int((f.get("semaforo") or {}).get("rojo_dias", 30))
        filas = self.sql(f"""
            SELECT p.nombre AS producto, l.numero AS lote, l.vence_en, s.nombre AS sede, sum(e.unidades) AS unidades,
                   round(sum(e.unidades) * coalesce(max(cp.costo_unitario_milesimas), 0) / 1000.0) AS valor
            FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id JOIN sede s ON s.id = e.sede_id
            LEFT JOIN costo_promedio cp ON cp.sede_id = e.sede_id AND cp.producto_id = e.producto_id
            WHERE e.empresa_id = :e AND e.sede_id = {SEDES} AND e.unidades > 0 AND l.vence_en IS NOT NULL AND l.vence_en <= :limite
              AND {PRODUCTO.format(col='e.producto_id')}
            GROUP BY p.nombre, l.id, l.numero, l.vence_en, s.id, s.nombre ORDER BY l.vence_en, p.nombre""",
                         f, limite=f["hoy"] + timedelta(days=f["dias"]))
        resultado = []
        for x in filas:
            dias = (x["vence_en"] - f["hoy"]).days
            estado = "Vencido" if dias < 0 else f"Vence en {rojo} días o menos" if dias <= rojo else "Por vencer"
            resultado.append({"producto": x["producto"], "lote": x["lote"], "vence_en": x["vence_en"], "dias": dias, "estado": estado,
                              "sede": x["sede"], "unidades": int(x["unidades"]), "valor_costo": int(x["valor"])})
        return {"filas": resultado, "resumen": [
            {"titulo": "Lotes vencidos", "valor": sum(1 for r in resultado if r["dias"] < 0), "tipo": "entero"},
            {"titulo": "Lotes por vencer", "valor": sum(1 for r in resultado if r["dias"] >= 0), "tipo": "entero"}]}

    def mermas(self, f):
        filas = self.sql(f"""
            SELECT m.ocurrido_en, m.tipo, p.nombre AS producto, l.numero AS lote, -m.unidades AS unidades, m.motivo, u.nombre AS usuario,
                   s.nombre AS sede, round(-m.unidades * coalesce(m.costo_unitario_milesimas, 0) / 1000.0) AS costo
            FROM movimiento_inventario m JOIN producto p ON p.id = m.producto_id JOIN lote l ON l.id = m.lote_id
            JOIN sede s ON s.id = m.sede_id LEFT JOIN usuario u ON u.id = m.usuario_id
            WHERE m.empresa_id = :e AND m.sede_id = {SEDES} AND m.tipo IN ('merma', 'ajuste_negativo')
              AND m.ocurrido_en >= :ti AND m.ocurrido_en < :tf AND {PRODUCTO.format(col='m.producto_id')}
            ORDER BY m.ocurrido_en""", f)
        return {"filas": [{"fecha": x["ocurrido_en"], "tipo": "Merma" if x["tipo"] == "merma" else "Ajuste negativo", "producto": x["producto"],
                           "lote": x["lote"], "unidades": int(x["unidades"]), "motivo": x["motivo"], "usuario": x["usuario"], "sede": x["sede"],
                           "costo_total": int(x["costo"])} for x in filas]}

    def diferencias_conteo(self, f):
        filas = self.sql(f"""
            SELECT co.cerrado_en, ub.codigo AS ubicacion, p.nombre AS producto, l.numero AS lote, cl.unidades_sistema AS sistema,
                   cl.unidades_contadas AS contadas, u.nombre AS usuario, cp.costo_unitario_milesimas AS costo_m
            FROM conteo_linea cl JOIN conteo co ON co.id = cl.conteo_id JOIN ubicacion ub ON ub.id = co.ubicacion_id
            JOIN lote l ON l.id = cl.lote_id JOIN producto p ON p.id = l.producto_id
            LEFT JOIN costo_promedio cp ON cp.sede_id = ub.sede_id AND cp.producto_id = p.id LEFT JOIN usuario u ON u.id = co.cerrado_por
            WHERE co.empresa_id = :e AND co.estado = 'cerrado' AND ub.sede_id = {SEDES} AND co.cerrado_en >= :ti AND co.cerrado_en < :tf
              AND cl.unidades_contadas <> cl.unidades_sistema AND {PRODUCTO.format(col='p.id')}
            ORDER BY co.cerrado_en, p.nombre""", f)
        resultado = []
        for x in filas:
            diferencia = x["contadas"] - x["sistema"]
            resultado.append({"fecha": x["cerrado_en"], "ubicacion": x["ubicacion"], "producto": x["producto"], "lote": x["lote"],
                              "sistema": x["sistema"], "contadas": x["contadas"], "diferencia": diferencia,
                              "valor_diferencia": round(diferencia * (x["costo_m"] or 0) / 1000), "usuario": x["usuario"]})
        return {"filas": resultado}

    # ---------- Compras ----------

    def compras_proveedor(self, f):
        filas = self.sql(f"""
            WITH c AS (
              SELECT c.proveedor_id, count(*) AS facturas, sum(c.subtotal) AS subtotal, sum(c.impuestos) AS iva, sum(c.total) AS total
              FROM compra c WHERE c.empresa_id = :e AND c.sede_id = {SEDES} AND c.fecha_factura BETWEEN :d AND :h GROUP BY 1),
            dp AS (
              SELECT dp.proveedor_id, sum(dp.total) AS total FROM devolucion_proveedor dp
              WHERE dp.empresa_id = :e AND dp.sede_id = {SEDES} AND dp.creado_en >= :ti AND dp.creado_en < :tf GROUP BY 1)
            SELECT pr.nombre, pr.nit, pr.dv, coalesce(c.facturas, 0) AS facturas, coalesce(c.subtotal, 0) AS subtotal,
                   coalesce(c.iva, 0) AS iva, coalesce(c.total, 0) AS total, coalesce(dp.total, 0) AS devoluciones
            FROM proveedor pr LEFT JOIN c ON c.proveedor_id = pr.id LEFT JOIN dp ON dp.proveedor_id = pr.id
            WHERE pr.empresa_id = :e AND (c.proveedor_id IS NOT NULL OR dp.proveedor_id IS NOT NULL)
            ORDER BY coalesce(c.total, 0) DESC, pr.nombre""", f)
        resultado = [{"proveedor": x["nombre"], "nit": f"{x['nit']}-{x['dv']}" if x["dv"] is not None else x["nit"],
                      "facturas": x["facturas"], "subtotal": int(x["subtotal"]), "iva": int(x["iva"]), "total": int(x["total"]),
                      "devoluciones": int(x["devoluciones"]), "neto": int(x["total"]) - int(x["devoluciones"])} for x in filas]
        return {"filas": participacion(resultado, "neto"), "totales": {"participacion": 100 if resultado else None}}

    def ventas_perdidas(self, f):
        filas = self.sql(f"""
            SELECT p.nombre, count(*) AS registros, sum(vp.unidades) AS unidades,
                   count(*) FILTER (WHERE vp.resultado = 'equivalente') AS equivalente, count(*) FILTER (WHERE vp.resultado = 'parcial') AS parcial,
                   count(*) FILTER (WHERE vp.resultado = 'nada') AS nada, mode() WITHIN GROUP (ORDER BY eq.nombre) AS equivalente_frecuente,
                   max(vp.creado_en) AS ultima,
                   (SELECT coalesce(sum(e.unidades), 0) FROM existencia e WHERE e.empresa_id = :e AND e.producto_id = p.id
                      AND e.sede_id = {SEDES}) AS existencia
            FROM venta_perdida vp JOIN producto p ON p.id = vp.producto_id LEFT JOIN producto eq ON eq.id = vp.equivalente_id
            WHERE vp.empresa_id = :e AND vp.sede_id = {SEDES} AND vp.creado_en >= :ti AND vp.creado_en < :tf
              AND {USUARIO.format(col='vp.usuario_id')} AND {PRODUCTO.format(col='vp.producto_id')}
            GROUP BY p.id, p.nombre ORDER BY count(*) DESC, p.nombre""", f)
        resultado = [{"producto": x["nombre"], "registros": x["registros"], "unidades": int(x["unidades"]), "equivalente": x["equivalente"],
                      "parcial": x["parcial"], "nada": x["nada"], "recuperado": pct(x["equivalente"] + x["parcial"], x["registros"]),
                      "equivalente_frecuente": x["equivalente_frecuente"], "existencia": int(x["existencia"]), "ultima": x["ultima"]}
                     for x in filas]
        registros = sum(r["registros"] for r in resultado)
        recuperadas = sum(r["equivalente"] + r["parcial"] for r in resultado)
        return {"filas": resultado, "totales": {"recuperado": pct(recuperadas, registros)}, "resumen": [
            {"titulo": "Ventas perdidas", "valor": registros, "tipo": "entero"},
            {"titulo": "Recuperadas con un equivalente", "valor": recuperadas, "tipo": "entero"},
            {"titulo": "Recuperado", "valor": pct(recuperadas, registros), "tipo": "porcentaje"}]}

    def evolucion_costos(self, f):
        filas = self.sql(f"""
            SELECT c.fecha_factura, p.nombre AS producto, pr.nombre AS proveedor, pre.nombre AS presentacion, cl.cantidad, cl.costo,
                   cl.costo_unitario_milesimas, cl.costo_anterior_milesimas
            FROM compra_linea cl JOIN compra c ON c.id = cl.compra_id JOIN producto p ON p.id = cl.producto_id
            JOIN proveedor pr ON pr.id = c.proveedor_id JOIN presentacion pre ON pre.id = cl.presentacion_id
            WHERE c.empresa_id = :e AND c.sede_id = {SEDES} AND c.fecha_factura BETWEEN :d AND :h AND {PRODUCTO.format(col='cl.producto_id')}
            ORDER BY p.nombre, c.fecha_factura, c.creado_en""", f)
        resultado = []
        for x in filas:
            actual, anterior = x["costo_unitario_milesimas"], x["costo_anterior_milesimas"]
            resultado.append({"fecha": x["fecha_factura"], "producto": x["producto"], "proveedor": x["proveedor"], "presentacion": x["presentacion"],
                              "cantidad": x["cantidad"], "costo": int(x["costo"]), "costo_unitario": round(actual / 1000, 2),
                              "costo_anterior": round(anterior / 1000, 2) if anterior else None,
                              "variacion_costo": pct(actual - anterior, anterior) if anterior else None})
        return {"filas": resultado}

    # ---------- Caja y dinero ----------

    def cierres(self, f):
        filas = self.sql(f"""
            SELECT t.id, t.cerrado_en, ca.nombre AS caja, u.nombre AS cajero, u.id AS cajero_id,
                   sum(a.esperado) AS esperado, sum(a.contado) AS contado,
                   coalesce(-sum(a.diferencia) FILTER (WHERE a.diferencia < 0), 0) AS faltante,
                   coalesce(sum(a.diferencia) FILTER (WHERE a.diferencia > 0), 0) AS sobrante
            FROM turno t JOIN arqueo a ON a.turno_id = t.id JOIN caja ca ON ca.id = t.caja_id JOIN usuario u ON u.id = t.usuario_id
            WHERE t.empresa_id = :e AND t.estado = 'cerrado' AND t.sede_id = {SEDES} AND t.cerrado_en >= :ti AND t.cerrado_en < :tf
              AND {USUARIO.format(col='t.usuario_id')}
              -- Solo el cierre vigente: los arqueos de un cierre anulado quedan en el historial (RN-TUR-06)
              AND a.creado_en > coalesce((SELECT max(an.creado_en) FROM cierre_anulacion an WHERE an.turno_id = t.id), '-infinity')
            GROUP BY t.id, t.cerrado_en, ca.nombre, u.id, u.nombre ORDER BY t.cerrado_en""", f)
        turnos = [{"cerrado": x["cerrado_en"], "caja": x["caja"], "cajero": x["cajero"], "cajero_id": x["cajero_id"], "turnos": 1,
                   "esperado": int(x["esperado"]), "contado": int(x["contado"]), "faltante": int(x["faltante"]),
                   "sobrante": int(x["sobrante"])} for x in filas]
        if f["agrupar"] == "cajero":
            por = {}
            for t in turnos:
                g = por.setdefault(t["cajero_id"], {"cerrado": None, "caja": None, "cajero": t["cajero"], "turnos": 0, "esperado": 0,
                                                     "contado": 0, "faltante": 0, "sobrante": 0})
                for campo in ("turnos", "esperado", "contado", "faltante", "sobrante"):
                    g[campo] += t[campo]
                g["cerrado"] = t["cerrado"]
            turnos = sorted(por.values(), key=lambda g: g["cajero"])
        for t in turnos:
            t.pop("cajero_id", None)
            t["diferencia"] = t["contado"] - t["esperado"]
            t["estado"] = "Cuadrado" if not t["faltante"] and not t["sobrante"] else "Faltante" if t["diferencia"] < 0 else "Sobrante"
        return {"filas": turnos, "resumen": [
            {"titulo": "Turnos cerrados", "valor": sum(t["turnos"] for t in turnos), "tipo": "entero"},
            {"titulo": "Faltantes", "valor": sum(t["faltante"] for t in turnos), "tipo": "dinero"},
            {"titulo": "Sobrantes", "valor": sum(t["sobrante"] for t in turnos), "tipo": "dinero"}]}

    def ingresos_retiros(self, f):
        filas = self.sql(f"""
            SELECT mc.creado_en, mc.tipo, mc.valor, mc.motivo, u.nombre AS usuario, ca.nombre AS caja
            FROM movimiento_caja mc JOIN turno t ON t.id = mc.turno_id JOIN caja ca ON ca.id = t.caja_id
            LEFT JOIN usuario u ON u.id = mc.usuario_id
            WHERE mc.empresa_id = :e AND mc.tipo IN ('ingreso', 'retiro') AND t.sede_id = {SEDES}
              AND mc.creado_en >= :ti AND mc.creado_en < :tf AND {USUARIO.format(col='mc.usuario_id')}
            ORDER BY mc.creado_en""", f)
        resultado = [{"fecha": x["creado_en"], "tipo": "Ingreso" if x["tipo"] == "ingreso" else "Retiro", "caja": x["caja"],
                      "valor": abs(int(x["valor"])), "motivo": x["motivo"], "usuario": x["usuario"]} for x in filas]
        return {"filas": resultado, "resumen": [
            {"titulo": "Ingresos", "valor": sum(r["valor"] for r in resultado if r["tipo"] == "Ingreso"), "tipo": "dinero"},
            {"titulo": "Retiros", "valor": sum(r["valor"] for r in resultado if r["tipo"] == "Retiro"), "tipo": "dinero"}]}

    def gastos_categoria(self, f):
        filas = self.sql(f"""
            SELECT cg.nombre, count(*) AS gastos, sum(g.valor) AS total,
                   coalesce(sum(g.valor) FILTER (WHERE g.origen = 'caja'), 0) AS caja,
                   coalesce(sum(g.valor) FILTER (WHERE g.origen = 'caja_menor'), 0) AS caja_menor,
                   coalesce(sum(g.valor) FILTER (WHERE g.origen = 'banco'), 0) AS banco
            FROM gasto g JOIN categoria_gasto cg ON cg.id = g.categoria_id
            WHERE g.empresa_id = :e AND g.sede_id = {SEDES} AND g.fecha BETWEEN :d AND :h
              AND NOT EXISTS (SELECT 1 FROM gasto_anulacion ga WHERE ga.gasto_id = g.id)
            GROUP BY cg.id, cg.nombre ORDER BY sum(g.valor) DESC, cg.nombre""", f)
        resultado = [{"categoria": x["nombre"], "gastos": x["gastos"], "caja": int(x["caja"]), "caja_menor": int(x["caja_menor"]),
                      "banco": int(x["banco"]), "total": int(x["total"])} for x in filas]
        return {"filas": participacion(resultado, "total"), "totales": {"participacion": 100 if resultado else None}}

    # ---------- Promociones ----------

    def promociones(self, f):
        filas = self.sql(f"""
            SELECT pr.nombre, pr.tipo, pr.estado, count(DISTINCT vl.venta_id) AS ventas, sum(vl.unidades - dv.u) AS unidades,
                   sum(vl.total - dv.valor) AS neto, sum(vl.descuento_promocion) AS descuento, sum(vl.bruto) AS bruto
            FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN promocion pr ON pr.id = vl.promocion_id {DEVUELTO}
            WHERE {VENTA} GROUP BY pr.id, pr.nombre, pr.tipo, pr.estado ORDER BY sum(vl.total - dv.valor) DESC, pr.nombre""", f)
        resultado = [{"promocion": x["nombre"], "tipo": TIPOS_PROMOCION.get(x["tipo"], x["tipo"]), "estado": ESTADOS_PROMOCION.get(x["estado"], x["estado"]),
                      "ventas": x["ventas"], "unidades": int(x["unidades"]), "neto": int(x["neto"]), "descuento": int(x["descuento"]),
                      "porcentaje": pct(int(x["descuento"]), int(x["bruto"]))} for x in filas]
        return {"filas": resultado}

    # ---------- Piloto ----------

    def medicion_piloto(self, f):
        """ F4-04: cada dato por separado y por semana (lunes a domingo, hora de Bogotá); después se juntan """
        def semana(columna):
            return f"date_trunc('week', {columna} AT TIME ZONE '{ZONA}')::date"

        def rango(tabla, columna):
            return f"{tabla}.empresa_id = :e AND {tabla}.sede_id = {SEDES} AND {tabla}.{columna} >= :ti AND {tabla}.{columna} < :tf"
        consultas = [
            f"""SELECT {semana('v.finalizada_en')} AS semana, count(*) AS ventas, count(v.segundos_atencion) AS medidas,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY v.segundos_atencion) AS segundos
                FROM venta v WHERE {VENTA} GROUP BY 1""",
            f"""SELECT {semana('vp.creado_en')} AS semana, count(*) AS perdidas, count(*) FILTER (WHERE vp.resultado <> 'nada') AS recuperadas
                FROM venta_perdida vp WHERE {rango('vp', 'creado_en')} GROUP BY 1""",
            f"""SELECT {semana('v.finalizada_en')} AS semana, count(*) AS lineas,
                       count(*) FILTER (WHERE pe.factor_unidades < ce.factor_unidades) AS fraccionadas,
                       coalesce(sum(vl.unidades - dv.u) FILTER (WHERE pr.tipo = 'liquidacion'), 0) AS liquidadas,
                       coalesce(sum(vl.total - dv.valor) FILTER (WHERE pr.tipo = 'liquidacion'), 0) AS liquidado
                FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN producto p ON p.id = vl.producto_id
                JOIN presentacion pe ON pe.id = vl.presentacion_id LEFT JOIN presentacion ce ON ce.id = p.presentacion_cerrada_id
                LEFT JOIN promocion pr ON pr.id = vl.promocion_id {DEVUELTO} WHERE {VENTA} GROUP BY 1""",
            f"""SELECT {semana('m.ocurrido_en')} AS semana, -sum(m.unidades) AS vencidas FROM movimiento_inventario m
                JOIN ajuste a ON a.id = m.documento_id WHERE {rango('m', 'ocurrido_en')} AND m.tipo = 'merma' AND m.documento_tipo = 'ajuste'
                AND a.motivo_codigo = 'vencido' GROUP BY 1""",
            f"""SELECT {semana('a.creado_en')} AS semana, count(*) AS alertas,
                       count(*) FILTER (WHERE a.vista_por IS NOT NULL OR a.resuelta_por IS NOT NULL) AS atendidas
                FROM alerta a WHERE {rango('a', 'creado_en')} GROUP BY 1""",
            # El reporte SISMED es de toda la droguería, no de una sede
            f"""SELECT {semana('x.creado_en')} AS semana, count(*) AS sismed FROM sismed_archivo x
                WHERE x.empresa_id = :e AND x.creado_en >= :ti AND x.creado_en < :tf GROUP BY 1""",
        ]
        semanas = {}
        for consulta in consultas:
            for x in self.sql(consulta, f):
                semanas.setdefault(x["semana"], {}).update({k: v for k, v in x.items() if k != "semana"})
        enteros = ["ventas", "perdidas", "recuperadas", "liquidadas", "liquidado", "vencidas", "fraccionadas", "alertas", "atendidas", "sismed"]
        resultado = [{"semana": f"{d.day} de {MESES[d.month - 1]} de {d.year}", **{k: int(x.get(k) or 0) for k in enteros},
                      "segundos": round(x["segundos"]) if x.get("segundos") is not None else None,
                      "recuperado": pct(x.get("recuperadas") or 0, x.get("perdidas") or 0), "fraccion": pct(x.get("fraccionadas") or 0, x.get("lineas") or 0),
                      "_lineas": x.get("lineas") or 0} for d, x in sorted(semanas.items())]
        total = {k: sum(r[k] for r in resultado) for k in (*enteros, "_lineas")}
        mediana = self.sql(f"SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY v.segundos_atencion) AS s FROM venta v WHERE {VENTA}", f)[0]["s"]
        segundos = round(mediana) if mediana is not None else None
        return {"filas": resultado, "totales": {"segundos": segundos, "recuperado": pct(total["recuperadas"], total["perdidas"]),
                                                "fraccion": pct(total["fraccionadas"], total["_lineas"])}, "resumen": [
            {"titulo": "Segundos por venta (mediana)", "valor": segundos, "tipo": "entero"},
            {"titulo": "Ventas perdidas recuperadas", "valor": pct(total["recuperadas"], total["perdidas"]), "tipo": "porcentaje"},
            {"titulo": "Vendido en liquidación", "valor": total["liquidado"], "tipo": "dinero"},
            {"titulo": "Alertas atendidas", "valor": pct(total["atendidas"], total["alertas"]), "tipo": "porcentaje"}]}

    # ---------- Apoyo de la pantalla ----------

    def usuarios(self):
        return self.db.execute(text("SELECT id, nombre FROM usuario WHERE empresa_id = :e ORDER BY nombre"), {"e": self.empresa_id}).mappings().all()

    def contadores(self):
        return self.db.execute(text("""
            SELECT count(DISTINCT u.id) FILTER (WHERE u.activo) AS activos, count(DISTINCT u.id) AS total
            FROM usuario u JOIN usuario_rol ur ON ur.usuario_id = u.id JOIN rol r ON r.id = ur.rol_id
            WHERE u.empresa_id = :e AND r.plantilla = 'contador'"""), {"e": self.empresa_id}).mappings().first()
