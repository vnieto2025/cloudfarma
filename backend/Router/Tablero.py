from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Tablero import Tablero
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

tablero_router = APIRouter()


@tablero_router.post('/tablero/resumen', tags=["Tablero"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['tablero.ver']))])
@http_decorator
def tablero_resumen(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Tablero(db, request.state.user).resumen(data)
    return response


@tablero_router.post('/tablero/alerta_estado', tags=["Tablero"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['tablero.ver']))])
@http_decorator
def tablero_alerta_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Tablero(db, request.state.user).alerta_estado(data)
    return response


@tablero_router.post('/tablero/inicio', tags=["Tablero"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['compras.ver', 'inventario.ver', 'reportes.ver', 'controlados.ver']))])
@http_decorator
def tablero_inicio(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Tablero(db, request.state.user).inicio(data)
    return response
