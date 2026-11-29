from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.ImportacionInventario import ImportacionInventario as Importacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

importacion_inventario_router = APIRouter()
PERMISO = [Depends(JWTBearer(permisos=["inventario.carga_inicial"]))]


@importacion_inventario_router.post('/importacion_inventario/plantilla', tags=["Inventario"], dependencies=PERMISO)
@http_decorator
def importacion_inventario_plantilla(request: Request, db: Session = Depends(get_db)):
    return Importacion(db, request.state.user).plantilla({})


@importacion_inventario_router.post('/importacion_inventario/cargar', tags=["Inventario"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_inventario_cargar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).cargar(data)


@importacion_inventario_router.post('/importacion_inventario/validar', tags=["Inventario"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_inventario_validar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).validar(data)


@importacion_inventario_router.post('/importacion_inventario/aplicar', tags=["Inventario"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_inventario_aplicar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).aplicar(data)


@importacion_inventario_router.post('/importacion_inventario/list', tags=["Inventario"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_inventario_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).list(data)


@importacion_inventario_router.post('/importacion_inventario/estado', tags=["Inventario"], response_model=dict, dependencies=PERMISO)
@http_decorator
def importacion_inventario_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    return Importacion(db, request.state.user).estado(data)
