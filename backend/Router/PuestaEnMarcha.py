from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Migracion import Migracion
from Class.PuestaEnMarcha import PuestaEnMarcha
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

puesta_en_marcha_router = APIRouter()
PERMISO = [Depends(JWTBearer(permisos=["config.empresa"]))]


@puesta_en_marcha_router.post('/migracion/plantilla', tags=["Migracion"], dependencies=PERMISO)
@http_decorator
def migracion_plantilla(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).plantilla(data)


@puesta_en_marcha_router.post('/migracion/revisar', tags=["Migracion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def migracion_revisar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).revisar(data)


@puesta_en_marcha_router.post('/migracion/aplicar', tags=["Migracion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def migracion_aplicar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).aplicar(data)


@puesta_en_marcha_router.post('/migracion/estado', tags=["Migracion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def migracion_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).estado(data)


@puesta_en_marcha_router.post('/migracion/errores', tags=["Migracion"], dependencies=PERMISO)
@http_decorator
def migracion_errores(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).errores(data)


@puesta_en_marcha_router.post('/migracion/list', tags=["Migracion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def migracion_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Migracion(db, request.state.user).list(data)


@puesta_en_marcha_router.post('/puesta_en_marcha/estado', tags=["PuestaEnMarcha"], response_model=dict, dependencies=PERMISO)
@http_decorator
def puesta_en_marcha_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return PuestaEnMarcha(db, request.state.user).estado(data)


@puesta_en_marcha_router.post('/puesta_en_marcha/marcar', tags=["PuestaEnMarcha"], response_model=dict, dependencies=PERMISO)
@http_decorator
def puesta_en_marcha_marcar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return PuestaEnMarcha(db, request.state.user).marcar(data)


@puesta_en_marcha_router.post('/puesta_en_marcha/iniciar', tags=["PuestaEnMarcha"], response_model=dict, dependencies=PERMISO)
@http_decorator
def puesta_en_marcha_iniciar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return PuestaEnMarcha(db, request.state.user).iniciar(data)
