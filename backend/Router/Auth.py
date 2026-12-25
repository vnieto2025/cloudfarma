from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.tools import ip_valida
from Utils.decorator import http_decorator
from Utils.seguridad import COOKIE_REFRESH
from Class.Auth import Auth
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

auth_router = APIRouter()


def ip_de(request: Request):
    return ip_valida(request.client.host if request.client else None)


@auth_router.post('/auth/ingresar', tags=["Auth"], response_model=dict)
@http_decorator
def ingresar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).ingresar(data, ip_de(request), request.headers.get("user-agent"))
    return response


@auth_router.post('/auth/2fa', tags=["Auth"], response_model=dict)
@http_decorator
def segundo_paso(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).segundo_paso(data, ip_de(request), request.headers.get("user-agent"))
    return response


# Configurar el 2FA desde el ingreso (con reto) cuando el rol lo exige
@auth_router.post('/auth/2fa/preparar_ingreso', tags=["Auth"], response_model=dict)
@http_decorator
def preparar_ingreso(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).preparar_2fa(data)
    return response


@auth_router.post('/auth/2fa/activar_ingreso', tags=["Auth"], response_model=dict)
@http_decorator
def activar_ingreso(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).activar_2fa(data, ip_de(request), request.headers.get("user-agent"))
    return response


# Configurar o quitar el 2FA con la sesión abierta (Mi cuenta)
@auth_router.post('/auth/2fa/preparar', tags=["Auth"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def preparar(request: Request, db: Session = Depends(get_db)):
    response = Auth(db, request.state.user).preparar_2fa({})
    return response


@auth_router.post('/auth/2fa/activar', tags=["Auth"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def activar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db, request.state.user).activar_2fa({"codigo": data["codigo"]})
    return response


@auth_router.post('/auth/2fa/desactivar', tags=["Auth"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def desactivar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db, request.state.user).desactivar_2fa(data)
    return response


@auth_router.post('/auth/enlace', tags=["Auth"], response_model=dict)
@http_decorator
def ver_enlace(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).ver_enlace(data)
    return response


@auth_router.post('/auth/definir_clave', tags=["Auth"], response_model=dict)
@http_decorator
def definir_clave(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).definir_clave(data, ip_de(request), request.headers.get("user-agent"))
    return response


@auth_router.post('/auth/rescate', tags=["Auth"], response_model=dict)
@http_decorator
def confirmar_rescate(request: Request, db: Session = Depends(get_db)):
    return Auth(db).confirmar_rescate(getattr(request.state, "json_data", {}), ip_de(request))


@auth_router.post('/auth/recuperar', tags=["Auth"], response_model=dict)
@http_decorator
def recuperar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Auth(db).recuperar(data)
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
