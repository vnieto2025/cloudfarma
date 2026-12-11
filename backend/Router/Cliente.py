from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Cliente import Cliente
from Class.ImportacionClientes import ImportacionClientes
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

cliente_router = APIRouter()


@cliente_router.post('/cliente/opciones', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "clientes.ver"]))])
@http_decorator
def cliente_opciones(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).opciones(data)
    return response


@cliente_router.post('/cliente/buscar', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "clientes.ver"]))])
@http_decorator
def cliente_buscar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).buscar(data)
    return response


@cliente_router.post('/cliente/get', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "clientes.ver"]))])
@http_decorator
def cliente_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).get(data)
    return response


@cliente_router.post('/cliente/save', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["clientes.editar"]))])
@http_decorator
def cliente_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).save(data)
    return response


@cliente_router.post('/cliente/list', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["clientes.ver"]))])
@http_decorator
def cliente_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).list(data)
    return response


@cliente_router.post('/cliente/detalle', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["clientes.ver"]))])
@http_decorator
def cliente_detalle(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).detalle(data)
    return response


@cliente_router.post('/cliente/formulas', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["ver.datos_sensibles"]))])
@http_decorator
def cliente_formulas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Cliente(db, request.state.user).formulas(data)
    return response


@cliente_router.post('/cliente/plantilla', tags=["Cliente"], dependencies=[Depends(JWTBearer(permisos=["clientes.importar"]))])
@http_decorator
def cliente_plantilla(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = ImportacionClientes(db, request.state.user).plantilla(data)
    return response


@cliente_router.post('/cliente/importar_revisar', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["clientes.importar"]))])
@http_decorator
def cliente_importar_revisar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = ImportacionClientes(db, request.state.user).revisar(data)
    return response


@cliente_router.post('/cliente/importar', tags=["Cliente"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["clientes.importar"]))])
@http_decorator
def cliente_importar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = ImportacionClientes(db, request.state.user).aplicar(data)
    return response
