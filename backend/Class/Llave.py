from Class.Auth import Auth
from Models.usuario_webauthn_model import UsuarioWebauthnModel
from Utils import llaves
from Utils.seguridad import verificar_clave
from Utils.tools import CustomException, clean_text, como_uuid, nuevo_id

MAXIMO = 10


class Llave(Auth):
    """ Llaves de acceso del usuario (F4-01 tarea 7.1): alternativa al código TOTP en el segundo paso y en la autorización del
        supervisor. Se agregan con el TOTP ya activo: si se pierde la llave, el código sigue sirviendo y nadie queda por fuera. """

    def propias(self, usuario_id):
        return self.db.query(UsuarioWebauthnModel).filter(UsuarioWebauthnModel.usuario_id == usuario_id).order_by(UsuarioWebauthnModel.creado_en)

    def list(self):
        return self.tools.output(200, "Llaves de acceso.", [
            {"id": l.id, "nombre": l.nombre, "creado_en": l.creado_en, "ultimo_uso": l.ultimo_uso} for l in self.propias(self.ctx["usuario_id"])])

    # Pide la clave otra vez: una sesión abierta y sola no puede dejar una llave ajena
    def opciones(self, data: dict):
        usuario = self.usuario_en_sesion()
        if not usuario.mfa_activo:
            raise CustomException("Primero activa la verificación en dos pasos con tu aplicación: es el respaldo si pierdes la llave.")
        self.comprobar_clave(usuario, data["clave"])
        existentes = [l.credencial_id for l in self.propias(usuario.id)]
        if len(existentes) >= MAXIMO:
            raise CustomException(f"Puedes tener hasta {MAXIMO} llaves. Quita una que ya no uses.")
        r = llaves.opciones_registro(self.db, usuario.empresa_id, "registrar", str(usuario.correo), usuario.nombre, existentes, usuario_id=usuario.id)
        self.db.commit()
        return self.tools.output(200, "Sigue las instrucciones de tu equipo.", r)

    def registrar(self, data: dict):
        usuario = self.usuario_en_sesion()
        credencial = llaves.verificar_registro(self.db, como_uuid(data["reto_id"]), "registrar", data["credencial"], usuario_id=usuario.id)
        nombre = clean_text(data["nombre"])
        llave = UsuarioWebauthnModel({"id": nuevo_id(), "empresa_id": usuario.empresa_id, "usuario_id": usuario.id, "nombre": nombre,
                                      "credencial_id": credencial.credential_id, "clave_publica": credencial.credential_public_key,
                                      "contador_firma": credencial.sign_count})
        self.db.add(llave)
        self.db.flush()
        self.querys.audit("plataforma.llave.registrar", "usuario", usuario.id, despues={"nombre": nombre}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Llave de acceso registrada.", {"id": llave.id})

    def quitar(self, data: dict):
        usuario = self.usuario_en_sesion()
        self.comprobar_clave(usuario, data["clave"])
        llave = self.propias(usuario.id).filter(UsuarioWebauthnModel.id == como_uuid(data["llave_id"])).first()
        if not llave:
            raise CustomException("La llave no existe.", 404)
        self.db.delete(llave)
        self.querys.audit("plataforma.llave.quitar", "usuario", usuario.id, antes={"nombre": llave.nombre}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Llave de acceso eliminada.")

    # ---------- Segundo paso del ingreso ----------

    def opciones_ingreso(self, data: dict):
        usuario = self.usuario_del_reto(data["reto"])
        ids = [l.credencial_id for l in self.propias(usuario.id)]
        if not usuario.mfa_activo or not ids:
            raise CustomException("No tienes llaves de acceso. Usa el código de tu aplicación.")
        r = llaves.opciones_firma(self.db, usuario.empresa_id, "ingresar", ids, usuario_id=usuario.id)
        self.db.commit()
        return self.tools.output(200, "Usa tu llave de acceso.", r)

    def ingresar_con_llave(self, data: dict, ip=None, agente=None):
        usuario = self.usuario_del_reto(data["reto"])
        if not usuario.mfa_activo:
            raise CustomException("Usa el código de tu aplicación.", 401)
        try:
            self.verificar_llave(usuario, "ingresar", data)
        except CustomException:
            mensaje = self.fallo(usuario, ip)
            self.db.commit()
            raise CustomException(mensaje or llaves.NO_VALIDA, 401)
        usuario.intentos_fallidos = 0
        return self.abrir_sesion(usuario, ip, agente)

    def verificar_llave(self, usuario, uso: str, data: dict):
        verificar_llave_de(self.db, usuario, uso, data)

    def comprobar_clave(self, usuario, clave: str):
        if not verificar_clave(usuario.hash_clave, clave):
            mensaje = self.fallo(usuario, self.ctx.get("ip"))
            self.db.commit()
            raise CustomException(mensaje or "La clave no es correcta.", 401)


def verificar_llave_de(db, usuario, uso: str, data: dict):
    guardada = db.query(UsuarioWebauthnModel).filter(
        UsuarioWebauthnModel.usuario_id == usuario.id, UsuarioWebauthnModel.credencial_id == llaves.id_de(data["credencial"])).with_for_update().first()
    if not guardada:
        raise CustomException(llaves.NO_VALIDA, 401)
    llaves.verificar_firma(db, como_uuid(data["reto_id"]), uso, data["credencial"], guardada, usuario_id=usuario.id)


def borrar_llaves(db, usuario_id) -> int:
    """ Al quitar o restablecer el segundo factor también se van las llaves """
    return db.query(UsuarioWebauthnModel).filter(UsuarioWebauthnModel.usuario_id == usuario_id).delete()
