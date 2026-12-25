from fastapi import APIRouter, Request, Depends
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from Class.Soporte import Soporte, contexto_soporte
from Config.db import get_db
from Router.Auth import ip_de
from Utils.contexto import sesion_invalida
from Utils.decorator import http_decorator
from Utils.seguridad import validar_soporte

soporte_router = APIRouter()
portador = HTTPBearer(auto_error=False)


def con_soporte(request: Request, credenciales=Depends(portador), db: Session = Depends(get_db)):
    """ Solo un token de soporte: el de una droguería tiene otro tipo y no sirve aquí (ni este sirve allá) """
    if not credenciales:
        raise sesion_invalida("Debes iniciar sesión.")
    request.state.soporte = contexto_soporte(db, validar_soporte(credenciales.credentials), ip_de(request))


@soporte_router.post('/soporte/ingresar', tags=["Soporte"], response_model=dict)
@http_decorator
def soporte_ingresar(request: Request, db: Session = Depends(get_db)):
    return Soporte(db).ingresar(getattr(request.state, "json_data", {}), ip_de(request))


@soporte_router.post('/soporte/salir', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_salir(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).salir()


@soporte_router.post('/soporte/empresas', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_empresas(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).empresas()


@soporte_router.post('/soporte/empresa/estado', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_empresa_estado(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).estado(getattr(request.state, "json_data", {}))


@soporte_router.post('/soporte/empresa/administradores', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_empresa_administradores(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).administradores(getattr(request.state, "json_data", {}))


@soporte_router.post('/soporte/rescatar_2fa', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_rescatar(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).rescatar(getattr(request.state, "json_data", {}))


@soporte_router.post('/soporte/errores', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_errores(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).errores(getattr(request.state, "json_data", {}))


@soporte_router.post('/soporte/error/resolver', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_resolver(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).resolver(getattr(request.state, "json_data", {}))


@soporte_router.post('/soporte/salud', tags=["Soporte"], response_model=dict, dependencies=[Depends(con_soporte)])
@http_decorator
def soporte_salud(request: Request, db: Session = Depends(get_db)):
    return Soporte(db, request.state.soporte).salud()
