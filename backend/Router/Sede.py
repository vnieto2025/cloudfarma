from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Sede import Sede
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

sede_router = APIRouter()


@sede_router.post('/sede/list', tags=["Sede"], response_model=dict, dependencies=[Depends(JWTBearer())])
@http_decorator
def sede_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sede(db, request.state.user).list(data)
    return response


@sede_router.post('/sede/save', tags=["Sede"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def sede_save(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sede(db, request.state.user).save(data)
    return response


@sede_router.post('/sede/change_status', tags=["Sede"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def sede_change_status(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sede(db, request.state.user).change_status(data)
    return response


@sede_router.post('/sede/save_caja', tags=["Sede"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def sede_save_caja(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sede(db, request.state.user).save_caja(data)
    return response


@sede_router.post('/sede/change_status_caja', tags=["Sede"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def sede_change_status_caja(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sede(db, request.state.user).change_status_caja(data)
    return response
