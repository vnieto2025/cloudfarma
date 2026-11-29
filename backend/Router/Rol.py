from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Rol import Rol
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

rol_router = APIRouter()


@rol_router.post('/rol/list', tags=["Rol"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def rol_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Rol(db, request.state.user).list(data)
    return response


@rol_router.post('/rol/create', tags=["Rol"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def rol_create(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Rol(db, request.state.user).create(data)
    return response


@rol_router.post('/rol/update_permisos', tags=["Rol"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def rol_update_permisos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Rol(db, request.state.user).update_permisos(data)
    return response


@rol_router.post('/rol/rename', tags=["Rol"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def rol_rename(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Rol(db, request.state.user).rename(data)
    return response
