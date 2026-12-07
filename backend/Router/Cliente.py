from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Cliente import Cliente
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
