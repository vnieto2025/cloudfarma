from Rules.campo import campo


def val_solicitar(params):
    return [
        campo("string", "NIT", params["nit"], limite={"min": 6, "max": 15}),
        campo("int", "dígito de verificación", params["dv"]),
        campo("string", "razón social", params["razon_social"], limite={"min": 3, "max": 150}),
        campo("string", "nombre comercial", params["nombre_comercial"], limite={"min": 3, "max": 80}),
        campo("string", "nombre del administrador", params["admin_nombre"], limite={"min": 3, "max": 80}),
        campo("email", "correo del administrador", params["admin_correo"], limite={"min": 6, "max": 120}),
        campo("string", "teléfono", params.get("telefono"), False, limite={"min": 7, "max": 20}),
        campo("string", "nombre de la sede", params["sede_nombre"], limite={"min": 2, "max": 60}),
        campo("bool", "aceptación de términos", params["acepta_terminos"]),
    ]


def val_token(params):
    return [campo("string", "enlace", params["token"], limite={"min": 20, "max": 200})]


def val_completar(params):
    return val_token(params) + [campo("string", "clave", params["clave"], limite={"min": 1, "max": 200})]


RULES = {
    "/registro/solicitar": val_solicitar,
    "/registro/verificar": val_token,
    "/registro/completar": val_completar,
}
