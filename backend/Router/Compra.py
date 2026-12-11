from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Compra import Compra
from Class.Proveedor import Proveedor
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

compra_router = APIRouter()


@compra_router.post('/proveedor/list', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver", "compras.registrar"]))])
@http_decorator
def proveedor_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Proveedor(db, request.state.user).list(data)
    return response


@compra_router.post('/proveedor/save', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["proveedores.editar"]))])
@http_decorator
def proveedor_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Proveedor(db, request.state.user).save(data)
    return response


@compra_router.post('/proveedor/change_status', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["proveedores.editar"]))])
@http_decorator
def proveedor_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Proveedor(db, request.state.user).change_status(data)
    return response


@compra_router.post('/compra/list', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).list(data)
    return response


@compra_router.post('/compra/borrador', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_borrador(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).borrador(data)
    return response


@compra_router.post('/compra/guardar', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.registrar"]))])
@http_decorator
def compra_guardar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).guardar(data)
    return response


@compra_router.post('/compra/descartar', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.registrar"]))])
@http_decorator
def compra_descartar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).descartar(data)
    return response


@compra_router.post('/compra/confirmar', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.registrar"]))])
@http_decorator
def compra_confirmar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).confirmar(data)
    return response


@compra_router.post('/compra/get', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).get(data)
    return response


@compra_router.post('/compra/etiquetas', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_etiquetas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).etiquetas(data)
    return response


@compra_router.post('/compra/devolver', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.devolver"]))])
@http_decorator
def compra_devolver(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).devolver(data)
    return response


@compra_router.post('/compra/importar_xml', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.registrar"]))])
@http_decorator
def compra_importar_xml(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).importar_xml(data)
    return response


@compra_router.post('/compra/relacionar', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.registrar"]))])
@http_decorator
def compra_relacionar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).relacionar(data)
    return response


@compra_router.post('/compra/sugerencia', tags=["Compras"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_sugerencia(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).sugerencia(data)
    return response


@compra_router.post('/compra/sugerencia_exportar', tags=["Compras"], dependencies=[Depends(JWTBearer(permisos=["compras.ver"]))])
@http_decorator
def compra_sugerencia_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Compra(db, request.state.user).sugerencia_exportar(data)
    return response
