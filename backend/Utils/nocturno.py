"""
Proceso nocturno del inventario (F1-04 §1 y §3, F1-05 5.8).

1. Consistencia: para cada (lote, ubicación), existencia = suma de movimientos y caja abierta = suma de deltas.
   Si no cuadra, deja una alerta en la auditoría (el módulo de alertas, doc 13, la mostrará al administrador).
2. Lotes vencidos que siguen en ubicaciones vendibles: alerta "lotes vencidos por mover a cuarentena" (RN-INV-04).
   La venta ya los bloquea en tiempo real; la alerta es para retirarlos del estante.
Corre con el rol de la aplicación, empresa por empresa (RLS). Se puede ejecutar a mano: python nocturno.py
"""
import asyncio
import json
import threading
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Config.db import SessionLocal
from Utils.contexto import fijar_empresa
from Utils.tools import nuevo_id, fecha_local, DEFAULT_TIMEZONE

HORA = time(0, 5)


def revisar_empresa(db, empresa_id) -> dict:
    fijar_empresa(db, empresa_id)
    hoy = fecha_local()
    # Una sola vez por día
    ya = db.execute(text("SELECT 1 FROM auditoria WHERE accion = 'inventario.proceso_nocturno' AND creado_en >= :hoy"),
                    {"hoy": datetime.combine(hoy, time(0, 0), tzinfo=ZoneInfo(DEFAULT_TIMEZONE))}).first()
    if ya:
        db.rollback()
        return {"omitida": True}
    descuadres = db.execute(text("""
        SELECT e.lote_id, e.ubicacion_id, e.unidades, e.unidades_caja_abierta, coalesce(sum(m.unidades), 0), coalesce(sum(m.delta_caja_abierta), 0)
        FROM existencia e LEFT JOIN movimiento_inventario m ON m.lote_id = e.lote_id AND m.ubicacion_id = e.ubicacion_id
        GROUP BY e.lote_id, e.ubicacion_id, e.unidades, e.unidades_caja_abierta
        HAVING e.unidades <> coalesce(sum(m.unidades), 0) OR e.unidades_caja_abierta <> coalesce(sum(m.delta_caja_abierta), 0)""")).all()
    vencidos = db.execute(text("""
        SELECT p.nombre, l.numero, l.vence_en, u.codigo, e.unidades
        FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id JOIN producto p ON p.id = e.producto_id
        WHERE e.unidades > 0 AND u.vendible AND l.vence_en < :hoy ORDER BY l.vence_en"""), {"hoy": hoy}).all()

    def alerta(accion, motivo, despues):
        db.execute(text("INSERT INTO auditoria (id, empresa_id, accion, entidad, motivo, despues, sensible, creado_en) "
                        "VALUES (:i, :e, :a, 'inventario', :m, CAST(:d AS jsonb), false, now())"),
                   {"i": nuevo_id(), "e": empresa_id, "a": accion, "m": motivo, "d": json.dumps(despues, default=str)})
    if descuadres:
        alerta("inventario.alerta.inconsistencia", f"{len(descuadres)} existencias no cuadran con sus movimientos",
               {"existencias": [{"lote_id": d[0], "ubicacion_id": d[1], "existencia": d[2], "movimientos": d[4]} for d in descuadres[:50]]})
    if vencidos:
        alerta("inventario.alerta.vencidos", f"{len(vencidos)} lotes vencidos por mover a cuarentena",
               {"lotes": [{"producto": v[0], "lote": v[1], "vence": v[2], "ubicacion": v[3], "unidades": v[4]} for v in vencidos[:100]]})
    alerta("inventario.proceso_nocturno", None, {"descuadres": len(descuadres), "vencidos": len(vencidos)})
    db.commit()
    return {"descuadres": len(descuadres), "vencidos": len(vencidos)}


def ejecutar() -> dict:
    db = SessionLocal()
    resultado = {}
    try:
        empresas = [e for (e,) in db.execute(text("SELECT empresas_para_procesos()")).all()]
        db.rollback()
        for empresa_id in empresas:
            try:
                resultado[str(empresa_id)] = revisar_empresa(db, empresa_id)
            except Exception as error:  # una empresa con problemas no detiene a las demás
                db.rollback()
                resultado[str(empresa_id)] = {"error": str(error)}
    finally:
        db.close()
    # Fotos de fórmulas de ventas que nunca se finalizaron (F2-01 §4.4)
    from Utils.formulas import limpiar_temporales
    try:
        resultado["_fotos_formula_borradas"] = limpiar_temporales()
    except OSError as error:
        resultado["_fotos_formula_borradas"] = {"error": str(error)}
    return resultado


def segundos_hasta_la_proxima() -> float:
    ahora = datetime.now(ZoneInfo(DEFAULT_TIMEZONE))
    proxima = datetime.combine(ahora.date(), HORA, tzinfo=ahora.tzinfo)
    if proxima <= ahora:
        proxima += timedelta(days=1)
    return (proxima - ahora).total_seconds()


async def programar():
    """ Tarea de fondo del servidor: cada noche a las 00:05 (hora de Colombia) """
    while True:
        await asyncio.sleep(segundos_hasta_la_proxima())
        await asyncio.to_thread(ejecutar)
