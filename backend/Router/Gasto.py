from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Gasto import Gasto
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

gasto_router = APIRouter()


@gasto_router.post('/gasto/contexto', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.registrar", "gastos.ver"]))])
@http_decorator
def gasto_contexto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).contexto(data)
    return response


@gasto_router.post('/gasto/registrar', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.registrar"]))])
@http_decorator
def gasto_registrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).registrar(data)
    return response


@gasto_router.post('/gasto/anular', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.anular"]))])
@http_decorator
def gasto_anular(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).anular(data)
    return response


@gasto_router.post('/gasto/soporte', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.ver"]))])
@http_decorator
def gasto_soporte(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).soporte(data)
    return response


@gasto_router.post('/gasto/list', tags=["Gasto"], response_model=None, dependencies=[Depends(JWTBearer(permisos=["gastos.ver"]))])
@http_decorator
def gasto_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).listar(data)
    return response


@gasto_router.post('/gasto/resumen', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.ver"]))])
@http_decorator
def gasto_resumen(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).resumen(data)
    return response


@gasto_router.post('/gasto/exportar', tags=["Gasto"], dependencies=[Depends(JWTBearer(permisos=["gastos.ver"]))])
@http_decorator
def gasto_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).exportar(data)
    return response


@gasto_router.post('/gasto/categorias', tags=["Gasto"], response_model=None, dependencies=[Depends(JWTBearer(permisos=["gastos.ver", "gastos.configurar"]))])
@http_decorator
def gasto_categorias(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).categorias(data)
    return response


@gasto_router.post('/gasto/guardar_categoria', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.configurar"]))])
@http_decorator
def gasto_guardar_categoria(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).guardar_categoria(data)
    return response


@gasto_router.post('/gasto/guardar_caja_menor', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.configurar"]))])
@http_decorator
def gasto_guardar_caja_menor(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).guardar_caja_menor(data)
    return response


@gasto_router.post('/gasto/reembolsar', tags=["Gasto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["gastos.configurar"]))])
@http_decorator
def gasto_reembolsar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Gasto(db, request.state.user).reembolsar(data)
    return response
