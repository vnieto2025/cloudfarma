from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Producto import Producto
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

producto_router = APIRouter()


@producto_router.post('/producto/list', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def producto_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).list(data)
    return response


@producto_router.post('/producto/get', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def producto_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).get(data)
    return response


@producto_router.post('/producto/save', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def producto_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).save(data)
    return response


@producto_router.post('/producto/change_status', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def producto_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).change_status(data)
    return response


@producto_router.post('/producto/resolver_codigo', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def producto_resolver_codigo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).resolver_codigo(data)
    return response


@producto_router.post('/producto/analizar_gs1', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def producto_analizar_gs1(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).analizar_gs1(data)
    return response


@producto_router.post('/producto/equivalentes', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def producto_equivalentes(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).equivalentes(data)
    return response


@producto_router.post('/producto/equivalencia_manual', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def producto_equivalencia_manual(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).equivalencia_manual(data)
    return response


@producto_router.post('/producto/agregar_codigo', tags=["Producto"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["catalogo.editar"]))])
@http_decorator
def producto_agregar_codigo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Producto(db, request.state.user).agregar_codigo(data)
    return response
