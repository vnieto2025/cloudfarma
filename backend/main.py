import asyncio
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles
from Utils.imagenes import MEDIA_DIR
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text
import Models  # noqa: F401 (registra todas las tablas; el esquema lo crean las migraciones con seed.py)
from Middleware.get_json import JSONMiddleware
from Middleware.seguridad import SeguridadMiddleware
from Config.db import engine
from Router.Auth import auth_router
from Router.Registro import registro_router
from Router.Usuario import usuario_router
from Router.Rol import rol_router
from Router.Sesion import sesion_router
from Router.Auditoria import auditoria_router
from Router.Empresa import empresa_router
from Router.Sede import sede_router
from Router.Terminal import terminal_router
from Router.Autorizacion import autorizacion_router
from Router.Catalogo import catalogo_router
from Router.Producto import producto_router
from Router.Importacion import importacion_router
from Router.Ubicacion import ubicacion_router
from Router.Inventario import inventario_router
from Router.Operaciones import operaciones_router
from Router.ImportacionInventario import importacion_inventario_router
from Router.ImportacionPrecios import importacion_precios_router
from Router.Turno import turno_router
from Router.Venta import venta_router
from Router.MetodoPago import metodo_pago_router
from Router.Facturacion import facturacion_router
from Router.Comprobante import comprobante_router
from Router.Credito import credito_router
from Router.Cartera import cartera_router
from Router.Gasto import gasto_router
from Router.Promocion import promocion_router
from Router.Tablero import tablero_router
from Router.Temperatura import temperatura_router
from Router.Sismed import sismed_router
from Router.Reportes import reportes_router
from Router.Caja import caja_router
from Router.Cliente import cliente_router
from Router.Formula import formula_router
from Router.Devolucion import devolucion_router
from Router.Compra import compra_router
from Router.Controlado import controlado_router
from Router.Llave import llave_router
from Router.Soporte import soporte_router
from Router.Estado import estado_router
from Router.PuestaEnMarcha import puesta_en_marcha_router

# Sin APP_ENV es producción: la documentación no queda pública y se exige una clave de firma de verdad
EN_PRODUCCION = os.getenv("APP_ENV", "production") == "production"
if EN_PRODUCCION and len(os.getenv("MY_SECRET_KEY") or "") < 32:
    raise SystemExit("MY_SECRET_KEY debe tener mínimo 32 caracteres en producción.")
# La cookie de la sesión va con Secure: por http el navegador no la guarda y nadie podría seguir dentro
if EN_PRODUCCION and not (os.getenv("PUBLIC_URL") or "").startswith("https://"):
    raise SystemExit("PUBLIC_URL debe empezar por https:// en producción.")
if EN_PRODUCCION and not os.getenv("SMTP_HOST"):
    print("AVISO: sin SMTP_HOST no sale ningún correo (claves, recuperación, registro).", flush=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Proceso nocturno del inventario: consistencia y lotes vencidos (F1-05 5.8)
    from Utils.nocturno import programar
    tareas = [asyncio.create_task(programar())]
    # Cola de facturación electrónica: reintentos y contingencia (F2-00 §6.2)
    if os.getenv("FACTURACION_TRABAJADOR", "1") != "0":
        from Utils.emision import trabajador
        tareas.append(asyncio.create_task(trabajador()))
        # Avisos de cola atrasada, errores y lentitud (F4-01 tarea 7.8)
        from Utils.monitoreo import trabajador as monitor
        tareas.append(asyncio.create_task(monitor()))
    yield
    for tarea in tareas:
        tarea.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None if EN_PRODUCCION else "/docs", redoc_url=None,
              openapi_url=None if EN_PRODUCCION else "/openapi.json")
app.title = "CloudFarma"
app.version = "0.1.0"

app.add_middleware(JSONMiddleware)
# El catálogo de la caja (miles de productos) viaja comprimido
app.add_middleware(GZipMiddleware, minimum_size=4096)
app.add_middleware(SeguridadMiddleware)
app.add_middleware(
    CORSMiddleware,
    # El frontend va en el mismo dominio (en desarrollo, por el proxy de Vite); fuera de ahí, solo su dirección pública
    allow_origins=[os.getenv("PUBLIC_URL", "").rstrip("/")],
    allow_credentials=True,
    allow_methods=["POST"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth_router)
app.include_router(registro_router)
app.include_router(usuario_router)
app.include_router(rol_router)
app.include_router(sesion_router)
app.include_router(auditoria_router)
app.include_router(empresa_router)
app.include_router(sede_router)
app.include_router(terminal_router)
app.include_router(autorizacion_router)
app.include_router(catalogo_router)
app.include_router(producto_router)
app.include_router(importacion_router)
app.include_router(ubicacion_router)
app.include_router(inventario_router)
app.include_router(operaciones_router)
app.include_router(importacion_inventario_router)
app.include_router(importacion_precios_router)
app.include_router(turno_router)
app.include_router(venta_router)
app.include_router(metodo_pago_router)
app.include_router(facturacion_router)
app.include_router(comprobante_router)
app.include_router(caja_router)
app.include_router(cliente_router)
app.include_router(formula_router)
app.include_router(devolucion_router)
app.include_router(compra_router)
app.include_router(controlado_router)
app.include_router(credito_router)
app.include_router(cartera_router)
app.include_router(gasto_router)
app.include_router(promocion_router)
app.include_router(tablero_router)
app.include_router(temperatura_router)
app.include_router(sismed_router)
app.include_router(reportes_router)
app.include_router(llave_router)
app.include_router(soporte_router)
app.include_router(estado_router)
app.include_router(puesta_en_marcha_router)


class Archivos(StaticFiles):
    """ Fotos, logos y documentos: nombres aleatorios que no cambian, así que se guardan en caché """

    def file_response(self, *args, **kwargs):
        respuesta = super().file_response(*args, **kwargs)
        respuesta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        return respuesta


app.mount("/media", Archivos(directory=MEDIA_DIR), name="media")


# Para Docker y los monitores: responde si la aplicación llega a la base de datos
@app.get("/salud", include_in_schema=False)
def salud():
    try:
        with engine.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception:
        return Response('{"estado":"sin base de datos"}', status_code=503, media_type="application/json")
    return Response('{"estado":"ok"}', media_type="application/json")


if __name__ == "__main__":
    import uvicorn
    # 8001 para no chocar con RestaurantERP (8000) si ambos corren en el mismo equipo
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("APP_PORT", "8001")),
                reload=os.getenv("APP_ENV", "production") == "development")
