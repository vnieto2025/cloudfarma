from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Turno import Turno
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

turno_router = APIRouter()


@turno_router.post('/turno/actual', tags=["Turno"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def turno_actual(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Turno(db, request.state.user).actual(data)
    return response


@turno_router.post('/turno/resumen', tags=["Turno"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.turnos"]))])
@http_decorator
def turno_resumen(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Turno(db, request.state.user).resumen(data)
    return response


@turno_router.post('/turno/abrir', tags=["Turno"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def turno_abrir(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Turno(db, request.state.user).abrir(data)
    return response


@turno_router.post('/turno/movimiento', tags=["Turno"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def turno_movimiento(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Turno(db, request.state.user).movimiento(data)
    return response


@turno_router.post('/turno/cerrar', tags=["Turno"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "caja.turnos"]))])
@http_decorator
def turno_cerrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Turno(db, request.state.user).cerrar(data)
    return response
