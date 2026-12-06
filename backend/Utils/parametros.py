"""
Parámetros con vigencia (F1-02 §8, RN-PLA-03).

parametro(db, empresa_id, clave, fecha) devuelve el valor vigente de la empresa o, si no tiene, el global.
Un parámetro no se modifica: un cambio es una fila nueva con su vigente_desde; manda la de vigente_desde
más reciente que no sea futura. La caché es en memoria del proceso, por empresa, y se invalida al guardar (ADR-017).
"""
from sqlalchemy import or_
from Models.parametro_model import ParametroModel
from Utils.tools import fecha_local

_cache = {}


def invalidar(empresa_id):
    for llave in [k for k in _cache if k[0] == str(empresa_id)]:
        _cache.pop(llave, None)


def vigente(db, empresa_id, clave: str, fecha=None):
    """ Fila vigente (propia antes que global) o None """
    fecha = fecha or fecha_local()
    filas = db.query(ParametroModel).filter(
        ParametroModel.clave == clave,
        or_(ParametroModel.empresa_id == empresa_id, ParametroModel.empresa_id.is_(None)),
        ParametroModel.vigente_desde <= fecha,
        or_(ParametroModel.vigente_hasta.is_(None), ParametroModel.vigente_hasta >= fecha),
    ).order_by(ParametroModel.empresa_id.is_(None), ParametroModel.vigente_desde.desc(), ParametroModel.creado_en.desc()).first()
    return filas


def parametro(db, empresa_id, clave: str, fecha=None, defecto=None):
    fecha = fecha or fecha_local()
    llave = (str(empresa_id), clave, fecha)
    if llave not in _cache:
        fila = vigente(db, empresa_id, clave, fecha)
        _cache[llave] = fila.valor if fila else defecto
    return _cache[llave]
