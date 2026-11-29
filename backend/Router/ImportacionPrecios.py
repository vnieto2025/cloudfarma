from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.ImportacionPrecios import ImportacionPrecios as Importacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

importacion_precios_router = APIRouter()
PERMISO = [Depends(JWTBearer(permisos=["catalogo.precios"]))]


@importacion_precios_router.post('/importacion_precios/plantilla', tags=["Importacion"], dependencies=PERMISO)
@http_decorator
def importacion_precios_plantilla(request: Request, db: Session = Depends(get_db)):
    return Importacion(db, request.state.user).plantilla({})


@importacion_precios_router.post('/importacion_precios/cargar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_precios_cargar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).cargar(data)


@importacion_precios_router.post('/importacion_precios/validar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_precios_validar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).validar(data)


@importacion_precios_router.post('/importacion_precios/aplicar', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_precios_aplicar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).aplicar(data)


@importacion_precios_router.post('/importacion_precios/list', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_precios_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).list(data)


@importacion_precios_router.post('/importacion_precios/estado', tags=["Importacion"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_precios_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).estado(data)
