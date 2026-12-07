from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Devolucion import Devolucion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

devolucion_router = APIRouter()


@devolucion_router.post('/devolucion/buscar', tags=["Devolucion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.devolucion"]))])
@http_decorator
def devolucion_buscar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Devolucion(db, request.state.user).buscar(data)
    return response


@devolucion_router.post('/devolucion/recientes', tags=["Devolucion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.devolucion"]))])
@http_decorator
def devolucion_recientes(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Devolucion(db, request.state.user).recientes(data)
    return response


@devolucion_router.post('/devolucion/confirmar', tags=["Devolucion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.devolucion"]))])
@http_decorator
def devolucion_confirmar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Devolucion(db, request.state.user).confirmar(data)
    return response


@devolucion_router.post('/devolucion/anular', tags=["Devolucion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.anular_venta"]))])
@http_decorator
def devolucion_anular(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Devolucion(db, request.state.user).anular(data)
    return response


@devolucion_router.post('/devolucion/comprobante', tags=["Devolucion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.turnos", "caja.devolucion"]))])
@http_decorator
def devolucion_comprobante(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Devolucion(db, request.state.user).comprobante(data)
    return response
