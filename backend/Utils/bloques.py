"""
Numeración por bloques por caja (F2-00 §8, 15.5). Con conexión la caja reserva un bloque de cada documento que puede emitir
en el modo vigente. TODAS sus ventas (con y sin conexión) usan primero ese bloque, así la numeración de la caja va seguida y sin
saltos; sin conexión usa los números que guardó en el navegador y al sincronizar el servidor los respeta. Los números reservados
ya salieron del rango: nadie más los usa. El bloque sigue entre turnos; se libera al cambiar el modo de facturación y lo no usado
queda como salto en la auditoría [POR VERIFICAR con el contador las reglas de contingencia de la DIAN].
"""
from sqlalchemy import text
from Utils.tools import fecha_local, nuevo_id, now
from Utils.parametros import parametro
from Models.reserva_numeracion_model import ReservaNumeracionModel
from Models.documento_venta_model import DocumentoVentaModel

TIPOS_POR_MODO = {"basico": ["comprobante_interno"], "pos_electronico": ["tiquete_pos", "factura"], "factura_electronica": ["factura"]}


def tamano(db, empresa_id) -> int:
    return int((parametro(db, empresa_id, "bloque_numeracion") or {}).get("valor", 50))


def usados(db, reserva) -> set:
    filas = db.query(DocumentoVentaModel.numero).filter(DocumentoVentaModel.numeracion_id == reserva.numeracion_id,
                                                        DocumentoVentaModel.numero.between(reserva.desde, reserva.hasta)).all()
    return {n for (n,) in filas}


def libres(db, reserva) -> list:
    ocupados = usados(db, reserva)
    return [n for n in range(reserva.desde, reserva.hasta + 1) if n not in ocupados]


def tomar_bloque(db, empresa_id, sede_id, caja_id, tipo: str, cantidad: int):
    """ Saca `cantidad` números del rango vigente (bloqueo de fila, como siguiente_numero) """
    hoy = fecha_local()
    fila = db.execute(text("""
        SELECT id, prefijo, siguiente, hasta FROM numeracion
        WHERE empresa_id = :e AND sede_id = :s AND tipo = :t AND activo AND (caja_id IS NULL OR caja_id = :c)
          AND (vigente_desde IS NULL OR vigente_desde <= :hoy) AND (vigente_hasta IS NULL OR vigente_hasta >= :hoy)
          AND (hasta IS NULL OR siguiente <= hasta)
        ORDER BY caja_id IS NULL, desde LIMIT 1 FOR UPDATE"""), {"e": empresa_id, "s": sede_id, "t": tipo, "c": caja_id, "hoy": hoy}).first()
    if not fila:
        return None
    n = cantidad if fila.hasta is None else min(cantidad, fila.hasta - fila.siguiente + 1)
    if n <= 0:
        return None
    db.execute(text("UPDATE numeracion SET siguiente = siguiente + :n WHERE id = :i"), {"n": n, "i": fila.id})
    return {"numeracion_id": fila.id, "prefijo": fila.prefijo, "desde": fila.siguiente, "hasta": fila.siguiente + n - 1}


def reservar(db, ctx: dict, caja, modo: str) -> list:
    """ Deja a la caja con números de reserva para cada tipo del modo. Devuelve lo libre para guardarlo en el navegador """
    empresa_id = ctx["empresa_id"]
    cuanto = tamano(db, empresa_id)
    resultado = []
    for tipo in TIPOS_POR_MODO.get(modo, []):
        reservas = db.query(ReservaNumeracionModel).filter(ReservaNumeracionModel.empresa_id == empresa_id, ReservaNumeracionModel.caja_id == caja.id,
                                                           ReservaNumeracionModel.tipo == tipo, ReservaNumeracionModel.liberada_en.is_(None)).all()
        disponibles = {r.id: libres(db, r) for r in reservas}
        if sum(len(v) for v in disponibles.values()) < max(1, cuanto // 4):
            bloque = tomar_bloque(db, empresa_id, caja.sede_id, caja.id, tipo, cuanto)
            if bloque:
                nueva = ReservaNumeracionModel({"id": nuevo_id(), "empresa_id": empresa_id, "caja_id": caja.id, "tipo": tipo,
                                                "terminal_id": (ctx.get("terminal") or {}).get("id"), **bloque})
                db.add(nueva)
                db.flush()
                reservas.append(nueva)
                disponibles[nueva.id] = list(range(nueva.desde, nueva.hasta + 1))
        for r in reservas:
            if disponibles[r.id]:
                resultado.append({"reserva_id": str(r.id), "tipo": tipo, "prefijo": r.prefijo, "libres": disponibles[r.id]})
    return resultado


def usar(db, empresa_id, caja_id, tipo: str, numero_reservado: dict):
    """ El número que la caja usó sin conexión, si es válido para este documento; None si no (se numera normal) """
    if not numero_reservado:
        return None
    reserva = db.query(ReservaNumeracionModel).filter(ReservaNumeracionModel.empresa_id == empresa_id,
                                                      ReservaNumeracionModel.id == numero_reservado.get("reserva_id")).first()
    numero = int(numero_reservado.get("numero") or 0)
    if not reserva or reserva.caja_id != caja_id or reserva.tipo != tipo or not reserva.desde <= numero <= reserva.hasta:
        return None
    if numero in usados(db, reserva):
        return None
    return {"numeracion_id": reserva.numeracion_id, "prefijo": reserva.prefijo, "numero": numero}


def siguiente_de_reserva(db, empresa_id, caja_id, tipo: str):
    """ Venta con conexión: el número más bajo libre del bloque de la caja (bloqueo de fila: dos ventas no lo comparten) """
    if not caja_id:
        return None
    reservas = db.query(ReservaNumeracionModel).filter(ReservaNumeracionModel.empresa_id == empresa_id, ReservaNumeracionModel.caja_id == caja_id,
                                                       ReservaNumeracionModel.tipo == tipo, ReservaNumeracionModel.liberada_en.is_(None)).order_by(
        ReservaNumeracionModel.desde).with_for_update().all()
    for r in reservas:
        disponibles = libres(db, r)
        if disponibles:
            return {"numeracion_id": r.numeracion_id, "prefijo": r.prefijo, "numero": disponibles[0]}
    return None


def liberar(db, empresa_id, caja_id=None) -> list:
    """ Al cambiar el modo: los bloques (de una caja o de toda la empresa) se liberan; los números sin usar quedan como saltos """
    saltos = []
    query = db.query(ReservaNumeracionModel).filter(ReservaNumeracionModel.empresa_id == empresa_id, ReservaNumeracionModel.liberada_en.is_(None))
    if caja_id:
        query = query.filter(ReservaNumeracionModel.caja_id == caja_id)
    for r in query.all():
        sin_usar = libres(db, r)
        if sin_usar:
            saltos.append({"tipo": r.tipo, "prefijo": r.prefijo, "desde": sin_usar[0], "hasta": sin_usar[-1], "cantidad": len(sin_usar)})
        r.liberada_en = now()
    db.flush()
    return saltos
