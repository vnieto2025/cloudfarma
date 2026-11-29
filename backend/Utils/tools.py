from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import unicodedata
import uuid
import ipaddress

DEFAULT_TIMEZONE = "America/Bogota"


# Identificadores UUID v7 generados por la aplicación (F1-01 §1): ordenados en el tiempo, sin DEFAULT en la base
def nuevo_id():
    return uuid.uuid7()


# Convierte un texto en UUID; None si no es válido
def como_uuid(valor):
    if isinstance(valor, uuid.UUID):
        return valor
    try:
        return uuid.UUID(str(valor))
    except (TypeError, ValueError, AttributeError):
        return None


# Fecha y hora actual en UTC (F1-01 §1). Se usa como default de las columnas DateTime(timezone=True).
def now():
    return datetime.now(timezone.utc)


# Pasa una fecha a la hora de Colombia para mostrarla o agruparla
def to_local(value: datetime, tz_name: str = DEFAULT_TIMEZONE):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(ZoneInfo(tz_name or DEFAULT_TIMEZONE))


# Fecha de hoy en Colombia (vencimientos, vigencias de parámetros)
def fecha_local(tz_name: str = DEFAULT_TIMEZONE):
    return to_local(now(), tz_name).date()


# IP del cliente si es válida (la columna es inet); None si no lo es
def ip_valida(valor):
    try:
        return str(ipaddress.ip_address(valor)) if valor else None
    except ValueError:
        return None


# Pasa un texto a minúsculas, sin tildes y con espacios simples ("José  Pérez" -> "jose perez")
def normalize_text(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().split())


# Quita espacios repetidos de un texto; devuelve None si queda vacío
def clean_text(text):
    if text is None:
        return None
    text = " ".join(str(text).split())
    return text or None


class Tools:

    """ Esta funcion permite darle formato a la respuesta de la API """
    def output(self, codigo, message, data={}):

        response = JSONResponse(
            status_code=codigo,
            content=jsonable_encoder({
                "code": codigo,
                "message": message,
                "data": data,
            }),
            media_type="application/json"
        )
        return response

    def result(self, msg, code=400, error="", data=[]):
        return {
            "body": {
                "statusCode": code,
                "message": msg,
                "data": data,
                "Exception": error
            }
        }

    # Función para formatear los numeros
    def format_number(self, numero):
        formateado = f"{numero:,.0f}".replace(",", ".")
        return formateado


class CustomException(Exception):
    """ Esta clase hereda de la clase Exception y permite
        interrumpir la ejecucion de un metodo invocando una excepcion
        personalizada """
    def __init__(self, message="", codigo=400, data={}):
        self.codigo = codigo
        self.message = message
        self.data = data
        self.resultado = {
            "body": {
                "statusCode": codigo,
                "message": message,
                "data": data,
                "Exception": "CustomException"
            }
        }
