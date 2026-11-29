from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Empresa import Empresa
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

empresa_router = APIRouter()


@empresa_router.post('/empresa/get', tags=["Empresa"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def empresa_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Empresa(db, request.state.user).get(data)
    return response


@empresa_router.post('/empresa/update', tags=["Empresa"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def empresa_update(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Empresa(db, request.state.user).update(data)
    return response


@empresa_router.post('/empresa/guardar_parametro', tags=["Empresa"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def empresa_guardar_parametro(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Empresa(db, request.state.user).guardar_parametro(data)
    return response


@empresa_router.post('/empresa/logo', tags=["Empresa"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def empresa_logo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Empresa(db, request.state.user).logo(data)
    return response
