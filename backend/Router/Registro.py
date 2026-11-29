from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Registro import Registro
from Config.db import get_db
from Router.Auth import ip_de

registro_router = APIRouter()


@registro_router.post('/registro/solicitar', tags=["Registro"], response_model=dict)
@http_decorator
def solicitar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Registro(db).solicitar(data)
    return response


@registro_router.post('/registro/verificar', tags=["Registro"], response_model=dict)
@http_decorator
def verificar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Registro(db).verificar(data)
    return response


@registro_router.post('/registro/completar', tags=["Registro"], response_model=dict)
@http_decorator
def completar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Registro(db).completar(data, ip_de(request), request.headers.get("user-agent"))
    return response
