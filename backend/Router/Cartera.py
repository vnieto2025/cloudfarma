from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Cartera import Cartera
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

cartera_router = APIRouter()


@cartera_router.post('/cartera/por_pagar', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_por_pagar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).por_pagar(data)
    return response


@cartera_router.post('/cartera/cuenta', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_cuenta(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).cuenta(data)
    return response


@cartera_router.post('/cartera/pagar', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.pagar"]))])
@http_decorator
def cartera_pagar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).pagar(data)
    return response


@cartera_router.post('/cartera/anular_pago', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.anular_pago"]))])
@http_decorator
def cartera_anular_pago(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).anular_pago(data)
    return response


@cartera_router.post('/cartera/soporte', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_soporte(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).soporte(data)
    return response


@cartera_router.post('/cartera/por_cobrar', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_por_cobrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).por_cobrar(data)
    return response


@cartera_router.post('/cartera/bancos', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver", "cartera.pagar", "bancos.editar"]))])
@http_decorator
def cartera_bancos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).bancos(data)
    return response


@cartera_router.post('/cartera/movimientos', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_movimientos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).movimientos(data)
    return response


@cartera_router.post('/cartera/guardar_cuenta', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["bancos.editar"]))])
@http_decorator
def cartera_guardar_cuenta(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).guardar_cuenta(data)
    return response


@cartera_router.post('/cartera/movimiento', tags=["Cartera"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["bancos.editar"]))])
@http_decorator
def cartera_movimiento(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).movimiento(data)
    return response


@cartera_router.post('/cartera/exportar', tags=["Cartera"], dependencies=[Depends(JWTBearer(permisos=["cartera.ver"]))])
@http_decorator
def cartera_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cartera(db, request.state.user).exportar(data)
    return response
