from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Caja import Caja
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

caja_router = APIRouter()


@caja_router.post('/caja/contexto', tags=["Caja"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def caja_contexto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Caja(db, request.state.user).contexto(data)
    return response


@caja_router.post('/caja/catalogo', tags=["Caja"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def caja_catalogo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Caja(db, request.state.user).catalogo(data)
    return response


@caja_router.post('/caja/venta_perdida', tags=["Caja"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def caja_venta_perdida(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Caja(db, request.state.user).venta_perdida(data)
    return response


@caja_router.post('/caja/reservar_numeracion', tags=["Caja"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def caja_reservar_numeracion(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Caja(db, request.state.user).reservar_numeracion(data)
    return response
