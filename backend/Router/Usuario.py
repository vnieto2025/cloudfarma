from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Usuario import Usuario
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

usuario_router = APIRouter()


@usuario_router.post('/usuario/list', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).list(data)
    return response


@usuario_router.post('/usuario/create', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_create(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).create(data)
    return response


@usuario_router.post('/usuario/update', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_update(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).update(data)
    return response


@usuario_router.post('/usuario/change_status', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).change_status(data)
    return response


@usuario_router.post('/usuario/desbloquear', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_desbloquear(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).desbloquear(data)
    return response


@usuario_router.post('/usuario/enviar_enlace', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_enviar_enlace(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).enviar_enlace(data)
    return response


@usuario_router.post('/usuario/restablecer_2fa', tags=["Usuario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def usuario_restablecer_2fa(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Usuario(db, request.state.user).restablecer_2fa(data)
    return response
