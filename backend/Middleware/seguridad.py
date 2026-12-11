"""
Protecciones generales de la API (revisión de seguridad, F1-05 6.4).

- Encabezados: sin adivinar tipos (nosniff), sin incrustarse en otros sitios (DENY), sin filtrar la URL de origen y sin
  guardar en caché respuestas con datos (tokens, existencias, costos).
- Límite de intentos por IP en las rutas sin sesión (ingreso, 2FA, recuperar y definir clave, registro) y en la
  autorización del supervisor: frena la fuerza bruta además del bloqueo por usuario (F1-02 §3).
  En memoria: sirve para una instancia del backend; con varias se pasa a Redis (ADR-017).
"""
import os
import threading
import time
from collections import defaultdict, deque
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

VENTANA = 300  # 5 minutos
LIMITADAS = ("/auth/ingresar", "/auth/2fa", "/auth/recuperar", "/auth/definir_clave", "/auth/enlace", "/registro/",
             "/autorizacion/crear", "/terminal/emparejar", "/comprobante/ver", "/comprobante/abono")

ENCABEZADOS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class _Ventanas:
    def __init__(self):
        self.golpes = defaultdict(deque)
        self.lock = threading.Lock()

    def permitir(self, clave: str, limite: int) -> int:
        """ 0 si se permite; si no, segundos que faltan para poder intentar de nuevo """
        ahora = time.monotonic()
        with self.lock:
            golpes = self.golpes[clave]
            while golpes and ahora - golpes[0] > VENTANA:
                golpes.popleft()
            if len(golpes) >= limite:
                return int(VENTANA - (ahora - golpes[0])) + 1
            golpes.append(ahora)
            return 0


ventanas = _Ventanas()


def ip_cliente(request: Request) -> str:
    # Detrás del proxy de producción, la IP real viene en X-Forwarded-For (solo si se confía en el proxy)
    if os.getenv("CONFIAR_PROXY") == "1" and request.headers.get("x-forwarded-for"):
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    return request.client.host if request.client else "desconocida"


class SeguridadMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        ruta = request.url.path
        if request.method == "POST" and ruta.startswith(LIMITADAS):
            limite = int(os.getenv("LIMITE_PUBLICO", "30"))
            espera = ventanas.permitir(f"{ip_cliente(request)}|{ruta}", limite)
            if espera:
                return JSONResponse({"code": 429, "message": f"Demasiados intentos desde este equipo. Espera {max(1, espera // 60)} minutos.",
                                     "data": {}}, status_code=429, headers={"Retry-After": str(espera), **ENCABEZADOS})
        respuesta = await call_next(request)
        for nombre, valor in ENCABEZADOS.items():
            respuesta.headers.setdefault(nombre, valor)
        if not ruta.startswith("/media/"):
            respuesta.headers.setdefault("Cache-Control", "no-store")
        return respuesta
