"""
Registro de errores del servidor y de la interfaz (F4-01 tarea 7.8), agrupados por huella en evento_error.

No guarda la petición ni los valores: solo la ruta, el tipo, dónde ocurrió y un mensaje con correos y números largos tapados,
porque los mensajes pueden traer datos de pacientes. Registrar un error nunca puede causar otro.
"""
import hashlib
import re
import traceback
from sqlalchemy import exc, text
from Config.db import SessionLocal
from Utils.tools import nuevo_id

CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
NUMERO = re.compile(r"\d[\d. ]{5,}\d")
IDENTIFICADOR = re.compile(r"[0-9a-f]{8}-[0-9a-f-]{27}", re.I)


def limpiar(mensaje, largo=300) -> str:
    mensaje = IDENTIFICADOR.sub("[id]", str(mensaje or ""))
    mensaje = CORREO.sub("[correo]", mensaje)
    return NUMERO.sub("[número]", mensaje).replace("\x00", "")[:largo]


def registrar(origen: str, ruta: str, tipo: str, mensaje="", detalle="", empresa_id=None):
    try:
        ruta, tipo, mensaje, detalle = limpiar(ruta, 200), limpiar(tipo, 100), limpiar(mensaje), limpiar(detalle, 3000)
        huella = hashlib.sha256(f"{origen}|{ruta}|{tipo}|{detalle.splitlines()[-1] if detalle else mensaje}".encode()).hexdigest()
        db = SessionLocal()
        try:
            db.execute(text("""
                INSERT INTO evento_error (id, huella, origen, ruta, tipo, mensaje, detalle, empresa_ref, veces, ultimo_en)
                VALUES (:id, :huella, :origen, :ruta, :tipo, :mensaje, :detalle, :empresa, 1, now())
                ON CONFLICT (huella) DO UPDATE SET veces = evento_error.veces + 1, ultimo_en = now(), resuelto_en = NULL,
                    mensaje = EXCLUDED.mensaje, empresa_ref = EXCLUDED.empresa_ref"""),
                {"id": nuevo_id(), "huella": huella, "origen": origen, "ruta": ruta, "tipo": tipo, "mensaje": mensaje, "detalle": detalle,
                 "empresa": empresa_id})
            db.commit()
        finally:
            db.close()
    except Exception as error:
        print(f"[errores] no se pudo registrar: {type(error).__name__}")


def registrar_excepcion(ruta: str, error: Exception, empresa_id=None):
    # El texto de un error de la base trae la consulta y a veces los valores de la fila: basta con el tipo
    mensaje = type(error.orig).__name__ if isinstance(error, exc.DBAPIError) and error.orig else str(error)
    pila = "\n".join(f"{m.filename.replace(chr(92), '/').split('/backend/')[-1]}:{m.lineno} {m.name}"
                     for m in traceback.extract_tb(error.__traceback__)[-12:])
    registrar("servidor", ruta, type(error).__name__, mensaje, pila, empresa_id)
