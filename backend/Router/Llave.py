from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Llave import Llave
from Router.Auth import ip_de
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

llave_router = APIRouter()


@llave_router.post('/llave/list', tags=["Llave"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def llave_list(request: Request, db: Session = Depends(get_db)):
    return Llave(db, request.state.user).list()


@llave_router.post('/llave/opciones', tags=["Llave"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def llave_opciones(request: Request, db: Session = Depends(get_db)):
    return Llave(db, request.state.user).opciones(getattr(request.state, "json_data", {}))


@llave_router.post('/llave/registrar', tags=["Llave"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def llave_registrar(request: Request, db: Session = Depends(get_db)):
    return Llave(db, request.state.user).registrar(getattr(request.state, "json_data", {}))


@llave_router.post('/llave/quitar', tags=["Llave"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def llave_quitar(request: Request, db: Session = Depends(get_db)):
    return Llave(db, request.state.user).quitar(getattr(request.state, "json_data", {}))


# Segundo paso del ingreso: con el reto de la clave ya verificada, sin sesión todavía
@llave_router.post('/auth/2fa/llave/opciones', tags=["Auth"], response_model=dict)
@http_decorator
def ingreso_opciones(request: Request, db: Session = Depends(get_db)):
    return Llave(db).opciones_ingreso(getattr(request.state, "json_data", {}))


@llave_router.post('/auth/2fa/llave', tags=["Auth"], response_model=dict)
@http_decorator
def ingreso_llave(request: Request, db: Session = Depends(get_db)):
    return Llave(db).ingresar_con_llave(getattr(request.state, "json_data", {}), ip_de(request), request.headers.get("user-agent"))
