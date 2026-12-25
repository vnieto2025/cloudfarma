from Rules.campo import campo
from Utils.tools import CustomException


def val_ingresar(params):
    return [
        campo("email", "correo", params["correo"], limite={"min": 6, "max": 120}),
        campo("string", "clave", params["clave"], limite={"min": 1, "max": 200}),
        campo("uuid", "empresa", params.get("empresa_id"), False),
    ]


def val_codigo(params):
    return [
        campo("string", "reto", params["reto"], limite={"min": 10, "max": 2000}),
        campo("string", "código", params["codigo"], limite={"min": 6, "max": 8}),
    ]


def val_reto(params):
    return [campo("string", "reto", params["reto"], limite={"min": 10, "max": 2000})]


def val_activar(params):
    return [campo("string", "código", params["codigo"], limite={"min": 6, "max": 8})]


def val_desactivar(params):
    return [
        campo("string", "clave", params["clave"], limite={"min": 1, "max": 200}),
        campo("string", "código", params["codigo"], limite={"min": 6, "max": 8}),
    ]


def val_token(params):
    return [campo("string", "enlace", params["token"], limite={"min": 20, "max": 300})]


def val_definir(params):
    return val_token(params) + [campo("string", "clave", params["clave"], limite={"min": 1, "max": 200})]


def val_recuperar(params):
    return [campo("email", "correo", params["correo"], limite={"min": 6, "max": 120})]


def val_credencial(params):
    if not isinstance(params["credencial"], dict) or len(str(params["credencial"])) > 20000:
        raise CustomException("La llave de acceso no se pudo leer.")
    return [campo("uuid", "reto", params["reto_id"])]


def val_llave_opciones(params):
    return [campo("string", "clave", params["clave"], limite={"min": 1, "max": 200})]


def val_llave_registrar(params):
    return val_credencial(params) + [campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 60})]


def val_llave_quitar(params):
    return val_llave_opciones(params) + [campo("uuid", "llave", params["llave_id"])]


RULES = {
    "/llave/opciones": val_llave_opciones,
    "/llave/registrar": val_llave_registrar,
    "/llave/quitar": val_llave_quitar,
    "/auth/2fa/llave/opciones": val_reto,
    "/auth/2fa/llave": lambda p: val_reto(p) + val_credencial(p),
    "/auth/rescate": lambda p: val_token(p) + val_llave_opciones(p),
    "/auth/ingresar": val_ingresar,
    "/auth/2fa": val_codigo,
    "/auth/2fa/preparar_ingreso": val_reto,
    "/auth/2fa/activar_ingreso": val_codigo,
    "/auth/2fa/activar": val_activar,
    "/auth/2fa/desactivar": val_desactivar,
    "/auth/enlace": val_token,
    "/auth/definir_clave": val_definir,
    "/auth/recuperar": val_recuperar,
}
