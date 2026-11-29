from Rules.campo import campo


def val_ingresar(params):
    return [
        campo("email", "correo", params["correo"], limite={"min": 6, "max": 120}),
        campo("string", "clave", params["clave"], limite={"min": 1, "max": 200}),
        campo("uuid", "empresa", params.get("empresa_id"), False),
    ]


RULES = {
    "/auth/ingresar": val_ingresar,
}
