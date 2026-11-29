from Rules.campo import campo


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


RULES = {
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
