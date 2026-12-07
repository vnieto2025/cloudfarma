from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Facturacion import Facturacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

facturacion_router = APIRouter()


@facturacion_router.post('/facturacion/config', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.ver"]))])
@http_decorator
def facturacion_config(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).config(data)
    return response


@facturacion_router.post('/facturacion/documento_previsto', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender"]))])
@http_decorator
def facturacion_documento_previsto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).documento_previsto(data)
    return response


@facturacion_router.post('/facturacion/conector', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.configurar"]))])
@http_decorator
def facturacion_conector(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).guardar_conector(data)
    return response


@facturacion_router.post('/facturacion/probar', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.configurar"]))])
@http_decorator
def facturacion_probar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).probar(data)
    return response


@facturacion_router.post('/facturacion/modo', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.cambiar_modo"]))])
@http_decorator
def facturacion_modo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).cambiar_modo(data)
    return response


@facturacion_router.post('/facturacion/declaracion', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.cambiar_modo"]))])
@http_decorator
def facturacion_declaracion(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).declarar(data)
    return response


@facturacion_router.post('/facturacion/tope', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.ver"]))])
@http_decorator
def facturacion_tope(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).tope(data)
    return response


@facturacion_router.post('/facturacion/numeraciones', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.ver"]))])
@http_decorator
def facturacion_numeraciones(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).numeraciones(data)
    return response


@facturacion_router.post('/facturacion/numeracion_save', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.numeraciones"]))])
@http_decorator
def facturacion_numeracion_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).guardar_numeracion(data)
    return response


@facturacion_router.post('/facturacion/numeracion_estado', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.numeraciones"]))])
@http_decorator
def facturacion_numeracion_estado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).estado_numeracion(data)
    return response


@facturacion_router.post('/facturacion/documentos', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.ver"]))])
@http_decorator
def facturacion_documentos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).documentos(data)
    return response


@facturacion_router.post('/facturacion/reenviar', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["facturacion.reenviar"]))])
@http_decorator
def facturacion_reenviar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).reenviar(data)
    return response


@facturacion_router.post('/facturacion/alertas', tags=["Facturacion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "facturacion.ver", "tablero.ver"]))])
@http_decorator
def facturacion_alertas(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Facturacion(db, request.state.user).alertas(data)
    return response
