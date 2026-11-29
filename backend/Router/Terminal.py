from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Terminal import Terminal
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

terminal_router = APIRouter()


@terminal_router.post('/terminal/list', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.terminales']))])
@http_decorator
def terminal_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).list(data)
    return response


@terminal_router.post('/terminal/create', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.terminales']))])
@http_decorator
def terminal_create(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).create(data)
    return response


@terminal_router.post('/terminal/generar_codigo', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.terminales']))])
@http_decorator
def terminal_generar_codigo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).generar_codigo(data)
    return response


@terminal_router.post('/terminal/emparejar', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.terminales']))])
@http_decorator
def terminal_emparejar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).emparejar(data)
    return response


@terminal_router.post('/terminal/verificar', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def terminal_verificar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).verificar(data)
    return response


@terminal_router.post('/terminal/revocar', tags=["Terminal"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.terminales']))])
@http_decorator
def terminal_revocar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Terminal(db, request.state.user).revocar(data)
    return response
