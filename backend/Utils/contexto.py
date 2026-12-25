"""
Contexto de cada petición autenticada (F1-02 §1 y §4.3).

Se recalcula en cada petición a partir del token: si al usuario le quitan un permiso, lo inactivan
o le cierran la sesión, el cambio aplica en la siguiente petición.
"""
from fastapi import HTTPException
from Config.db import SessionLocal
from Models.usuario_model import UsuarioModel
from Models.empresa_model import EmpresaModel
from Models.sesion_model import SesionModel
from Models.rol_model import RolModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.rol_permiso_model import RolPermisoModel
from Models.usuario_sede_model import UsuarioSedeModel
from Models.sede_model import SedeModel
from Models.terminal_model import TerminalModel
from Utils.tools import como_uuid, now
from Utils.parametros import parametro
from datetime import timedelta

# Respuesta para la interfaz cuando la acción pide autorización del supervisor (F1-02 §4.3)
REQUIERE_SUPERVISOR = "REQUIERE_SUPERVISOR"
TERMINAL_HORAS = 12


def exigir_terminal(ctx: dict):
    """ Operaciones de caja (abrir turno, vender, cobrar): sesión con terminal verificada (RN-PLA-02) """
    if not ctx.get("terminal_verificada"):
        raise prohibido("terminal_no_verificada", "Esta operación solo se hace desde una terminal autorizada.")


def sesion_invalida(mensaje="La sesión ya no es válida. Ingresa de nuevo."):
    return HTTPException(status_code=401, detail={"codigo": "sesion_invalida", "mensaje": mensaje})


def prohibido(codigo: str, mensaje: str, **extra):
    return HTTPException(status_code=403, detail={"codigo": codigo, "mensaje": mensaje, **extra})


def fijar_empresa(db, empresa_id, usuario_id=None):
    """ Deja la empresa (y el usuario) en la sesión de base de datos: cada transacción hace el SET LOCAL (RN-PLA-01) """
    db.info["empresa_id"] = str(empresa_id)
    if usuario_id:
        db.info["usuario_id"] = str(usuario_id)
    # Si ya había una transacción abierta, se cierra para que la próxima arranque con el contexto
    if db.in_transaction():
        db.rollback()


def permisos_de_usuario(db, usuario_id) -> dict:
    """ Permisos efectivos {codigo: modo}. Si un rol lo da directo y otro con supervisor, gana directo """
    filas = db.query(RolPermisoModel.permiso, RolPermisoModel.modo).join(
        RolModel, RolModel.id == RolPermisoModel.rol_id
    ).join(
        UsuarioRolModel, UsuarioRolModel.rol_id == RolModel.id
    ).filter(UsuarioRolModel.usuario_id == usuario_id, RolModel.activo.is_(True)).all()
    permisos = {}
    for codigo, modo in filas:
        if permisos.get(codigo) != "directo":
            permisos[codigo] = modo
    return permisos


def terminal_de(db, sesion):
    """ RN-PLA-02: la caja exige terminal activa verificada en las últimas 12 horas. Devuelve (verificada, datos) """
    terminal = db.get(TerminalModel, sesion.terminal_id) if sesion and sesion.terminal_id else None
    verificada = bool(terminal and terminal.estado == "activa" and sesion.terminal_verificada_en
                      and sesion.terminal_verificada_en > now() - timedelta(hours=TERMINAL_HORAS))
    return verificada, ({"id": terminal.id, "nombre": terminal.nombre, "caja_id": terminal.caja_id, "tipo": terminal.tipo} if verificada else None)


# Módulos que la empresa activa (F4-01 tarea 3.7): apagados, sus permisos no cuentan (ni menú, ni API, ni alertas)
MODULOS_OPCIONALES = {"temperatura": "temperatura_activa"}


def modulos_de(db, empresa_id) -> dict:
    return {modulo: bool((parametro(db, empresa_id, clave) or {}).get("valor")) for modulo, clave in MODULOS_OPCIONALES.items()}


def datos_de_usuario(db, usuario, sesion=None) -> dict:
    """ Lo que la interfaz necesita para armar el menú y los botones (GET /yo, ingresar y renovar la sesión) """
    empresa = db.get(EmpresaModel, usuario.empresa_id)
    roles = db.query(RolModel).join(UsuarioRolModel, UsuarioRolModel.rol_id == RolModel.id).filter(
        UsuarioRolModel.usuario_id == usuario.id).order_by(RolModel.nombre).all()
    permisos = permisos_de_usuario(db, usuario.id)
    modulos = modulos_de(db, usuario.empresa_id)
    permisos = {c: m for c, m in permisos.items() if modulos.get(c.split(".")[0], True)}
    sedes = db.query(SedeModel).join(UsuarioSedeModel, UsuarioSedeModel.sede_id == SedeModel.id).filter(
        UsuarioSedeModel.usuario_id == usuario.id, SedeModel.activo.is_(True)).order_by(SedeModel.nombre).all()
    verificada, terminal = terminal_de(db, sesion)
    return {
        "usuario_id": usuario.id,
        "empresa_id": usuario.empresa_id,
        "sesion_id": sesion.id if sesion else None,
        "terminal_id": sesion.terminal_id if sesion else None,
        "nombre": usuario.nombre,
        "correo": str(usuario.correo),
        "solo_lectura": usuario.es_solo_lectura,
        "mfa_activo": usuario.mfa_activo,
        "roles": [{"id": rol.id, "nombre": rol.nombre, "plantilla": rol.plantilla} for rol in roles],
        "permisos": permisos,
        "empresa": {
            "id": empresa.id,
            "nombre": empresa.nombre_comercial,
            "nit": empresa.nit,
            "estado": empresa.estado,
            "plan": empresa.plan,
            "logo_url": empresa.logo_url,
            "modulos": modulos,
        },
        "sedes": [{"id": sede.id, "nombre": sede.nombre} for sede in sedes],
        # También al renovar la sesión (recargar la página): la interfaz sabe que sigue en una terminal verificada
        "terminal_verificada": verificada,
        "terminal": terminal,
    }


def cargar_contexto(token_data: dict, ip: str = None, agente: str = None) -> dict:
    empresa_id = como_uuid(token_data.get("empresa_id"))
    usuario_id = como_uuid(token_data.get("usuario_id"))
    sesion_id = como_uuid(token_data.get("sesion_id"))
    if not (empresa_id and usuario_id and sesion_id):
        raise sesion_invalida()

    db = SessionLocal()
    try:
        fijar_empresa(db, empresa_id, usuario_id)
        sesion = db.get(SesionModel, sesion_id)
        # Una sesión cerrada (salir, cierre remoto, refresh reutilizado) deja de servir al instante
        if not sesion or sesion.fin is not None or sesion.usuario_id != usuario_id:
            raise sesion_invalida()
        usuario = db.get(UsuarioModel, usuario_id)
        if not usuario or not usuario.activo:
            raise sesion_invalida()
        ctx = datos_de_usuario(db, usuario, sesion)
        if ctx["empresa"]["estado"] == "cancelada":
            raise sesion_invalida("La cuenta de la empresa está cancelada.")
        ctx.update({"ip": ip, "agente": agente})
        return ctx
    finally:
        db.close()


def exigir(ctx: dict, permisos: list = None, autorizado: bool = False):
    """ Basta con uno de los permisos. Si solo se tiene con supervisor y no viene la autorización,
        responde REQUIERE_SUPERVISOR para que la interfaz abra la ventana (F1-02 §5) """
    if not permisos:
        return None
    modos = [ctx["permisos"].get(p) for p in permisos]
    if "directo" in modos:
        return "directo"
    if "con_supervisor" in modos:
        if autorizado:
            return "con_supervisor"
        permiso = permisos[modos.index("con_supervisor")]
        raise prohibido(REQUIERE_SUPERVISOR, "Esta acción necesita la autorización de un supervisor.", permiso=permiso)
    raise prohibido("sin_permiso", "No tienes permiso para esto.")
