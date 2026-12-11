from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Credito import Credito
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

credito_router = APIRouter()


@credito_router.post('/credito/list', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.ver"]))])
@http_decorator
def credito_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).list(data)
    return response


@credito_router.post('/credito/get', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.ver"]))])
@http_decorator
def credito_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).get(data)
    return response


@credito_router.post('/credito/exportar', tags=["Créditos"], dependencies=[Depends(JWTBearer(permisos=["creditos.ver"]))])
@http_decorator
def credito_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).exportar(data)
    return response


@credito_router.post('/credito/de_cliente', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.ver", "caja.vender"]))])
@http_decorator
def credito_de_cliente(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).de_cliente(data)
    return response


@credito_router.post('/credito/abonar', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.abonar"]))])
@http_decorator
def credito_abonar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).abonar(data)
    return response


@credito_router.post('/credito/anular_abono', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.anular_abono"]))])
@http_decorator
def credito_anular_abono(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).anular_abono(data)
    return response


@credito_router.post('/credito/abono_comprobante', tags=["Créditos"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["creditos.ver", "creditos.abonar"]))])
@http_decorator
def credito_abono_comprobante(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Credito(db, request.state.user).comprobante(data)
    return response
