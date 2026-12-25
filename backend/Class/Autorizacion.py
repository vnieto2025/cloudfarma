from datetime import timedelta
from Utils.tools import Tools, CustomException, clean_text, como_uuid, now, nuevo_id
from Utils.seguridad import verificar_clave, nuevo_secreto, sha256, HASH_FALSO
from Utils.contexto import permisos_de_usuario
from Utils.cifrado import descifrar
from Utils import llaves, totp
from Querys.base import Querys
from Models.usuario_model import UsuarioModel
from Models.usuario_sede_model import UsuarioSedeModel
from Models.permiso_model import PermisoModel
from Models.autorizacion_supervisor_model import AutorizacionSupervisorModel
from Models.auditoria_model import AuditoriaModel
from Models.usuario_webauthn_model import UsuarioWebauthnModel
from Class.Auth import bloqueo_de
from Class.Llave import verificar_llave_de

VIGENCIA = timedelta(minutes=2)
FALLOS_ALERTA = 5
VENTANA_FALLOS = timedelta(minutes=10)
NO_AUTORIZADO = "El supervisor no pudo autorizar: revisa correo, clave y código."


class Autorizacion:
    """ Autorización del supervisor (F1-02 §5). Da un token de un solo uso, ligado al permiso y a la entidad,
        que vence en 2 minutos. La interfaz repite la acción con el encabezado X-Autorizacion.
        El supervisor se identifica con clave (y código si tiene 2FA) o con su llave de acceso (F4-01 tarea 7.1): la llave exige
        huella, rostro o PIN, así que reemplaza a la clave y al código. """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def supervisor_de(self, correo: str):
        return self.querys.scoped(UsuarioModel).filter(UsuarioModel.correo == correo.strip().lower(), UsuarioModel.activo.is_(True)).first()

    def opciones_llave(self, data: dict):
        supervisor = self.supervisor_de(data["correo"])
        ids = [l.credencial_id for l in self.db.query(UsuarioWebauthnModel).filter(UsuarioWebauthnModel.usuario_id == supervisor.id)] if supervisor else []
        if not ids:
            raise CustomException("Ese supervisor no tiene llave de acceso. Usa su clave.")
        r = llaves.opciones_firma(self.db, self.ctx["empresa_id"], "supervisor", ids, usuario_id=supervisor.id)
        self.db.commit()
        return self.tools.output(200, "El supervisor usa su llave de acceso.", r)

    def crear(self, data: dict):
        permiso = self.db.get(PermisoModel, data["permiso"])
        if not permiso or not permiso.supervisable:
            raise CustomException("Esa acción no se autoriza con supervisor.")
        if self.ctx["permisos"].get(permiso.codigo) != "con_supervisor":
            raise CustomException("No necesitas autorización para esta acción, o tu rol no puede pedirla.")
        motivo = clean_text(data["motivo"])
        if not motivo or len(motivo) < 3:
            raise CustomException("Escribe el motivo.")

        supervisor = self.supervisor_de(data["correo"])
        problema = self.problema(supervisor, data, permiso.codigo)
        if problema:
            self.fallida(permiso.codigo, motivo, problema)
            raise CustomException(problema if problema != "credenciales" else NO_AUTORIZADO, 403)

        secreto = nuevo_secreto()
        autorizacion = AutorizacionSupervisorModel({
            "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "permiso": permiso.codigo,
            "solicitante_id": self.ctx["usuario_id"], "supervisor_id": supervisor.id, "terminal_id": self.ctx.get("terminal_id"),
            "entidad": clean_text(data.get("entidad")), "entidad_id": como_uuid(data.get("entidad_id")), "motivo": motivo,
            "token_hash": sha256(secreto), "vence_en": now() + VIGENCIA})
        self.db.add(autorizacion)
        self.db.flush()
        self.querys.audit("plataforma.autorizacion.crear", "autorizacion_supervisor", autorizacion.id, motivo=motivo,
                          despues={"permiso": permiso.codigo, "supervisor": supervisor.nombre, "entidad": autorizacion.entidad,
                                   "entidad_id": str(autorizacion.entidad_id) if autorizacion.entidad_id else None},
                          autorizacion_id=autorizacion.id, commit=False)
        self.db.commit()
        return self.tools.output(201, f"Autorizado por {supervisor.nombre}.", {
            "autorizacion": f"{autorizacion.id}.{secreto}", "supervisor": supervisor.nombre, "vence_en": autorizacion.vence_en})

    def problema(self, supervisor, data: dict, permiso: str):
        con_llave = bool(data.get("credencial"))
        if not supervisor:
            verificar_clave(HASH_FALSO, data.get("clave") or "")
            return "credenciales"
        if supervisor.id == self.ctx["usuario_id"]:
            return "Nadie puede autorizarse a sí mismo: pide a otro supervisor."
        if bloqueo_de(supervisor):
            return "El usuario del supervisor está bloqueado."
        if con_llave:
            try:
                verificar_llave_de(self.db, supervisor, "supervisor", data)
            except CustomException:
                return "credenciales"
        elif not verificar_clave(supervisor.hash_clave, data.get("clave") or ""):
            return "credenciales"
        if supervisor.mfa_activo and not con_llave:
            paso = totp.verificar(descifrar(supervisor.mfa_totp_secreto), data.get("codigo"), supervisor.mfa_ultimo_paso)
            if paso is None:
                return "credenciales"
            supervisor.mfa_ultimo_paso = paso
        if permisos_de_usuario(self.db, supervisor.id).get(permiso) != "directo":
            return f"{supervisor.nombre} no tiene permiso para autorizar esta acción."
        sedes_solicitante = {s for (s,) in self.db.query(UsuarioSedeModel.sede_id).filter(UsuarioSedeModel.usuario_id == self.ctx["usuario_id"])}
        sedes_supervisor = {s for (s,) in self.db.query(UsuarioSedeModel.sede_id).filter(UsuarioSedeModel.usuario_id == supervisor.id)}
        if not sedes_solicitante & sedes_supervisor:
            return f"{supervisor.nombre} no pertenece a tu sede."
        return None

    # Cada intento fallido queda en la auditoría; 5 en 10 minutos dejan una alerta para el administrador
    def fallida(self, permiso: str, motivo: str, problema: str):
        self.querys.audit("plataforma.autorizacion.fallida", "usuario", self.ctx["usuario_id"], motivo=motivo,
                          despues={"permiso": permiso, "causa": problema}, commit=False)
        self.db.flush()
        recientes = self.db.query(AuditoriaModel).filter(
            AuditoriaModel.accion == "plataforma.autorizacion.fallida", AuditoriaModel.usuario_id == self.ctx["usuario_id"],
            AuditoriaModel.creado_en >= now() - VENTANA_FALLOS).count()
        if recientes == FALLOS_ALERTA:
            # El módulo de alertas (doc 13) la mostrará al administrador; mientras tanto queda marcada en la auditoría
            self.querys.audit("plataforma.alerta.autorizaciones_fallidas", "usuario", self.ctx["usuario_id"],
                              motivo=f"{FALLOS_ALERTA} intentos fallidos de autorización en 10 minutos", sensible=True, commit=False)
        self.db.commit()
