from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Venta import Venta
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

venta_router = APIRouter()


@venta_router.post('/venta/cotizar', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_cotizar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).cotizar(data)
    return response


@venta_router.post('/venta/abiertas', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_abiertas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).abiertas(data)
    return response


@venta_router.post('/venta/guardar_abierta', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_guardar_abierta(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).guardar_abierta(data)
    return response


@venta_router.post('/venta/retomar', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_retomar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).retomar(data)
    return response


@venta_router.post('/venta/descartar', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_descartar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).descartar(data)
    return response


@venta_router.post('/venta/finalizar', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_finalizar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).finalizar(data)
    return response


@venta_router.post('/venta/comprobante', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.turnos", "reportes.ver"]))])
@http_decorator
def venta_comprobante(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).comprobante(data)
    return response


@venta_router.post('/venta/ultima', tags=["Venta"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def venta_ultima(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Venta(db, request.state.user).ultima(data)
    return response
