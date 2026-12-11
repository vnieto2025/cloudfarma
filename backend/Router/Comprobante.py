from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Comprobante import Comprobante
from Config.db import get_db

comprobante_router = APIRouter()


# Sin sesión: la página pública /c/{token} del comprobante digital (límite por IP en Middleware/seguridad.py)
@comprobante_router.post('/comprobante/ver', tags=["Comprobante"], response_model=dict)
@http_decorator
def comprobante_ver(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Comprobante(db).ver(data)
    return response


@comprobante_router.post('/comprobante/abono', tags=["Comprobante"], response_model=dict)
@http_decorator
def comprobante_abono(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Comprobante(db).abono(data)
    return response
