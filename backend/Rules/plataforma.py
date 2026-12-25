from Rules.campo import campo
from Models.terminal_model import TIPOS_TERMINAL
from Rules.auth import val_credencial


def lista_uuid(nombre, valores):
    reglas = [campo("list", nombre, valores)]
    for posicion, valor in enumerate(valores or [], start=1):
        reglas.append(campo("uuid", f"{nombre} {posicion}", valor))
    return reglas


def campos_usuario(params):
    return [
        campo("string", "nombre", params["nombre"], limite={"min": 3, "max": 80}),
        campo("string", "cargo", params.get("cargo"), False, limite={"min": 2, "max": 60}),
        campo("string", "teléfono", params.get("telefono"), False, limite={"min": 7, "max": 20}),
        campo("bool", "solo lectura", params.get("es_solo_lectura"), False),
    ] + lista_uuid("roles", params["rol_ids"]) + lista_uuid("sedes", params["sede_ids"])


def val_usuario_create(params):
    return [campo("email", "correo", params["correo"], limite={"min": 6, "max": 120})] + campos_usuario(params)


def val_usuario_update(params):
    return [campo("uuid", "usuario", params["usuario_id"])] + campos_usuario(params)


def val_usuario(params):
    return [campo("uuid", "usuario", params["usuario_id"])]


def val_usuario_status(params):
    return val_usuario(params) + [campo("bool", "activo", params["activo"]),
                                  campo("string", "motivo", params.get("motivo"), False, limite={"min": 3, "max": 200})]


def val_motivo_usuario(params):
    return val_usuario(params) + [campo("string", "motivo", params["motivo"], limite={"min": 3, "max": 200})]


def val_rol_create(params):
    return [campo("string", "nombre", params["nombre"], limite={"min": 3, "max": 40}),
            campo("uuid", "rol a copiar", params.get("copiar_de"), False)]


def val_rol_permisos(params):
    if not isinstance(params.get("permisos"), dict):
        params["permisos"] = None
    return [campo("uuid", "rol", params["rol_id"]), campo("string", "permisos", "ok" if params["permisos"] is not None else None)]


def val_rol_rename(params):
    return [campo("uuid", "rol", params["rol_id"]), campo("string", "nombre", params["nombre"], limite={"min": 3, "max": 40})]


def val_sesion_cerrar(params):
    return [campo("uuid", "sesión", params["sesion_id"]),
            campo("string", "motivo", params.get("motivo"), False, limite={"min": 3, "max": 200})]


def val_auditoria(params):
    return [
        campo("date", "desde", params.get("desde"), False),
        campo("date", "hasta", params.get("hasta"), False),
        campo("uuid", "usuario", params.get("usuario_id"), False),
        campo("string", "acción", params.get("accion"), False, limite={"min": 2, "max": 80}),
        campo("string", "entidad", params.get("entidad"), False, limite={"min": 2, "max": 60}),
        campo("uuid", "registro", params.get("entidad_id"), False),
    ]


def val_empresa_update(params):
    return [
        campo("string", "razón social", params["razon_social"], limite={"min": 3, "max": 150}),
        campo("string", "nombre comercial", params["nombre_comercial"], limite={"min": 3, "max": 80}),
    ]


def val_parametro(params):
    return [
        campo("string", "parámetro", params["clave"], limite={"min": 2, "max": 60}),
        campo("date", "vigente desde", params.get("vigente_desde"), False),
    ]


def val_sede_save(params):
    return [
        campo("uuid", "sede", params.get("sede_id"), False),
        campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 60}),
        campo("string", "dirección", params.get("direccion"), False, limite={"min": 3, "max": 120}),
        campo("string", "municipio", params.get("municipio"), False, limite={"min": 2, "max": 60}),
    ]


def val_sede_status(params):
    return [campo("uuid", "sede", params["sede_id"]), campo("bool", "activo", params["activo"])]


def val_caja_save(params):
    return [
        campo("uuid", "sede", params["sede_id"]),
        campo("uuid", "caja", params.get("caja_id"), False),
        campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 40}),
        campo("int", "base de caja", params.get("base_defecto"), False),
    ]


def val_caja_status(params):
    return [campo("uuid", "caja", params["caja_id"]), campo("bool", "activo", params["activo"])]


def val_terminal_create(params):
    return [
        campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 40}),
        campo("opcion", "tipo", params["tipo"], opciones=TIPOS_TERMINAL),
        campo("uuid", "caja", params.get("caja_id"), False),
    ]


def val_terminal(params):
    return [campo("uuid", "terminal", params["terminal_id"])]


def val_terminal_emparejar(params):
    return [campo("string", "código", params["codigo"], limite={"min": 8, "max": 12})]


def val_terminal_verificar(params):
    return val_terminal(params) + [campo("string", "token", params["token"], limite={"min": 20, "max": 100})]


def val_terminal_revocar(params):
    return val_terminal(params) + [campo("string", "motivo", params["motivo"], limite={"min": 3, "max": 200})]


def val_autorizacion(params):
    return [
        campo("string", "permiso", params["permiso"], limite={"min": 3, "max": 60}),
        campo("string", "entidad", params.get("entidad"), False, limite={"min": 2, "max": 60}),
        campo("uuid", "registro", params.get("entidad_id"), False),
        campo("string", "motivo", params["motivo"], limite={"min": 3, "max": 200}),
        campo("email", "correo del supervisor", params["correo"], limite={"min": 6, "max": 120}),
        campo("string", "clave del supervisor", params.get("clave"), not params.get("credencial"), limite={"min": 1, "max": 200}),
        campo("string", "código", params.get("codigo"), False, limite={"min": 6, "max": 8}),
    ] + (val_credencial(params) if params.get("credencial") else [])


RULES = {
    "/usuario/create": val_usuario_create,
    "/usuario/update": val_usuario_update,
    "/usuario/change_status": val_usuario_status,
    "/usuario/desbloquear": val_usuario,
    "/usuario/enviar_enlace": val_usuario,
    "/usuario/restablecer_2fa": val_motivo_usuario,
    "/rol/create": val_rol_create,
    "/rol/update_permisos": val_rol_permisos,
    "/rol/rename": val_rol_rename,
    "/sesion/cerrar": val_sesion_cerrar,
    "/auditoria/list": val_auditoria,
    "/empresa/update": val_empresa_update,
    "/empresa/guardar_parametro": val_parametro,
    "/sede/save": val_sede_save,
    "/sede/change_status": val_sede_status,
    "/sede/save_caja": val_caja_save,
    "/sede/change_status_caja": val_caja_status,
    "/terminal/create": val_terminal_create,
    "/terminal/generar_codigo": val_terminal,
    "/terminal/emparejar": val_terminal_emparejar,
    "/terminal/verificar": val_terminal_verificar,
    "/terminal/revocar": val_terminal_revocar,
    "/autorizacion/crear": val_autorizacion,
    "/autorizacion/llave": lambda p: [campo("email", "correo del supervisor", p["correo"], limite={"min": 6, "max": 120})],
    "/terminal/llave/opciones": val_terminal_emparejar,
    "/terminal/llave/emparejar": lambda p: val_terminal_emparejar(p) + val_credencial(p),
    "/terminal/llave/reto": val_terminal,
    "/terminal/llave/verificar": lambda p: val_terminal(p) + val_credencial(p),
}
