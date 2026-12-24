from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Controlado import Controlado
from Class.LibroControlado import LibroControlado
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

controlado_router = APIRouter()


@controlado_router.post('/controlado/resumen', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_resumen(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).resumen(data)
    return response


@controlado_router.post('/controlado/list', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).listar(data)
    return response


@controlado_router.post('/controlado/exportar', tags=["Controlado"], dependencies=[Depends(JWTBearer(permisos=["controlados.exportar"]))])
@http_decorator
def controlado_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).exportar(data)
    return response


@controlado_router.post('/controlado/grupos', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver", "catalogo.editar"]))])
@http_decorator
def controlado_grupos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).grupos(data)
    return response


@controlado_router.post('/controlado/medicos', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_medicos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).medicos(data)
    return response


@controlado_router.post('/controlado/guardar_medico', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.editar"]))])
@http_decorator
def controlado_guardar_medico(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Controlado(db, request.state.user).guardar_medico(data)
    return response


@controlado_router.post('/controlado/libro', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_libro(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = LibroControlado(db, request.state.user).libro(data)
    return response


@controlado_router.post('/controlado/periodos', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_periodos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = LibroControlado(db, request.state.user).periodos(data)
    return response


@controlado_router.post('/controlado/saldos', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.ver"]))])
@http_decorator
def controlado_saldos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = LibroControlado(db, request.state.user).saldos(data)
    return response


@controlado_router.post('/controlado/cerrar_libro', tags=["Controlado"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["controlados.editar"]))])
@http_decorator
def controlado_cerrar_libro(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = LibroControlado(db, request.state.user).cerrar(data)
    return response


@controlado_router.post('/controlado/exportar_libro', tags=["Controlado"], dependencies=[Depends(JWTBearer(permisos=["controlados.exportar"]))])
@http_decorator
def controlado_exportar_libro(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = LibroControlado(db, request.state.user).exportar(data)
    return response
