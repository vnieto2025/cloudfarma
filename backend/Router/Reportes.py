from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Reportes import Reportes
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

reportes_router = APIRouter()


@reportes_router.post('/reportes/catalogo', tags=["Reportes"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["reportes.ver"]))])
@http_decorator
def reportes_catalogo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Reportes(db, request.state.user).catalogo(data)
    return response


@reportes_router.post('/reportes/ejecutar', tags=["Reportes"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["reportes.ver"]))])
@http_decorator
def reportes_ejecutar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Reportes(db, request.state.user).ejecutar(data)
    return response


@reportes_router.post('/reportes/exportar', tags=["Reportes"], dependencies=[Depends(JWTBearer(permisos=["reportes.exportar"]))])
@http_decorator
def reportes_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Reportes(db, request.state.user).exportar(data)
    return response


@reportes_router.post('/reportes/favorito', tags=["Reportes"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["reportes.ver"]))])
@http_decorator
def reportes_favorito(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Reportes(db, request.state.user).favorito(data)
    return response
