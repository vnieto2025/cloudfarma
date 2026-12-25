from Models.empresa_model import ESTADOS_EMPRESA
from Rules.campo import campo


def codigo(p):
    return campo("string", "código", p["codigo"], limite={"min": 6, "max": 7})


def val_ingresar(p):
    return [campo("email", "correo", p["correo"], limite={"min": 6, "max": 120}),
            campo("string", "clave", p["clave"], limite={"min": 1, "max": 200}), codigo(p)]


def val_empresa(p):
    return [campo("uuid", "droguería", p["empresa_id"])]


def val_estado(p):
    return val_empresa(p) + [campo("opcion", "estado", p["estado"], opciones=ESTADOS_EMPRESA),
                             campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 300}), codigo(p)]


def val_rescatar(p):
    return val_empresa(p) + [campo("uuid", "usuario", p["usuario_id"]),
                             campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 300}),
                             campo("string", "cómo se verificó la identidad", p["verificacion"], limite={"min": 10, "max": 500}), codigo(p)]


def val_error_interfaz(p):
    return [campo("string", "ruta", p["ruta"], limite={"min": 1, "max": 300}), campo("string", "tipo", p["tipo"], limite={"min": 1, "max": 100}),
            campo("string", "mensaje", p["mensaje"], limite={"min": 1, "max": 1000}),
            campo("string", "detalle", p.get("detalle"), False, limite={"min": 1, "max": 6000})]


RULES = {
    "/soporte/ingresar": val_ingresar,
    "/soporte/empresa/estado": val_estado,
    "/soporte/empresa/administradores": val_empresa,
    "/soporte/rescatar_2fa": val_rescatar,
    "/soporte/error/resolver": lambda p: [campo("uuid", "error", p["error_id"])],
    "/errores/interfaz": val_error_interfaz,
}
