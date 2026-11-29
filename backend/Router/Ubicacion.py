from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Ubicacion import Ubicacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

ubicacion_router = APIRouter()


@ubicacion_router.post('/ubicacion/list', tags=["Ubicacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def ubicacion_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Ubicacion(db, request.state.user).list(data)
    return response


@ubicacion_router.post('/ubicacion/contenido', tags=["Ubicacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def ubicacion_contenido(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Ubicacion(db, request.state.user).contenido(data)
    return response


@ubicacion_router.post('/ubicacion/save', tags=["Ubicacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['ubicaciones.editar']))])
@http_decorator
def ubicacion_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Ubicacion(db, request.state.user).save(data)
    return response


@ubicacion_router.post('/ubicacion/change_status', tags=["Ubicacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['ubicaciones.editar']))])
@http_decorator
def ubicacion_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Ubicacion(db, request.state.user).change_status(data)
    return response
