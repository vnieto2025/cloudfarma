from fastapi import APIRouter, Request, Depends
from Middleware.jwt_bearer import JWTBearer
from Utils import monitoreo
from Utils.decorator import http_decorator
from Utils.errores import registrar
from Utils.tools import Tools

estado_router = APIRouter()


# Página de estado: pública, sin nombres de droguerías (F4-01 tarea 7.7)
@estado_router.post('/estado', tags=["Estado"], response_model=dict)
@http_decorator
def estado(request: Request):
    return Tools().output(200, "Estado de los servicios.", monitoreo.estado())


# Errores de la interfaz (F4-01 tarea 7.8): con sesión, para que nadie de fuera pueda llenar el registro
@estado_router.post('/errores/interfaz', tags=["Estado"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def error_interfaz(request: Request):
    data = getattr(request.state, "json_data", {})
    registrar("interfaz", data["ruta"], data["tipo"], data["mensaje"], data.get("detalle") or "", request.state.user["empresa_id"])
    return Tools().output(200, "Registrado.")
