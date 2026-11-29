import os
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
import Models  # noqa: F401 (registra todas las tablas; el esquema lo crean las migraciones con seed.py)
from Middleware.get_json import JSONMiddleware
from Config.db import engine
from Router.Auth import auth_router

# Sin APP_ENV es producción: la documentación no queda pública y se exige una clave de firma de verdad
EN_PRODUCCION = os.getenv("APP_ENV", "production") == "production"
if EN_PRODUCCION and len(os.getenv("MY_SECRET_KEY") or "") < 32:
    raise SystemExit("MY_SECRET_KEY debe tener mínimo 32 caracteres en producción.")

app = FastAPI(docs_url=None if EN_PRODUCCION else "/docs", redoc_url=None,
              openapi_url=None if EN_PRODUCCION else "/openapi.json")
app.title = "CloudFarma"
app.version = "0.1.0"

app.add_middleware(JSONMiddleware)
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
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=os.getenv("APP_ENV", "production") == "development")
