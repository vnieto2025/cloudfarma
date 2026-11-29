from Utils.tools import ip_valida
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Utils.seguridad import COOKIE_REFRESH
from Class.Auth import Auth
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

auth_router = APIRouter()


@auth_router.post('/auth/ingresar', tags=["Auth"], response_model=dict)
@http_decorator
def ingresar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).ingresar(data, ip_valida(request.client.host if request.client else None), request.headers.get("user-agent"))
    return response


@auth_router.post('/auth/refrescar', tags=["Auth"], response_model=dict)
@http_decorator
def refrescar(request: Request, db: Session = Depends(get_db)):
    response = Auth(db).refrescar(request.cookies.get(COOKIE_REFRESH))
    return response


@auth_router.post('/auth/salir', tags=["Auth"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def salir(request: Request, db: Session = Depends(get_db)):
    response = Auth(db, request.state.user).salir()
    return response


@auth_router.post('/auth/yo', tags=["Auth"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def yo(request: Request, db: Session = Depends(get_db)):
    response = Auth(db, request.state.user).yo()
    return response
