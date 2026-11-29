from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Operaciones import Operaciones
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

operaciones_router = APIRouter()


@operaciones_router.post('/inventario/ajuste', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ajustar']))])
@http_decorator
def inventario_ajuste(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).ajuste(data)
    return response


@operaciones_router.post('/inventario/merma', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.merma']))])
@http_decorator
def inventario_merma(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).merma(data)
    return response


@operaciones_router.post('/inventario/motivos', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_motivos(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).motivos(data)
    return response


@operaciones_router.post('/inventario/traslado', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.trasladar']))])
@http_decorator
def inventario_traslado(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).traslado(data)
    return response


@operaciones_router.post('/inventario/traslado_recibir', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.trasladar']))])
@http_decorator
def inventario_traslado_recibir(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).recibir(data)
    return response


@operaciones_router.post('/inventario/traslado_anular', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.trasladar']))])
@http_decorator
def inventario_traslado_anular(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).anular(data)
    return response


@operaciones_router.post('/inventario/traslados', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_traslados(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).traslados(data)
    return response


@operaciones_router.post('/conteo/abrir', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.contar']))])
@http_decorator
def conteo_abrir(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).abrir_conteo(data)
    return response


@operaciones_router.post('/conteo/get', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.contar', 'inventario.cerrar_conteo']))])
@http_decorator
def conteo_get(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).conteo(data)
    return response


@operaciones_router.post('/conteo/linea', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.contar', 'inventario.cerrar_conteo']))])
@http_decorator
def conteo_linea(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).linea_conteo(data)
    return response


@operaciones_router.post('/conteo/quitar_linea', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.contar', 'inventario.cerrar_conteo']))])
@http_decorator
def conteo_quitar_linea(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).quitar_linea(data)
    return response


@operaciones_router.post('/conteo/cerrar', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.cerrar_conteo']))])
@http_decorator
def conteo_cerrar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).cerrar_conteo(data)
    return response


@operaciones_router.post('/conteo/anular', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.contar', 'inventario.cerrar_conteo']))])
@http_decorator
def conteo_anular(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).anular_conteo(data)
    return response


@operaciones_router.post('/conteo/list', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def conteo_list(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).conteos(data)
    return response


@operaciones_router.post('/inventario/kardex', tags=["Inventario"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_kardex(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).kardex(data)
    return response


@operaciones_router.post('/inventario/kardex_exportar', tags=["Inventario"], dependencies=[Depends(JWTBearer(permisos=['inventario.ver']))])
@http_decorator
def inventario_kardex_exportar(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Operaciones(db, request.state.user).kardex_exportar(data)
    return response
