from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Sesion import Sesion
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

sesion_router = APIRouter()


@sesion_router.post('/sesion/list', tags=["Sesion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def sesion_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sesion(db, request.state.user).list(data)
    return response


@sesion_router.post('/sesion/cerrar', tags=["Sesion"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.usuarios']))])
@http_decorator
def sesion_cerrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sesion(db, request.state.user).cerrar(data)
    return response
