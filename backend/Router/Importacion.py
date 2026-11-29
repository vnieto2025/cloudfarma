from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Importacion import Importacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

importacion_router = APIRouter()
PERMISO = [Depends(JWTBearer(permisos=["catalogo.importar"]))]


@importacion_router.post('/importacion/plantilla', tags=["Importacion"], dependencies=PERMISO)
@http_decorator
def importacion_plantilla(request: Request, db: Session = Depends(get_db)):
    return Importacion(db, request.state.user).plantilla({})


@importacion_router.post('/importacion/cargar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_cargar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).cargar(data)


@importacion_router.post('/importacion/validar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_validar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).validar(data)


@importacion_router.post('/importacion/aplicar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_aplicar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).aplicar(data)


@importacion_router.post('/importacion/list', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).list(data)


@importacion_router.post('/importacion/estado', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).estado(data)
