from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Formula import Formula
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

formula_router = APIRouter()


@formula_router.post('/medico/buscar', tags=["Formula"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "ver.datos_sensibles"]))])
@http_decorator
def medico_buscar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Formula(db, request.state.user).medicos(data)
    return response


@formula_router.post('/medico/save', tags=["Formula"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "ver.datos_sensibles"]))])
@http_decorator
def medico_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Formula(db, request.state.user).medico_save(data)
    return response


@formula_router.post('/formula/subir_foto', tags=["Formula"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def formula_subir_foto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Formula(db, request.state.user).subir_foto(data)
    return response


@formula_router.post('/formula/de_venta', tags=["Formula"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["ver.datos_sensibles"]))])
@http_decorator
def formula_de_venta(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Formula(db, request.state.user).de_venta(data)
    return response


@formula_router.post('/formula/foto', tags=["Formula"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["ver.datos_sensibles"]))])
@http_decorator
def formula_foto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Formula(db, request.state.user).foto(data)
    return response
