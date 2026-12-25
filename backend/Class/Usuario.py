from Utils.tools import Tools, CustomException, clean_text, como_uuid, now, nuevo_id
from Utils.seguridad import hash_clave, nuevo_secreto
from Utils.enlaces import enviar_enlace
from Utils import correo as correos
from Querys.plataforma import PlataformaQuerys
from Models.usuario_model import UsuarioModel
from Models.sede_model import SedeModel
from Class.Llave import borrar_llaves


class Usuario:
    """ Usuarios de la empresa (F1-02 §3 y §4): el administrador los crea y cada uno define su clave con un enlace """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = PlataformaQuerys(db, ctx)

    def list(self, data: dict):
        usuarios = self.querys.scoped(UsuarioModel).order_by(UsuarioModel.activo.desc(), UsuarioModel.nombre).all()
        ids = [u.id for u in usuarios]
        roles, sedes = self.querys.roles_de(ids), self.querys.sedes_de(ids)
        accesos = self.querys.ultimos_accesos()
        total_sedes = self.querys.scoped(SedeModel).filter(SedeModel.activo.is_(True)).count()
        from Utils.contexto import permisos_de_usuario
        result = []
        for usuario in usuarios:
            permisos = permisos_de_usuario(self.db, usuario.id)
            sedes_usuario = sedes.get(usuario.id, [])
            result.append({
                "id": usuario.id,
                "nombre": usuario.nombre,
                "cargo": usuario.cargo,
                "correo": str(usuario.correo),
                "telefono": usuario.telefono,
                "roles": [{"id": r.id, "nombre": r.nombre, "plantilla": r.plantilla} for r in roles.get(usuario.id, [])],
                "sedes": [{"id": s.id, "nombre": s.nombre} for s in sedes_usuario],
                "todas_las_sedes": total_sedes > 0 and len([s for s in sedes_usuario if s.activo]) >= total_sedes,
                "ve_costos": bool(permisos.get("ver.costos") or permisos.get("ver.utilidad")),
                "solo_lectura": usuario.es_solo_lectura,
                "mfa_activo": usuario.mfa_activo,
                "ultimo_acceso": accesos.get(usuario.id),
                "estado": self.estado(usuario),
            })
        return self.tools.output(200, "Usuarios de la droguería.", result)

    @staticmethod
    def estado(usuario) -> str:
        if not usuario.activo:
            return "inactivo"
        if usuario.intentos_fallidos >= 10 or (usuario.bloqueado_hasta and usuario.bloqueado_hasta > now()):
            return "bloqueado"
        if usuario.debe_cambiar_clave:
            return "pendiente"
        return "activo"

    def create(self, data: dict):
        fields = self.clean_data(data)
        correo = data["correo"].strip().lower()
        if self.querys.correo_existe(correo):
            raise CustomException("Ya hay un usuario con ese correo en la droguería.")
        usuario = UsuarioModel({**fields, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "correo": correo,
                                # Sin clave usable: el dueño la define con el enlace (no hay claves de fábrica)
                                "hash_clave": hash_clave(nuevo_secreto()), "debe_cambiar_clave": True})
        self.db.add(usuario)
        self.db.flush()
        self.querys.asignar(usuario.id, fields["_roles"], fields["_sedes"])
        self.querys.audit("plataforma.usuario.crear", "usuario", usuario.id,
                          despues={"nombre": usuario.nombre, "correo": correo, "roles": [str(r) for r in fields["_roles"]]}, commit=False)
        url = enviar_enlace(self.db, usuario, "definir_clave")
        self.db.commit()
        # En desarrollo no hay correo real: el enlace se devuelve para poder probarlo
        return self.tools.output(201, f"Usuario creado. Le enviamos a {correo} el enlace para definir su clave.",
                                 {"id": usuario.id, **({"enlace": url} if correos.muestra_enlaces() else {})})

    def update(self, data: dict):
        usuario = self.querys.get_own(UsuarioModel, data["usuario_id"], "usuario", lock=True)
        fields = self.clean_data(data)
        antes = {"nombre": usuario.nombre, "cargo": usuario.cargo, "telefono": usuario.telefono,
                 "solo_lectura": usuario.es_solo_lectura,
                 "roles": sorted(str(r.id) for r in self.querys.roles_de([usuario.id]).get(usuario.id, [])),
                 "sedes": sorted(str(s.id) for s in self.querys.sedes_de([usuario.id]).get(usuario.id, []))}
        for key in ("nombre", "cargo", "telefono", "es_solo_lectura"):
            setattr(usuario, key, fields[key])
        self.querys.asignar(usuario.id, fields["_roles"], fields["_sedes"])
        if usuario.activo and self.querys.administradores_activos() == 0:
            raise CustomException("La droguería se quedaría sin nadie que administre usuarios. Deja al menos un administrador.")
        despues = {"nombre": usuario.nombre, "cargo": usuario.cargo, "telefono": usuario.telefono, "solo_lectura": usuario.es_solo_lectura,
                   "roles": sorted(str(r) for r in fields["_roles"]), "sedes": sorted(str(s) for s in fields["_sedes"])}
        self.querys.audit("plataforma.usuario.editar", "usuario", usuario.id, antes=antes, despues=despues, commit=False)
        self.db.commit()
        return self.tools.output(200, "Usuario actualizado.")

    # Inactivar cierra sus sesiones al instante; nunca se borra (RG-03)
    def change_status(self, data: dict):
        usuario = self.querys.get_own(UsuarioModel, data["usuario_id"], "usuario", lock=True)
        activo = data["activo"] is True
        if not activo:
            if usuario.id == self.ctx["usuario_id"]:
                raise CustomException("No puedes inactivar tu propio usuario.")
            if self.querys.administradores_activos(excluir_usuario=usuario.id) == 0:
                raise CustomException("Es el único administrador activo. Asigna otro antes de inactivarlo.")
            self.querys.cerrar_sesiones(usuario_id=usuario.id, motivo="usuario_inactivo", ahora=now())
        usuario.activo = activo
        self.querys.audit("plataforma.usuario.activar" if activo else "plataforma.usuario.inactivar", "usuario", usuario.id,
                          motivo=clean_text(data.get("motivo")), commit=False)
        self.db.commit()
        return self.tools.output(200, "Usuario activado." if activo else "Usuario inactivado. Sus sesiones se cerraron.")

    def desbloquear(self, data: dict):
        usuario = self.querys.get_own(UsuarioModel, data["usuario_id"], "usuario", lock=True)
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        self.querys.audit("plataforma.usuario.desbloquear", "usuario", usuario.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Usuario desbloqueado.")

    # Enlace para definir la clave (si aún no la tiene) o para cambiarla
    def enviar_enlace(self, data: dict):
        usuario = self.querys.get_own(UsuarioModel, data["usuario_id"], "usuario")
        if not usuario.activo:
            raise CustomException("El usuario está inactivo.")
        tipo = "definir_clave" if usuario.debe_cambiar_clave else "recuperar"
        url = enviar_enlace(self.db, usuario, tipo)
        self.querys.audit("plataforma.usuario.enviar_enlace", "usuario", usuario.id, despues={"tipo": tipo}, commit=False)
        self.db.commit()
        return self.tools.output(200, f"Enlace enviado a {usuario.correo}.", {**({"enlace": url} if correos.muestra_enlaces() else {})})

    # Si perdió el celular: quita el 2FA y cierra sus sesiones; al entrar lo vuelve a configurar
    def restablecer_2fa(self, data: dict):
        usuario = self.querys.get_own(UsuarioModel, data["usuario_id"], "usuario", lock=True)
        if usuario.id == self.ctx["usuario_id"]:
            raise CustomException("Otro administrador debe restablecer tu verificación en dos pasos.")
        usuario.mfa_activo = False
        usuario.mfa_totp_secreto = None
        usuario.mfa_ultimo_paso = None
        borrar_llaves(self.db, usuario.id)
        self.querys.cerrar_sesiones(usuario_id=usuario.id, motivo="restablecer_2fa", ahora=now())
        self.querys.audit("plataforma.2fa.restablecer", "usuario", usuario.id, motivo=clean_text(data["motivo"]), commit=False)
        self.db.commit()
        return self.tools.output(200, "Verificación en dos pasos restablecida. La configurará al ingresar.")

    def clean_data(self, data: dict):
        rol_ids = [como_uuid(r) for r in data.get("rol_ids") or []]
        sede_ids = [como_uuid(s) for s in data.get("sede_ids") or []]
        roles = self.querys.roles_por_id([r for r in rol_ids if r])
        sedes = self.querys.sedes_por_id([s for s in sede_ids if s])
        if not roles or len(roles) != len(set(rol_ids)):
            raise CustomException("Elige al menos un rol válido.")
        if not sedes or len(sedes) != len(set(sede_ids)):
            raise CustomException("Elige al menos una sede válida.")
        # El contador entra como usuario de consulta: no cuenta en el cupo del plan (F1-02 §4.2)
        solo_lectura = data.get("es_solo_lectura") is True or all(r.plantilla == "contador" for r in roles)
        return {
            "nombre": clean_text(data["nombre"]),
            "cargo": clean_text(data.get("cargo")),
            "telefono": clean_text(data.get("telefono")),
            "es_solo_lectura": solo_lectura,
            "_roles": [r.id for r in roles],
            "_sedes": [s.id for s in sedes],
        }
