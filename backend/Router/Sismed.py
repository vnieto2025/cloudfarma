from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Sismed import Sismed
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

sismed_router = APIRouter()


@sismed_router.post('/sismed/resumen', tags=["Sismed"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["sismed.ver"]))])
@http_decorator
def sismed_resumen(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).resumen(data)
    return response


@sismed_router.post('/sismed/vista_previa', tags=["Sismed"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["sismed.ver"]))])
@http_decorator
def sismed_vista_previa(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).vista_previa(data)
    return response


@sismed_router.post('/sismed/documentos', tags=["Sismed"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["sismed.ver"]))])
@http_decorator
def sismed_documentos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).documentos(data)
    return response


@sismed_router.post('/sismed/generar', tags=["Sismed"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["sismed.generar"]))])
@http_decorator
def sismed_generar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).generar(data)
    return response


@sismed_router.post('/sismed/excluir', tags=["Sismed"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=["sismed.generar"]))])
@http_decorator
def sismed_excluir(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).excluir(data)
    return response


@sismed_router.post('/sismed/descargar', tags=["Sismed"], dependencies=[Depends(JWTBearer(permisos=["sismed.ver"]))])
@http_decorator
def sismed_descargar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Sismed(db, request.state.user).descargar(data)
    return response
