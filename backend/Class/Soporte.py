import re
from datetime import timedelta
from sqlalchemy import text
from Class.Auth import bloqueo_de
from Models.empresa_model import EmpresaModel
from Models.rol_model import RolModel
from Models.sesion_model import SesionModel
from Models.soporte_model import SoporteAuditoriaModel, SoporteSesionModel, SoporteUsuarioModel, EventoErrorModel
from Models.usuario_model import UsuarioModel
from Models.usuario_rol_model import UsuarioRolModel
from Querys.base import Querys
from Utils import correo, monitoreo, totp
from Utils.cifrado import descifrar
from Utils.contexto import sesion_invalida
from Utils.enlaces import enviar_enlace
from Utils.seguridad import HASH_FALSO, crear_acceso_soporte, verificar_clave
from Utils.tools import CustomException, Tools, clean_text, como_uuid, now, nuevo_id

SESION_MINUTOS = 60
INTENTOS = 5
BLOQUEO = timedelta(minutes=15)
NO_VALIDO = "Correo, clave o código incorrectos."


class Soporte:
    """ Consola de soporte de CloudFarma (F4-01 tarea 7.6). No es una sesión de droguería: no ve ventas, clientes ni fórmulas.
        Todo lo que hace queda en soporte_auditoria y, si toca una droguería, también en la auditoría de ella. """

    def __init__(self, db, ctx: dict = None):
        self.db = db
        self.ctx = ctx or {}
        self.tools = Tools()

    def auditar(self, accion: str, empresa_id=None, detalle: dict = None):
        self.db.add(SoporteAuditoriaModel({"id": nuevo_id(), "soporte_usuario_id": self.ctx.get("soporte_id"), "empresa_ref": empresa_id,
                                           "accion": accion, "detalle": detalle, "ip": self.ctx.get("ip")}))

    # ---------- Ingreso: clave y código a la vez ----------

    def ingresar(self, data: dict, ip=None):
        persona = self.db.query(SoporteUsuarioModel).filter(SoporteUsuarioModel.correo == data["correo"].strip().lower(),
                                                            SoporteUsuarioModel.activo.is_(True)).with_for_update().first()
        if not persona:
            verificar_clave(HASH_FALSO, data["clave"])
            raise CustomException(NO_VALIDO, 401)
        self.ctx.update({"soporte_id": persona.id, "ip": ip})
        if persona.bloqueado_hasta and persona.bloqueado_hasta > now():
            verificar_clave(HASH_FALSO, data["clave"])
            raise CustomException(NO_VALIDO, 401)
        if not verificar_clave(persona.hash_clave, data["clave"]) or not self.codigo_valido(persona, data["codigo"]):
            self.fallo(persona, "soporte.ingreso_fallido")
            raise CustomException(NO_VALIDO, 401)
        persona.intentos_fallidos = 0
        sesion = SoporteSesionModel({"id": nuevo_id(), "soporte_usuario_id": persona.id, "ip": ip, "vence_en": now() + timedelta(minutes=SESION_MINUTOS)})
        self.db.add(sesion)
        self.auditar("soporte.ingresar")
        self.db.commit()
        return self.tools.output(200, "Bienvenido.", {"token": crear_acceso_soporte(sesion.id, sesion.vence_en), "nombre": persona.nombre,
                                                      "vence_en": sesion.vence_en})

    @staticmethod
    def codigo_valido(persona, codigo: str) -> bool:
        paso = totp.verificar(descifrar(persona.totp_secreto), codigo, persona.ultimo_paso)
        if paso is not None:
            persona.ultimo_paso = paso
        return paso is not None

    def fallo(self, persona, accion: str):
        persona.intentos_fallidos += 1
        if persona.intentos_fallidos >= INTENTOS:
            persona.intentos_fallidos, persona.bloqueado_hasta = 0, now() + BLOQUEO
        self.auditar(accion)
        self.db.commit()

    # Las acciones que cambian algo de una droguería piden un código nuevo: una pantalla abierta y sola no basta
    def exigir_codigo(self, codigo: str):
        persona = self.db.query(SoporteUsuarioModel).filter(SoporteUsuarioModel.id == self.ctx["soporte_id"]).with_for_update().one()
        if persona.bloqueado_hasta and persona.bloqueado_hasta > now():
            raise CustomException("Demasiados intentos. Espera 15 minutos.", 429)
        if not self.codigo_valido(persona, codigo):
            self.fallo(persona, "soporte.codigo_fallido")
            raise CustomException("El código no es correcto o ya se usó. Espera el siguiente.", 401)
        persona.intentos_fallidos = 0

    def salir(self):
        self.db.query(SoporteSesionModel).filter(SoporteSesionModel.id == self.ctx["sesion_id"]).update({"fin": now()})
        self.auditar("soporte.salir")
        self.db.commit()
        return self.tools.output(200, "Sesión cerrada.")

    # ---------- Droguerías ----------

    def empresas(self):
        filas = [dict(f._mapping) for f in self.db.execute(text("SELECT * FROM soporte_empresas()"))]
        return self.tools.output(200, "Droguerías.", filas)

    def de_empresa(self, empresa_id):
        """ Entra a una sola droguería con RLS: desde aquí la base solo deja ver y cambiar esa """
        empresa_id = como_uuid(empresa_id)
        querys = Querys(self.db, {"empresa_id": empresa_id, "usuario_id": None, "ip": self.ctx.get("ip")}) if empresa_id else None
        empresa = self.db.query(EmpresaModel).filter(EmpresaModel.id == empresa_id).with_for_update().first() if querys else None
        if not empresa:
            raise CustomException("La droguería no existe.", 404)
        return querys, empresa

    def estado(self, data: dict):
        self.exigir_codigo(data["codigo"])
        querys, empresa = self.de_empresa(data["empresa_id"])
        if empresa.estado == data["estado"]:
            raise CustomException("La droguería ya está en ese estado.")
        antes, motivo = empresa.estado, clean_text(data["motivo"])
        empresa.estado = data["estado"]
        if empresa.estado == "cancelada":  # ya no puede ingresar nadie: tampoco quedan sesiones abiertas
            querys.scoped(SesionModel).filter(SesionModel.fin.is_(None)).update({"fin": now(), "motivo_fin": "empresa_cancelada"})
        querys.audit("soporte.empresa.estado", "empresa", empresa.id, antes={"estado": antes}, despues={"estado": empresa.estado},
                     motivo=motivo, sensible=True, commit=False)
        self.auditar("empresa.estado", empresa.id, {"antes": antes, "despues": empresa.estado, "motivo": motivo})
        self.db.commit()
        return self.tools.output(200, "Estado cambiado.")

    # Solo quien administra y tiene 2FA: a los demás se lo restablece el administrador de su droguería
    def administradores(self, data: dict):
        querys, empresa = self.de_empresa(data["empresa_id"])
        personas = self.administran(querys).order_by(UsuarioModel.nombre).all()
        self.auditar("empresa.administradores", empresa.id)
        datos = [{"id": u.id, "nombre": u.nombre, "correo": enmascarar(str(u.correo)), "mfa_activo": u.mfa_activo} for u in personas]
        self.db.commit()
        return self.tools.output(200, "Administradores.", datos)

    @staticmethod
    def administran(querys):
        return querys.scoped(UsuarioModel).filter(UsuarioModel.activo.is_(True), UsuarioModel.id.in_(
            querys.db.query(UsuarioRolModel.usuario_id).join(RolModel, RolModel.id == UsuarioRolModel.rol_id)
            .filter(RolModel.plantilla == "administrador", RolModel.activo.is_(True))))

    # Primera verificación: soporte deja escrito cómo comprobó quién es. La segunda la hace la persona con su correo y su clave
    def rescatar(self, data: dict):
        self.exigir_codigo(data["codigo"])
        querys, empresa = self.de_empresa(data["empresa_id"])
        usuario = self.administran(querys).filter(UsuarioModel.id == como_uuid(data["usuario_id"])).first()
        if not usuario:
            raise CustomException("Esa persona no administra la droguería.", 404)
        if not usuario.mfa_activo:
            raise CustomException("Esa persona no tiene la verificación en dos pasos activa.")
        if bloqueo_de(usuario):
            raise CustomException("Su usuario está bloqueado por intentos fallidos. Primero debe recuperar su clave con «¿Olvidaste tu clave?».")
        motivo, verificacion = clean_text(data["motivo"]), clean_text(data["verificacion"])
        enviar_enlace(self.db, usuario, "rescate_2fa")
        querys.audit("soporte.2fa.rescate_iniciar", "usuario", usuario.id, despues={"soporte": self.ctx["nombre"]}, motivo=motivo,
                     sensible=True, commit=False)
        self.auditar("usuario.rescate_2fa", empresa.id, {"usuario_id": str(usuario.id), "motivo": motivo, "verificacion": verificacion})
        destino = enmascarar(str(usuario.correo))
        self.db.commit()
        return self.tools.output(200, f"Le enviamos el enlace a {destino}. Vence en 30 minutos y pide su clave.")

    # ---------- Salud de la plataforma ----------

    def errores(self, data: dict):
        q = self.db.query(EventoErrorModel)
        if not data.get("resueltos"):
            q = q.filter(EventoErrorModel.resuelto_en.is_(None))
        return self.tools.output(200, "Errores.", [
            {"id": e.id, "origen": e.origen, "ruta": e.ruta, "tipo": e.tipo, "mensaje": e.mensaje, "detalle": e.detalle, "empresa_id": e.empresa_ref,
             "veces": e.veces, "primero_en": e.creado_en, "ultimo_en": e.ultimo_en, "resuelto_en": e.resuelto_en}
            for e in q.order_by(EventoErrorModel.ultimo_en.desc()).limit(100)])

    def resolver(self, data: dict):
        evento = self.db.get(EventoErrorModel, como_uuid(data["error_id"]))
        if not evento:
            raise CustomException("El error no existe.", 404)
        evento.resuelto_en = now()
        self.auditar("error.resolver", evento.empresa_ref, {"tipo": evento.tipo, "ruta": evento.ruta})
        self.db.commit()
        return self.tools.output(200, "Marcado como resuelto. Si vuelve a ocurrir, aparece de nuevo.")

    def salud(self):
        return self.tools.output(200, "Salud de la plataforma.", {
            "cola": monitoreo.cola_atrasada(self.db), "cola_minutos": monitoreo.minutos_cola(), "tiempos": monitoreo.tiempos(),
            "correo": correo.modo()})


def enmascarar(valor: str) -> str:
    """ pa***@dominio.com: alcanza para confirmarlo por teléfono sin entregarlo completo """
    return re.sub(r"^(.{1,2})[^@]*", r"\1***", valor)


def contexto_soporte(db, datos: dict, ip=None) -> dict:
    sesion = db.get(SoporteSesionModel, como_uuid(datos.get("sesion_id")))
    persona = db.get(SoporteUsuarioModel, sesion.soporte_usuario_id) if sesion else None
    if not sesion or sesion.fin or sesion.vence_en < now() or not persona.activo:
        raise sesion_invalida("Tu sesión de soporte venció. Ingresa de nuevo.")
    return {"soporte_id": persona.id, "nombre": persona.nombre, "sesion_id": sesion.id, "ip": ip}
