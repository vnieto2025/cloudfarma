from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Temperatura import Temperatura
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

temperatura_router = APIRouter()


@temperatura_router.post('/temperatura/planilla', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.ver"]))])
@http_decorator
def temperatura_planilla(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).planilla(data)
    return response


@temperatura_router.post('/temperatura/areas', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.ver"]))])
@http_decorator
def temperatura_areas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).areas(data)
    return response


@temperatura_router.post('/temperatura/registrar', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.registrar"]))])
@http_decorator
def temperatura_registrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).registrar(data)
    return response


@temperatura_router.post('/temperatura/anular', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.registrar"]))])
@http_decorator
def temperatura_anular(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).anular(data)
    return response


@temperatura_router.post('/temperatura/guardar_area', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.configurar"]))])
@http_decorator
def temperatura_guardar_area(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).guardar_area(data)
    return response


@temperatura_router.post('/temperatura/sugeridas', tags=["Temperatura"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["temperatura.configurar"]))])
@http_decorator
def temperatura_sugeridas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).sugeridas(data)
    return response


@temperatura_router.post('/temperatura/exportar', tags=["Temperatura"], dependencies=[Depends(JWTBearer(permisos=["temperatura.ver"]))])
@http_decorator
def temperatura_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Temperatura(db, request.state.user).exportar(data)
    return response
