from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Autorizacion import Autorizacion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

autorizacion_router = APIRouter()


@autorizacion_router.post('/autorizacion/crear', tags=["Autorizacion"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def autorizacion_crear(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Autorizacion(db, request.state.user).crear(data)
    return response


@autorizacion_router.post('/autorizacion/llave', tags=["Autorizacion"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def autorizacion_llave(request: Request, db: Session = Depends(get_db)):
    return Autorizacion(db, request.state.user).opciones_llave(getattr(request.state, "json_data", {}))
