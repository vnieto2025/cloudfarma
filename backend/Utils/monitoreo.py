"""
Monitoreo (F4-01 tarea 7.8): tiempo de respuesta por ruta, estado de los servicios y avisos por correo al equipo de CloudFarma.

Los tiempos van en memoria (una instancia del backend, como el límite por IP: ADR-017) y se reinician con el servidor.
"""
import asyncio
import os
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from sqlalchemy import text
from Config.db import SessionLocal
from Utils import correo
from Utils.tools import now, to_local

MUESTRAS = 1000
META_CAJA_MS = 300          # 19-requisitos: p95 en operaciones de caja
RUTAS_CAJA = ("/caja/", "/venta/", "/turno/")
COLA_MINUTOS = 30           # documento sin validar por más de esto: la cola está atrasada
REPETIR = timedelta(hours=1)

_tiempos = defaultdict(lambda: deque(maxlen=MUESTRAS))
_candado = threading.Lock()
_avisados = {}
arranque = now()


def medir(ruta: str, ms: float):
    with _candado:
        _tiempos[ruta].append(ms)


def p95(valores) -> int:
    orden = sorted(valores)
    return round(orden[min(len(orden) - 1, int(len(orden) * 0.95))]) if orden else 0


def tiempos() -> dict:
    with _candado:
        copia = {r: list(v) for r, v in _tiempos.items()}
    caja = [ms for r, v in copia.items() if r.startswith(RUTAS_CAJA) for ms in v]
    rutas = [{"ruta": r, "muestras": len(v), "p95": p95(v)} for r, v in copia.items()]
    return {"caja_p95": p95(caja), "caja_muestras": len(caja), "meta_ms": META_CAJA_MS, "desde": arranque,
            "rutas": sorted(rutas, key=lambda x: -x["p95"])[:15]}


def minutos_cola() -> int:
    return int(os.getenv("MONITOREO_COLA_MINUTOS") or COLA_MINUTOS)


def cola_atrasada(db) -> list:
    return [dict(f._mapping) for f in db.execute(text("SELECT * FROM cola_facturacion_atrasada(:m)"), {"m": minutos_cola()})]


_estado = {"en": 0.0, "datos": None}


def estado() -> dict:
    """ Página de estado: sin nombres de droguerías ni detalles. Se guarda 15 s para que abrirla muchas veces no cargue la base """
    with _candado:
        if _estado["datos"] and time.monotonic() - _estado["en"] < 15:
            return _estado["datos"]
    servicios = {"aplicacion": "operativo", "base_de_datos": "operativo", "facturacion": "operativo"}
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        if cola_atrasada(db):
            servicios["facturacion"] = "degradado"
    except Exception:
        servicios["base_de_datos"], servicios["facturacion"] = "caido", "desconocido"
    finally:
        db.close()
    datos = {"general": "operativo" if set(servicios.values()) == {"operativo"} else "con_problemas", "servicios": servicios, "revisado_en": now()}
    with _candado:
        _estado.update(en=time.monotonic(), datos=datos)
    return datos


def revisar() -> list:
    """ Una pasada: devuelve los avisos que toca mandar ahora (el mismo tema se repite a lo sumo cada hora) """
    avisos = {}
    db = SessionLocal()
    try:
        cola = cola_atrasada(db)
        if cola:
            avisos["cola"] = ("La cola de facturación está atrasada", "\n".join(
                f"- {c['nombre_comercial']}: {c['documentos']} documentos desde {to_local(c['desde']):%Y-%m-%d %H:%M}" for c in cola))
        nuevos = db.execute(text("SELECT count(*) FROM evento_error WHERE origen = 'servidor' AND resuelto_en IS NULL "
                                 "AND ultimo_en > now() - interval '10 minutes'")).scalar()
        if nuevos:
            avisos["errores"] = (f"{nuevos} errores del servidor en los últimos 10 minutos", "Míralos en la consola de soporte.")
        t = tiempos()
        if t["caja_muestras"] >= 200 and t["caja_p95"] > META_CAJA_MS:
            avisos["lentitud"] = (f"La caja está lenta: p95 de {t['caja_p95']} ms", f"La meta es {META_CAJA_MS} ms.")
    finally:
        db.close()
    tocan = [(tema, *aviso) for tema, aviso in avisos.items() if tema not in _avisados or _avisados[tema] < now() - REPETIR]
    destino = os.getenv("MONITOREO_CORREO")
    for tema, asunto, texto in tocan:
        _avisados[tema] = now()
        print(f"[monitoreo] {asunto}")
        if destino:
            correo.enviar_aparte(destino, f"[CloudFarma] {asunto}", f"{texto}\n\n{correo.url_publica('/soporte')}")
    return tocan


async def trabajador(cada: int = 300):
    while True:
        await asyncio.sleep(cada)
        try:
            await asyncio.to_thread(revisar)
        except Exception as error:
            print(f"[monitoreo] falló: {type(error).__name__}")
