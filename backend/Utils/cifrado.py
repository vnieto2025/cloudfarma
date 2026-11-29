"""
Cifrado de secretos guardados en la base (secreto TOTP de cada usuario, F1-01 §3: "cifrado en la aplicación").
La llave sale de CLAVE_CIFRADO o, si no existe, de MY_SECRET_KEY: cambiarla obliga a configurar de nuevo el 2FA.
"""
import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken


def _fernet():
    secreto = os.getenv("CLAVE_CIFRADO") or os.getenv("MY_SECRET_KEY") or ""
    if not secreto:
        raise RuntimeError("Falta CLAVE_CIFRADO o MY_SECRET_KEY para cifrar secretos.")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest()))


def cifrar(texto: str) -> bytes:
    return _fernet().encrypt(texto.encode())


def descifrar(dato) -> str:
    if not dato:
        return ""
    try:
        return _fernet().decrypt(bytes(dato)).decode()
    except InvalidToken:
        return ""
