"""
Llaves de acceso (WebAuthn, F4-01 tarea 7.1): huella, rostro o PIN del equipo, o una llave USB.

- El sitio (RP ID) y el origen salen de PUBLIC_URL: una llave registrada en app.cloudfarma.co no sirve en otra dirección.
  WebAuthn no funciona sobre una IP: solo con dominio (o localhost).
- Cada reto queda en reto_webauthn, vence en 5 minutos y se usa una sola vez: una firma copiada no se puede repetir.
- La verificación criptográfica la hace la librería webauthn; aquí solo se arma y se guarda.
"""
import ipaddress
import json
import os
from datetime import timedelta
from urllib.parse import urlparse
import webauthn
from webauthn.helpers.structs import (
    AuthenticatorAttachment, AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor, ResidentKeyRequirement, UserVerificationRequirement,
)
from Models.reto_webauthn_model import RetoWebauthnModel
from Utils.tools import CustomException, now, nuevo_id

VIGENCIA = timedelta(minutes=5)
NO_VALIDA = "La llave de acceso no se pudo verificar. Intenta de nuevo."


def origen() -> str:
    return os.getenv("PUBLIC_URL", "http://localhost:5174").rstrip("/")


def sitio() -> str:
    return urlparse(origen()).hostname or "localhost"


def _exigir_dominio():
    try:
        ipaddress.ip_address(sitio())
    except ValueError:
        return
    raise CustomException("Las llaves de acceso solo funcionan con un dominio, no con una dirección IP. Usa el código de tu aplicación.")


def _guardar_reto(db, empresa_id, uso, desafio, usuario_id=None, terminal_id=None):
    _exigir_dominio()
    # Los vencidos ya no sirven: se limpian al crear otro
    db.query(RetoWebauthnModel).filter(RetoWebauthnModel.empresa_id == empresa_id, RetoWebauthnModel.vence_en < now()).delete()
    reto = RetoWebauthnModel({"id": nuevo_id(), "empresa_id": empresa_id, "usuario_id": usuario_id, "terminal_id": terminal_id,
                              "uso": uso, "desafio": desafio, "vence_en": now() + VIGENCIA})
    db.add(reto)
    db.flush()
    return str(reto.id)


def _tomar_reto(db, reto_id, uso, usuario_id=None, terminal_id=None) -> bytes:
    """ Gasta el reto (bloqueando la fila). Debe ser del mismo uso y del mismo usuario o terminal """
    reto = db.query(RetoWebauthnModel).filter(RetoWebauthnModel.id == reto_id).with_for_update().first()
    if (not reto or reto.usado_en or reto.vence_en < now() or reto.uso != uso or reto.usuario_id != usuario_id
            or reto.terminal_id != terminal_id):
        raise CustomException("El intento venció. Vuelve a empezar.", 401)
    reto.usado_en = now()
    db.flush()
    return bytes(reto.desafio)


def opciones_registro(db, empresa_id, uso, nombre: str, visible: str, existentes=(), del_equipo=False, usuario_id=None, terminal_id=None) -> dict:
    opciones = webauthn.generate_registration_options(
        rp_id=sitio(), rp_name="CloudFarma", user_id=(usuario_id or terminal_id).bytes, user_name=nombre, user_display_name=visible,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=bytes(c)) for c in existentes],
        authenticator_selection=AuthenticatorSelectionCriteria(
            authenticator_attachment=AuthenticatorAttachment.PLATFORM if del_equipo else None,
            resident_key=ResidentKeyRequirement.DISCOURAGED,
            user_verification=UserVerificationRequirement.REQUIRED),
    )
    return {"reto_id": _guardar_reto(db, empresa_id, uso, opciones.challenge, usuario_id, terminal_id),
            "opciones": json.loads(webauthn.options_to_json(opciones))}


def verificar_registro(db, reto_id, uso, credencial: dict, usuario_id=None, terminal_id=None):
    """ Devuelve la credencial verificada: credential_id, credential_public_key y sign_count """
    desafio = _tomar_reto(db, reto_id, uso, usuario_id, terminal_id)
    try:
        return webauthn.verify_registration_response(credential=credencial, expected_challenge=desafio, expected_rp_id=sitio(),
                                                     expected_origin=origen(), require_user_verification=True)
    except Exception:
        raise CustomException(NO_VALIDA, 401)


def opciones_firma(db, empresa_id, uso, credenciales, usuario_id=None, terminal_id=None) -> dict:
    opciones = webauthn.generate_authentication_options(
        rp_id=sitio(), allow_credentials=[PublicKeyCredentialDescriptor(id=bytes(c)) for c in credenciales],
        user_verification=UserVerificationRequirement.REQUIRED)
    return {"reto_id": _guardar_reto(db, empresa_id, uso, opciones.challenge, usuario_id, terminal_id),
            "opciones": json.loads(webauthn.options_to_json(opciones))}


def id_de(credencial) -> bytes:
    try:
        return webauthn.base64url_to_bytes(str(credencial["id"]))
    except Exception:
        raise CustomException(NO_VALIDA, 401)


def verificar_firma(db, reto_id, uso, credencial: dict, guardada, usuario_id=None, terminal_id=None):
    """ guardada: fila con clave_publica y contador_firma. Un contador que retrocede (llave clonada) se rechaza en la librería """
    desafio = _tomar_reto(db, reto_id, uso, usuario_id, terminal_id)
    try:
        r = webauthn.verify_authentication_response(
            credential=credencial, expected_challenge=desafio, expected_rp_id=sitio(), expected_origin=origen(),
            credential_public_key=bytes(guardada.clave_publica), credential_current_sign_count=guardada.contador_firma or 0,
            require_user_verification=True)
    except Exception:
        raise CustomException(NO_VALIDA, 401)
    guardada.contador_firma = r.new_sign_count
    guardada.ultimo_uso = now()
