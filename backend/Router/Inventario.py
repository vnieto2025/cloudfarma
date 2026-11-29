from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Inventario import Inventario
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

inventario_router = APIRouter()


@inventario_router.post('/inventario/existencias', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_existencias(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Inventario(db, request.state.user).existencias(data)
    return response


@inventario_router.post('/inventario/lotes', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_lotes(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Inventario(db, request.state.user).lotes(data)
    return response


@inventario_router.post('/inventario/carga_inicial', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.carga_inicial']))])
@http_decorator
def inventario_carga_inicial(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Inventario(db, request.state.user).carga_inicial(data)
    return response


@inventario_router.post('/inventario/mover', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.trasladar']))])
@http_decorator
def inventario_mover(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Inventario(db, request.state.user).mover(data)
    return response


@inventario_router.post('/inventario/simular_salida', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_simular_salida(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Inventario(db, request.state.user).simular_salida(data)
    return response
