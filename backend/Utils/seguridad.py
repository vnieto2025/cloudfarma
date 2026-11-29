"""
Claves, tokens y secretos (F1-02 §3).

- Claves con Argon2id, mínimo 10 caracteres, sin claves comunes.
- Token de acceso JWT de 10 minutos con usuario, empresa y sesión.
- Refresh rotativo: valor aleatorio de 256 bits que viaja en cookie httpOnly; en la base solo queda su SHA-256.
"""
import hashlib
import hmac
import os
import secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from dotenv import load_dotenv
from fastapi import HTTPException
from jwt import encode, decode, ExpiredSignatureError
from Utils.tools import now, normalize_text

load_dotenv()

ACCESO_MINUTOS = int(os.getenv("ACCESO_MINUTOS", "10"))
REFRESH_HORAS = 12
COOKIE_REFRESH = "cf_refresh"
CLAVE_MINIMA = 10

_hasher = PasswordHasher()  # Argon2id con los parámetros recomendados por la librería

# Claves que se rechazan aunque cumplan el largo (las más usadas en Colombia y en el mundo)
CLAVES_COMUNES = {
    "1234567890", "12345678910", "0123456789", "contraseña", "contrasena", "contraseña1", "password123",
    "qwertyuiop", "1q2w3e4r5t", "asdfghjkl1", "colombia123", "colombia2026", "drogueria1", "drogueria123",
    "farmacia123", "cloudfarma1", "cloudfarma123", "administrador", "admin12345", "aaaaaaaaaa", "1111111111",
    "iloveyou12", "superman12", "bogota2026", "medellin123",
}


def hash_clave(clave: str) -> str:
    return _hasher.hash(clave)


def verificar_clave(hash_guardado: str, clave: str) -> bool:
    try:
        return _hasher.verify(hash_guardado, clave)
    except (VerifyMismatchError, InvalidHashError):
        return False


# Hash de referencia para comparar aunque el usuario no exista: el tiempo de respuesta no revela si el correo está
HASH_FALSO = hash_clave(secrets.token_urlsafe(16))


def problema_clave(clave: str):
    """ Devuelve por qué una clave no sirve, o None si sirve """
    if not clave or len(clave) < CLAVE_MINIMA:
        return f"La clave debe tener mínimo {CLAVE_MINIMA} caracteres."
    if normalize_text(clave) in CLAVES_COMUNES or len(set(clave)) <= 2:
        return "Esa clave es muy común. Usa una frase o combina palabras que solo tú conozcas."
    return None


def crear_acceso(usuario_id, empresa_id, sesion_id) -> str:
    payload = {
        "usuario_id": str(usuario_id),
        "empresa_id": str(empresa_id),
        "sesion_id": str(sesion_id),
        "exp": now() + timedelta(minutes=ACCESO_MINUTOS),
    }
    return encode(payload=payload, key=os.getenv("MY_SECRET_KEY"), algorithm="HS256")


def validar_acceso(token: str) -> dict:
    try:
        return decode(token, key=os.getenv("MY_SECRET_KEY"), algorithms=["HS256"])
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail={"codigo": "token_vencido", "mensaje": "La sesión venció."})
    except Exception:
        raise HTTPException(status_code=401, detail={"codigo": "token_invalido", "mensaje": "Ingresa de nuevo."})


def sha256(valor: str) -> str:
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def iguales(a: str, b: str) -> bool:
    return hmac.compare_digest(a or "", b or "")


def nuevo_secreto() -> str:
    """ 256 bits aleatorios en texto seguro para URL """
    return secrets.token_urlsafe(32)


def valor_cookie_refresh(empresa_id, sesion_id, secreto) -> str:
    # La empresa viaja en la cookie para poder abrir la consulta con RLS; sin el secreto no sirve de nada
    return f"{empresa_id}.{sesion_id}.{secreto}"


def leer_cookie_refresh(valor: str):
    partes = (valor or "").split(".")
    if len(partes) != 3:
        return None
    return partes
