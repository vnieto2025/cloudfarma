"""
Motor de promociones (12-promociones, F3-01 bloque 6). Función pura: la caja (PWA) usa la misma regla en
frontend/src/utils/promociones.js y las pruebas comparan ambas con casos compartidos y con propiedades (Hypothesis).

Una promoción, ya convertida a diccionario (promocion_publica):
    id, nombre, tipo: descuento | precio | liquidacion
    porcentaje (descuento), precio + presentacion_id (precio especial por unidad de esa presentación),
    escalones [{dias, porcentaje}] (liquidación por vencimiento, RN-PRM-05)
    productos, laboratorios, categorias, poblaciones: listas; vacía = cualquiera (se cumplen todas las que tengan algo)
    sedes (vacía = todas), desde / hasta (AAAA-MM-DD), dias (1 = lunes … 7 = domingo; vacía = todos), hora_desde / hora_hasta (HH:MM)
    acumulable, prioridad, incluye_controlados

La línea: producto_id, presentacion_id, laboratorio_id, categoria_id, poblacion, controlado, sede_id, cantidad, unidades, bruto y
lotes [{unidades, dias}] (de dónde sale, con los días que le faltan para vencer; la liquidación aplica solo a esas unidades, RN-LOT-04).
El momento: fecha (AAAA-MM-DD), dia (1-7), hora (HH:MM).

RN-PRM-01: gana la mejor para el cliente entre las no acumulables; las acumulables se suman encima. Nunca más que el bruto.
RN-PRM-03: los controlados no reciben promociones salvo que la promoción lo diga.
"""


def redondear(x: float) -> int:
    """ Igual que round() de Python (al par en los empates) y que redondear() de la caja """
    return round(x)


def vigente(p: dict, sede_id, momento: dict) -> bool:
    if p.get("sedes") and str(sede_id) not in [str(s) for s in p["sedes"]]:
        return False
    if p.get("desde") and momento["fecha"] < p["desde"]:
        return False
    if p.get("hasta") and momento["fecha"] > p["hasta"]:
        return False
    if p.get("dias") and momento["dia"] not in p["dias"]:
        return False
    if p.get("hora_desde") and momento["hora"] < p["hora_desde"]:
        return False
    if p.get("hora_hasta") and momento["hora"] >= p["hora_hasta"]:
        return False
    return True


def alcanza(p: dict, linea: dict) -> bool:
    if linea.get("controlado") and not p.get("incluye_controlados"):
        return False
    for campo, clave in (("productos", "producto_id"), ("laboratorios", "laboratorio_id"), ("categorias", "categoria_id"),
                         ("poblaciones", "poblacion")):
        valores = p.get(campo) or []
        if valores and str(linea.get(clave)) not in [str(v) for v in valores]:
            return False
    return True


def porcentaje_liquidacion(escalones: list, dias) -> int:
    """ El escalón más estrecho que cumple: con 12 días y escalones 90/60/30 aplica el de 30 """
    if dias is None or dias < 0:
        return 0
    cumplen = [e for e in escalones or [] if dias <= int(e["dias"])]
    return int(min(cumplen, key=lambda e: int(e["dias"]))["porcentaje"]) if cumplen else 0


def descuento_de(p: dict, linea: dict) -> int:
    bruto = linea["bruto"]
    if p["tipo"] == "descuento":
        return min(bruto, redondear(bruto * int(p.get("porcentaje") or 0) / 100))
    if p["tipo"] == "precio":
        if str(p.get("presentacion_id")) != str(linea["presentacion_id"]) or p.get("precio") is None:
            return 0
        return max(0, bruto - int(p["precio"]) * linea["cantidad"])
    if p["tipo"] == "liquidacion":
        if not linea["unidades"]:
            return 0
        total = 0
        for lote in linea.get("lotes") or []:
            pct = porcentaje_liquidacion(p.get("escalones"), lote.get("dias"))
            if pct:
                total += redondear(redondear(bruto * lote["unidades"] / linea["unidades"]) * pct / 100)
        return min(bruto, total)
    return 0


def aplicar(linea: dict, promociones: list, momento: dict) -> dict:
    """ {descuento, promocion_id, nombre, liquidacion (parte del descuento que es liquidación), aplicadas [{id, nombre, tipo, descuento}]} """
    candidatas = []
    for p in promociones:
        if not vigente(p, linea.get("sede_id"), momento) or not alcanza(p, linea):
            continue
        valor = descuento_de(p, linea)
        if valor > 0:
            candidatas.append((p, valor))
    unicas = [c for c in candidatas if not c[0].get("acumulable")]
    elegidas = []
    if unicas:
        # La mejor para el cliente; en empate, la de mayor prioridad y luego la de identificador menor (determinista)
        elegidas.append(sorted(unicas, key=lambda c: (-c[1], -int(c[0].get("prioridad") or 0), str(c[0]["id"])))[0])
    elegidas += sorted([c for c in candidatas if c[0].get("acumulable")], key=lambda c: str(c[0]["id"]))
    restante, aplicadas = linea["bruto"], []
    for p, valor in elegidas:
        valor = min(valor, restante)
        if valor <= 0:
            continue
        restante -= valor
        aplicadas.append({"id": str(p["id"]), "nombre": p["nombre"], "tipo": p["tipo"], "descuento": valor})
    principal = max(aplicadas, key=lambda a: a["descuento"]) if aplicadas else None
    return {
        "descuento": sum(a["descuento"] for a in aplicadas),
        "promocion_id": principal["id"] if principal else None, "nombre": principal["nombre"] if principal else None,
        "liquidacion": sum(a["descuento"] for a in aplicadas if a["tipo"] == "liquidacion"),
        "aplicadas": aplicadas,
    }


# ---------- Lotes de los que sale cada línea (copia de asignar en frontend/src/utils/existencias.js) ----------

def asignar_simulado(factor_caja, filas: list, unidades: int, por_caja: bool, lote_preferido=None) -> list:
    """ Misma simulación que la caja: [(fila, unidades)] y descuenta de `filas` (copia de trabajo, en orden FEFO).
        Cajas completas solo de cajas cerradas; sueltas primero de cajas abiertas y luego se abre la del lote que vence primero """
    f = factor_caja
    candidatos = [c for _, c in sorted(enumerate([c for c in filas if c["unidades"] > 0]),
                                       key=lambda x: ((str(x[1]["lote_id"]) != str(lote_preferido)), x[0]))]
    tomado = {}

    def tomar(c, cantidad):
        if cantidad > 0:
            tomado[id(c)] = (c, tomado.get(id(c), (c, 0))[1] + cantidad)

    if f and por_caja and unidades % f == 0:
        cajas = unidades // f
        for c in candidatos:
            usar = min((c["unidades"] - c["caja_abierta"]) // f, cajas)
            tomar(c, usar * f)
            cajas -= usar
            if not cajas:
                break
    elif f:
        pendiente = unidades
        for c in candidatos:
            usar = min(c["caja_abierta"], pendiente)
            tomar(c, usar)
            pendiente -= usar
            if not pendiente:
                break
        for c in candidatos:
            if not pendiente:
                break
            usar = min((c["unidades"] - c["caja_abierta"]) // f * f, pendiente)
            tomar(c, usar)
            pendiente -= usar
    else:
        pendiente = unidades
        for c in candidatos:
            usar = min(c["unidades"], pendiente)
            tomar(c, usar)
            pendiente -= usar
            if not pendiente:
                break
    asignaciones = list(tomado.values())
    for c, u in asignaciones:
        c["unidades"] -= u
        c["caja_abierta"] = c["unidades"] % f if f else 0
    return asignaciones


def existencias_de_sede(db, sede_id, producto_ids, hoy) -> dict:
    """ {producto_id: [fila]} vendibles en orden FEFO: la misma consulta que el catálogo de la caja (Class/Caja.catalogo) """
    from sqlalchemy import text
    filas = {}
    if not producto_ids:
        return filas
    for f in db.execute(text("""
            SELECT e.producto_id, e.lote_id, l.vence_en, e.unidades, e.unidades_caja_abierta
            FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id
            WHERE e.sede_id = :s AND e.producto_id = ANY(:p) AND e.unidades > 0 AND u.activo AND u.vendible
              AND (l.vence_en IS NULL OR l.vence_en >= :hoy)
            ORDER BY e.producto_id, l.vence_en NULLS LAST, u.prioridad_venta, l.creado_en"""),
            {"s": sede_id, "p": list(producto_ids), "hoy": hoy}).all():
        filas.setdefault(f[0], []).append({"lote_id": f[1], "vence_en": f[2], "unidades": f[3], "caja_abierta": f[4]})
    return filas


def dias_para_vencer(vence_en, hoy):
    return (vence_en - hoy).days if vence_en else None


# ---------- Promociones vigentes de la empresa ----------

def promocion_publica(p) -> dict:
    """ Lo que el motor (y la caja) necesita de una promoción """
    alcance = p.alcance or {}
    return {
        "id": str(p.id), "nombre": p.nombre, "tipo": p.tipo, "porcentaje": p.porcentaje, "precio": p.precio,
        "presentacion_id": str(p.presentacion_id) if p.presentacion_id else None, "escalones": p.escalones or [],
        "productos": [str(x) for x in alcance.get("productos") or []], "laboratorios": [str(x) for x in alcance.get("laboratorios") or []],
        "categorias": [str(x) for x in alcance.get("categorias") or []], "poblaciones": alcance.get("poblaciones") or [],
        "sedes": [str(x) for x in p.sedes or []], "desde": p.desde.isoformat() if p.desde else None,
        "hasta": p.hasta.isoformat() if p.hasta else None, "dias": p.dias or [], "hora_desde": p.hora_desde, "hora_hasta": p.hora_hasta,
        "acumulable": p.acumulable, "prioridad": p.prioridad, "incluye_controlados": p.incluye_controlados,
        "autorizada_bajo_costo": p.bajo_costo_autorizado,
    }


def promociones_vigentes(db, empresa_id, hoy) -> list:
    """ Activas y no vencidas (las de fechas futuras también viajan: la caja las aplica cuando empiecen) """
    from sqlalchemy import or_
    from Models.promocion_model import PromocionModel
    filas = db.query(PromocionModel).filter(PromocionModel.empresa_id == empresa_id, PromocionModel.estado == "activa",
                                            or_(PromocionModel.hasta.is_(None), PromocionModel.hasta >= hoy)).all()
    return [promocion_publica(p) for p in filas]


def momento_de(instante=None) -> dict:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from Utils.tools import DEFAULT_TIMEZONE
    local = (instante or datetime.now(ZoneInfo(DEFAULT_TIMEZONE))).astimezone(ZoneInfo(DEFAULT_TIMEZONE))
    return {"fecha": local.date().isoformat(), "dia": local.isoweekday(), "hora": local.strftime("%H:%M")}
