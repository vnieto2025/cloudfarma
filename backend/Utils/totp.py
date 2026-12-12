"""
Códigos de un solo uso por tiempo (TOTP, RFC 6238) para la verificación en dos pasos (F1-02 §3).
Compatibles con Google Authenticator, Microsoft Authenticator, Authy y similares: 6 dígitos cada 30 segundos.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PASO = 30
DIGITOS = 6
# Se acepta el código anterior y el siguiente: el reloj del celular puede ir unos segundos corrido
TOLERANCIA = 1


def nuevo_secreto() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def uri(secreto: str, cuenta: str, emisor: str) -> str:
    """ Lo que lee la aplicación del celular al escanear el QR """
    etiqueta = quote(f"{emisor}:{cuenta}", safe=":@")
    return f"otpauth://totp/{etiqueta}?secret={secreto}&issuer={quote(emisor)}&digits={DIGITOS}&period={PASO}"


def codigo(secreto: str, paso: int) -> str:
    llave = base64.b32decode(secreto + "=" * (-len(secreto) % 8))
    resumen = hmac.new(llave, struct.pack(">Q", paso), hashlib.sha1).digest()
    desfase = resumen[-1] & 0x0F
    numero = struct.unpack(">I", resumen[desfase:desfase + 4])[0] & 0x7FFFFFFF
    return str(numero % 10 ** DIGITOS).zfill(DIGITOS)


def paso_actual(momento: float = None) -> int:
    return int((momento if momento is not None else time.time()) // PASO)


def verificar(secreto: str, valor: str, ultimo_paso: int = None, momento: float = None):
    """ Devuelve el paso del código si es válido, o None. Un código ya usado (paso <= ultimo_paso) no
        vuelve a servir: quien lo vea por encima del hombro no puede reutilizarlo. """
    valor = "".join(c for c in str(valor or "") if c.isdigit())
    if len(valor) != DIGITOS:
        return None
    actual = paso_actual(momento)
    for paso in range(actual - TOLERANCIA, actual + TOLERANCIA + 1):
        if ultimo_paso is not None and paso <= ultimo_paso:
            continue
        if hmac.compare_digest(codigo(secreto, paso), valor):
            return paso
    return None


def exigir_codigo(db, usuario_id, codigo, para: str):
    """ Verificación en dos pasos en el momento de una acción delicada (F2-00 §9, RN-TUR-06): el usuario debe tener el
        doble factor activo y el código no puede reutilizarse. `para` completa el mensaje: "Active … para {para}." """
    from Models.usuario_model import UsuarioModel
    from Utils.cifrado import descifrar
    from Utils.tools import CustomException
    usuario = db.query(UsuarioModel).filter(UsuarioModel.id == usuario_id).with_for_update().one()
    if not usuario.mfa_activo:
        raise CustomException(f"Active la verificación en dos pasos en Mi cuenta para {para}.", 409, {"codigo": "sin_2fa"})
    paso = verificar(descifrar(usuario.mfa_totp_secreto), codigo, usuario.mfa_ultimo_paso)
    if paso is None:
        raise CustomException("El código de verificación no es correcto o ya se usó. Espere el siguiente.", 401, {"codigo": "codigo_2fa"})
    usuario.mfa_ultimo_paso = paso
