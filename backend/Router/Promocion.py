from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Promocion import Promocion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

promocion_router = APIRouter()


@promocion_router.post('/promocion/contexto', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.ver']))])
@http_decorator
def promocion_contexto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).contexto(data)
    return response


@promocion_router.post('/promocion/list', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.ver']))])
@http_decorator
def promocion_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).listar(data)
    return response


@promocion_router.post('/promocion/detalle', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.ver']))])
@http_decorator
def promocion_detalle(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).detalle(data)
    return response


@promocion_router.post('/promocion/revisar', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.editar']))])
@http_decorator
def promocion_revisar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).revisar(data)
    return response


@promocion_router.post('/promocion/guardar', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.editar']))])
@http_decorator
def promocion_guardar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).guardar(data)
    return response


@promocion_router.post('/promocion/estado', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.editar']))])
@http_decorator
def promocion_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).cambiar_estado(data)
    return response


@promocion_router.post('/promocion/liquidacion', tags=["Promocion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['promociones.ver', 'inventario.ver']))])
@http_decorator
def promocion_liquidacion(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Promocion(db, request.state.user).liquidacion(data)
    return response
