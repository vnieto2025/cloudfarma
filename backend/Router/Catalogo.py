from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from Utils.decorator import http_decorator
from Class.Catalogo import Catalogo
from Middleware.jwt_bearer import JWTBearer
from Config.db import get_db

catalogo_router = APIRouter()


@catalogo_router.post('/catalogo/opciones', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def catalogo_opciones(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).opciones(data)
    return response


@catalogo_router.post('/catalogo/guardar_categoria', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_guardar_categoria(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).guardar_categoria(data)
    return response


@catalogo_router.post('/catalogo/guardar_laboratorio', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_guardar_laboratorio(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).guardar_laboratorio(data)
    return response


@catalogo_router.post('/catalogo/guardar_impuesto', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['config.empresa']))])
@http_decorator
def catalogo_guardar_impuesto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).guardar_impuesto(data)
    return response


@catalogo_router.post('/catalogo/guardar_lista', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.precios']))])
@http_decorator
def catalogo_guardar_lista(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).guardar_lista(data)
    return response


@catalogo_router.post('/catalogo/maestro', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def catalogo_maestro(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).maestro(data)
    return response


@catalogo_router.post('/catalogo/precios', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.precios']))])
@http_decorator
def catalogo_precios(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).precios(data)
    return response


@catalogo_router.post('/catalogo/historial_precios', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def catalogo_historial_precios(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).historial_precios(data)
    return response


@catalogo_router.post('/catalogo/cambio_masivo', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.precios']))])
@http_decorator
def catalogo_cambio_masivo(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).cambio_masivo(data)
    return response


@catalogo_router.post('/catalogo/subir_foto', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_subir_foto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).subir_foto(data)
    return response


@catalogo_router.post('/catalogo/foto_principal', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_foto_principal(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).foto_principal(data)
    return response


@catalogo_router.post('/catalogo/quitar_foto', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_quitar_foto(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).quitar_foto(data)
    return response


@catalogo_router.post('/catalogo/subir_documento', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_subir_documento(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).subir_documento(data)
    return response


@catalogo_router.post('/catalogo/quitar_documento', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.editar']))])
@http_decorator
def catalogo_quitar_documento(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).quitar_documento(data)
    return response


@catalogo_router.post('/catalogo/sincronizacion', tags=["Catalogo"], response_model=dict, dependencies=[Depends(JWTBearer(permisos=['catalogo.ver']))])
@http_decorator
def catalogo_sincronizacion(request: Request, db: Session = Depends(get_db)):
    data = getattr(request.state, "json_data", {})
    response = Catalogo(db, request.state.user).sincronizacion(data)
    return response
