"""
Idempotencia de las escrituras (F1-04 §10: "todas las escrituras exigen Idempotency-Key").

La clave se reserva con un INSERT dentro de la MISMA transacción de la acción. Si llega la misma petición dos
veces a la vez, la segunda espera a que la primera termine (bloqueo de la llave primaria) y recibe la respuesta
guardada; si llega después, también. La misma clave con otros datos es un error.
"""
import hashlib
import json
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text
from Utils.tools import CustomException, Tools


def huella(cuerpo: dict) -> str:
    return hashlib.sha256(json.dumps(cuerpo, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def reservar(db, ctx: dict, ruta: str, cuerpo: dict):
    """ Devuelve la respuesta guardada si la operación ya se hizo; None si es nueva (y queda reservada) """
    clave = (ctx.get("idempotencia") or "").strip()
    if not 8 <= len(clave) <= 100:
        raise CustomException("Falta el encabezado Idempotency-Key en esta operación.", 428)
    nueva = db.execute(text("INSERT INTO idempotencia (empresa_id, clave, ruta, hash_cuerpo, creado_en) VALUES (:e, :c, :r, :h, now()) "
                            "ON CONFLICT DO NOTHING RETURNING clave"),
                       {"e": ctx["empresa_id"], "c": clave, "r": ruta, "h": huella(cuerpo)}).first()
    if nueva:
        return None
    fila = db.execute(text("SELECT ruta, hash_cuerpo, respuesta, estado_http FROM idempotencia WHERE empresa_id = :e AND clave = :c"),
                      {"e": ctx["empresa_id"], "c": clave}).first()
    if fila.ruta != ruta or fila.hash_cuerpo != huella(cuerpo):
        raise CustomException("Esa clave de operación ya se usó con otros datos.", 422)
    db.rollback()
    return Tools().output(fila.estado_http or 200, fila.respuesta.get("message", "Operación ya registrada."), fila.respuesta.get("data"))


def guardar(db, ctx: dict, codigo: int, mensaje: str, datos):
    """ Guarda la respuesta en la misma transacción (antes del commit) y la devuelve """
    respuesta = {"message": mensaje, "data": jsonable_encoder(datos)}
    db.execute(text("UPDATE idempotencia SET respuesta = :r, estado_http = :s WHERE empresa_id = :e AND clave = :c"),
               {"r": json.dumps(respuesta), "s": codigo, "e": ctx["empresa_id"], "c": ctx["idempotencia"].strip()})
    return Tools().output(codigo, mensaje, datos)
