from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Facturacion import Facturacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

facturacion_router = APIRouter()


@facturacion_router.post('/facturacion/config', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.ver"]))])
@http_decorator
def facturacion_config(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).config(data)
    return response


@facturacion_router.post('/facturacion/documento_previsto', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def facturacion_documento_previsto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).documento_previsto(data)
    return response
