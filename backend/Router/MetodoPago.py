from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.MetodoPago import MetodoPago
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

metodo_pago_router = APIRouter()


@metodo_pago_router.post('/metodo_pago/list', tags=["MetodoPago"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["caja.vender", "config.empresa", "creditos.abonar"]))])
@http_decorator
def metodo_pago_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = MetodoPago(db, request.state.user).list(data)
    return response


@metodo_pago_router.post('/metodo_pago/save', tags=["MetodoPago"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["config.empresa"]))])
@http_decorator
def metodo_pago_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = MetodoPago(db, request.state.user).save(data)
    return response


@metodo_pago_router.post('/metodo_pago/change_status', tags=["MetodoPago"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["config.empresa"]))])
@http_decorator
def metodo_pago_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = MetodoPago(db, request.state.user).change_status(data)
    return response
