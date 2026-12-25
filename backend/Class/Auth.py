import os
from datetime import timedelta
import segno
from Utils.tools import Tools, CustomException, now, como_uuid
from Utils.contexto import datos_de_usuario, sesion_invalida
from Utils.seguridad import (
    verificar_clave, hash_clave, problema_clave, crear_acceso, crear_reto, validar_reto, nuevo_secreto, sha256, iguales,
    HASH_FALSO, COOKIE_REFRESH, REFRESH_HORAS, valor_cookie_refresh, leer_cookie_refresh, leer_token_compuesto,
)
from Utils import totp
from Utils.cifrado import cifrar, descifrar
from Utils.enlaces import enviar_enlace
from Utils.parametros import parametro
from Querys.auth import AuthQuerys
from Models.sesion_model import SesionModel
from Models.enlace_acceso_model import EnlaceAccesoModel
from Models.empresa_model import EmpresaModel
from Models.rol_model import RolModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.usuario_webauthn_model import UsuarioWebauthnModel

BLOQUEO_INTENTOS = 5
BLOQUEO_MINUTOS = 15
BLOQUEO_ADMINISTRADOR = 10
EN_PRODUCCION = os.getenv("APP_ENV", "production") == "production"
CREDENCIALES_MALAS = "Correo o clave incorrectos."
EMISOR_TOTP = "CloudFarma"


def bloqueo_de(usuario):
    """ Texto del bloqueo vigente, o None """
    if usuario.intentos_fallidos >= BLOQUEO_ADMINISTRADOR:
        return "Tu usuario está bloqueado. Pide al administrador de la droguería que lo desbloquee."
    if usuario.bloqueado_hasta and usuario.bloqueado_hasta > now():
        minutos = max(1, int((usuario.bloqueado_hasta - now()).total_seconds() // 60) + 1)
        return f"Demasiados intentos fallidos. Intenta de nuevo en {minutos} minutos."
    return None


def qr_svg(texto: str) -> str:
    return segno.make(texto, error="m").svg_inline(scale=5, border=2, omitsize=True)


class Auth:
    """ Ingreso con 2FA, refresh rotativo, salida, definir y recuperar la clave (F1-02 §3) """

    def __init__(self, db, ctx: dict = None):
        self.db = db
        self.ctx = ctx or {}
        self.tools = Tools()
        self.querys = AuthQuerys(db, ctx)

    # ---------- Ingreso ----------

    # Correo + clave. Si el correo existe en varias empresas con la misma clave, se pide elegir.
    # Con la clave correcta sigue el segundo paso: código TOTP, o configurarlo si el rol lo exige
    def ingresar(self, data: dict, ip: str = None, agente: str = None):
        correo = data["correo"].strip().lower()
        clave = data["clave"]
        elegida = como_uuid(data.get("empresa_id"))

        candidatos = self.querys.empresas_por_correo(correo)
        if elegida:
            candidatos = [c for c in candidatos if c["empresa_id"] == elegida]
        if not candidatos:
            verificar_clave(HASH_FALSO, clave)  # mismo tiempo de respuesta exista o no el correo
            raise CustomException(CREDENCIALES_MALAS, 401)

        validos, bloqueo = [], None
        for candidato in candidatos:
            resultado = self.verificar(candidato, clave, ip)
            if resultado is True:
                validos.append(candidato)
            elif resultado:
                bloqueo = resultado

        if not validos:
            raise CustomException(bloqueo or CREDENCIALES_MALAS, 401)
        if len(validos) > 1:
            return self.tools.output(200, "Elige la droguería a la que vas a entrar.", {
                "elegir_empresa": [{"empresa_id": c["empresa_id"], "nombre": c["nombre_comercial"]} for c in validos],
            })

        elegido = validos[0]
        self.querys.entrar_a_empresa(elegido["empresa_id"], elegido["usuario_id"])
        usuario = self.querys.usuario_para_ingreso(elegido["usuario_id"])
        if usuario.debe_cambiar_clave:
            raise CustomException("Primero define tu clave con el enlace que te enviamos al correo.", 403)
        return self.continuar(usuario, ip, agente)

    # Después de la clave: 2FA si lo tiene, configurarlo si su rol lo exige, o la sesión
    def continuar(self, usuario, ip=None, agente=None):
        if usuario.mfa_activo:
            tiene_llave = self.db.query(UsuarioWebauthnModel.id).filter(UsuarioWebauthnModel.usuario_id == usuario.id).first() is not None
            self.db.commit()
            return self.tools.output(200, "Escribe el código de tu aplicación de autenticación.", {
                "paso": "2fa", "reto": crear_reto(usuario.id, usuario.empresa_id), "llave": tiene_llave})
        if self.exige_2fa(usuario):
            self.db.commit()
            return self.tools.output(200, "Tu rol exige verificación en dos pasos. Configúrala para entrar.", {
                "paso": "configurar_2fa", "reto": crear_reto(usuario.id, usuario.empresa_id)})
        return self.abrir_sesion(usuario, ip, agente)

    def exige_2fa(self, usuario) -> bool:
        plantillas = set(parametro(self.db, usuario.empresa_id, "2fa_obligatorio_roles", defecto=["administrador"]) or [])
        roles = self.db.query(RolModel.plantilla).join(UsuarioRolModel, UsuarioRolModel.rol_id == RolModel.id).filter(
            UsuarioRolModel.usuario_id == usuario.id, RolModel.activo.is_(True)).all()
        return any(plantilla in plantillas for (plantilla,) in roles)

    def abrir_sesion(self, usuario, ip=None, agente=None):
        secreto = nuevo_secreto()
        sesion_id = self.querys.insert_data(SesionModel, {
            "usuario_id": usuario.id, "ip": ip, "agente": (agente or "")[:300], "refresh_hash": sha256(secreto),
        }, commit=False)
        self.querys.ctx.update({"sesion_id": sesion_id, "ip": ip})
        self.querys.audit("plataforma.sesion.ingresar", "sesion", sesion_id, commit=False)
        self.querys.commit()
        return self.respuesta_sesion(usuario, sesion_id, secreto, "Bienvenido.")

    # Verifica la clave en una empresa. True si es correcta; un texto si el usuario está bloqueado; None si no
    def verificar(self, candidato: dict, clave: str, ip: str):
        self.querys.entrar_a_empresa(candidato["empresa_id"], candidato["usuario_id"])
        usuario = self.querys.usuario_para_ingreso(candidato["usuario_id"])
        bloqueo = bloqueo_de(usuario)
        if bloqueo:
            self.db.rollback()
            return bloqueo
        if verificar_clave(usuario.hash_clave, clave):
            usuario.intentos_fallidos = 0
            usuario.bloqueado_hasta = None
            self.db.commit()
            return True
        mensaje = self.fallo(usuario, ip)
        self.db.commit()
        return mensaje

    # Suma un intento fallido (clave o código): 5 bloquean 15 minutos; 10, hasta que el administrador lo libere
    def fallo(self, usuario, ip=None):
        usuario.intentos_fallidos += 1
        mensaje = None
        if usuario.intentos_fallidos >= BLOQUEO_ADMINISTRADOR:
            mensaje = "Tu usuario quedó bloqueado. Pide al administrador de la droguería que lo desbloquee."
            self.querys.audit("plataforma.usuario.bloquear", "usuario", usuario.id, motivo="10 intentos fallidos", commit=False)
        elif usuario.intentos_fallidos % BLOQUEO_INTENTOS == 0:
            usuario.bloqueado_hasta = now() + timedelta(minutes=BLOQUEO_MINUTOS)
            mensaje = f"Demasiados intentos fallidos. Intenta de nuevo en {BLOQUEO_MINUTOS} minutos."
        self.querys.ctx["ip"] = ip
        self.querys.audit("plataforma.sesion.ingreso_fallido", "usuario", usuario.id,
                          despues={"intentos_fallidos": usuario.intentos_fallidos}, commit=False)
        return mensaje

    # ---------- Segundo paso (TOTP) ----------

    def usuario_del_reto(self, reto: str):
        datos = validar_reto(reto)
        self.querys.entrar_a_empresa(como_uuid(datos["empresa_id"]), como_uuid(datos["usuario_id"]))
        usuario = self.querys.usuario_para_ingreso(como_uuid(datos["usuario_id"]))
        if not usuario or not usuario.activo:
            raise sesion_invalida()
        bloqueo = bloqueo_de(usuario)
        if bloqueo:
            raise CustomException(bloqueo, 401)
        return usuario

    def comprobar_codigo(self, usuario, codigo: str, ip=None) -> bool:
        paso = totp.verificar(descifrar(usuario.mfa_totp_secreto), codigo, usuario.mfa_ultimo_paso)
        if paso is None:
            mensaje = self.fallo(usuario, ip)
            self.db.commit()
            raise CustomException(mensaje or "El código no es correcto o ya se usó. Espera el siguiente.", 401)
        usuario.mfa_ultimo_paso = paso
        usuario.intentos_fallidos = 0
        return True

    def segundo_paso(self, data: dict, ip=None, agente=None):
        usuario = self.usuario_del_reto(data["reto"])
        if not usuario.mfa_activo:
            raise sesion_invalida()
        self.comprobar_codigo(usuario, data["codigo"], ip)
        return self.abrir_sesion(usuario, ip, agente)

    # Genera un secreto nuevo (aún no activo). Con reto: desde el ingreso; sin él: el usuario con sesión
    def preparar_2fa(self, data: dict):
        usuario = self.usuario_del_reto(data["reto"]) if data.get("reto") else self.usuario_en_sesion()
        if usuario.mfa_activo:
            raise CustomException("La verificación en dos pasos ya está activa.")
        secreto = totp.nuevo_secreto()
        usuario.mfa_totp_secreto = cifrar(secreto)
        usuario.mfa_ultimo_paso = None
        empresa = self.db.get(EmpresaModel, usuario.empresa_id)
        uri = totp.uri(secreto, f"{usuario.correo} ({empresa.nombre_comercial})", EMISOR_TOTP)
        self.db.commit()
        return self.tools.output(200, "Escanea el código con tu aplicación de autenticación.", {
            "secreto": secreto, "uri": uri, "qr_svg": qr_svg(uri)})

    def activar_2fa(self, data: dict, ip=None, agente=None):
        con_reto = bool(data.get("reto"))
        usuario = self.usuario_del_reto(data["reto"]) if con_reto else self.usuario_en_sesion()
        if usuario.mfa_activo or not usuario.mfa_totp_secreto:
            raise CustomException("Primero genera el código QR.")
        self.comprobar_codigo(usuario, data["codigo"], ip)
        usuario.mfa_activo = True
        self.querys.audit("plataforma.2fa.activar", "usuario", usuario.id, commit=False)
        if con_reto:
            return self.abrir_sesion(usuario, ip, agente)
        self.db.commit()
        return self.tools.output(200, "Verificación en dos pasos activada.")

    # Solo quien no está obligado por su rol. Pide clave y código actuales
    def desactivar_2fa(self, data: dict):
        usuario = self.usuario_en_sesion()
        if not usuario.mfa_activo:
            raise CustomException("La verificación en dos pasos no está activa.")
        if self.exige_2fa(usuario):
            raise CustomException("Tu rol exige la verificación en dos pasos; no se puede desactivar.")
        if not verificar_clave(usuario.hash_clave, data["clave"]):
            raise CustomException("La clave no es correcta.", 401)
        self.comprobar_codigo(usuario, data["codigo"])
        usuario.mfa_activo = False
        usuario.mfa_totp_secreto = None
        self.db.query(UsuarioWebauthnModel).filter(UsuarioWebauthnModel.usuario_id == usuario.id).delete()
        self.querys.audit("plataforma.2fa.desactivar", "usuario", usuario.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Verificación en dos pasos desactivada.")

    def usuario_en_sesion(self):
        if not self.ctx.get("usuario_id"):
            raise sesion_invalida()
        return self.querys.usuario_para_ingreso(self.ctx["usuario_id"])

    # ---------- Definir y recuperar la clave ----------

    def enlace(self, token: str):
        """ Valida el enlace del correo; devuelve (enlace, usuario) """
        partes = leer_token_compuesto(token)
        if not partes:
            raise CustomException("El enlace no es válido.", 404)
        empresa_id, enlace_id, secreto = partes
        self.querys.entrar_a_empresa(empresa_id)
        enlace = self.db.query(EnlaceAccesoModel).filter(EnlaceAccesoModel.id == enlace_id).with_for_update().first()
        if not enlace or not iguales(enlace.token_hash, sha256(secreto)):
            raise CustomException("El enlace no es válido.", 404)
        if enlace.usado_en:
            raise CustomException("Este enlace ya se usó. Pide uno nuevo.", 410)
        if enlace.vence_en < now():
            raise CustomException("Este enlace venció. Pide uno nuevo.", 410)
        self.querys.ctx["usuario_id"] = enlace.usuario_id
        usuario = self.querys.usuario_para_ingreso(enlace.usuario_id)
        if not usuario.activo:
            raise CustomException("Este usuario está inactivo.", 410)
        return enlace, usuario

    def ver_enlace(self, data: dict):
        enlace, usuario = self.enlace(data["token"])
        empresa = self.db.get(EmpresaModel, usuario.empresa_id)
        self.db.rollback()
        return self.tools.output(200, "Enlace válido.", {
            "tipo": enlace.tipo, "nombre": usuario.nombre, "correo": str(usuario.correo), "empresa": empresa.nombre_comercial})

    # Define la clave con el enlace. Cierra las demás sesiones del usuario y sigue al segundo paso
    def definir_clave(self, data: dict, ip=None, agente=None):
        enlace, usuario = self.enlace(data["token"])
        if enlace.tipo not in ("definir_clave", "recuperar"):
            raise CustomException("El enlace no es válido.", 404)
        problema = problema_clave(data["clave"])
        if problema:
            raise CustomException(problema)
        enlace.usado_en = now()
        usuario.hash_clave = hash_clave(data["clave"])
        usuario.debe_cambiar_clave = False
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        for sesion in self.db.query(SesionModel).filter(SesionModel.usuario_id == usuario.id, SesionModel.fin.is_(None)).all():
            sesion.fin, sesion.motivo_fin = now(), "cambio_clave"
        self.querys.ctx["ip"] = ip
        self.querys.audit("plataforma.usuario.definir_clave" if enlace.tipo == "definir_clave" else "plataforma.usuario.recuperar_clave",
                          "usuario", usuario.id, commit=False)
        self.db.flush()
        return self.continuar(usuario, ip, agente)

    # Rescate del segundo factor (F4-01 tarea 7.6): soporte verificó a la persona y la inició; aquí la confirma su dueño con el
    # enlace que llegó a su correo y su clave. Son dos comprobaciones de personas distintas: soporte solo no puede quitarlo
    def confirmar_rescate(self, data: dict, ip=None):
        enlace, usuario = self.enlace(data["token"])
        if enlace.tipo != "rescate_2fa":
            raise CustomException("El enlace no es válido.", 404)
        bloqueo = bloqueo_de(usuario)
        if bloqueo:
            raise CustomException(bloqueo, 401)
        if not verificar_clave(usuario.hash_clave, data["clave"]):
            mensaje = self.fallo(usuario, ip)
            self.db.commit()
            raise CustomException(mensaje or "La clave no es correcta.", 401)
        enlace.usado_en = now()
        usuario.intentos_fallidos = 0
        usuario.mfa_activo, usuario.mfa_totp_secreto, usuario.mfa_ultimo_paso = False, None, None
        self.db.query(UsuarioWebauthnModel).filter(UsuarioWebauthnModel.usuario_id == usuario.id).delete()
        for sesion in self.db.query(SesionModel).filter(SesionModel.usuario_id == usuario.id, SesionModel.fin.is_(None)).all():
            sesion.fin, sesion.motivo_fin = now(), "rescate_2fa"
        self.querys.ctx["ip"] = ip
        self.querys.audit("plataforma.2fa.rescate_confirmar", "usuario", usuario.id, sensible=True, commit=False)
        self.db.commit()
        return self.tools.output(200, "Listo. Ingresa con tu correo y clave: te pediremos configurar la verificación de nuevo.")

    # Siempre la misma respuesta, exista o no el correo
    def recuperar(self, data: dict):
        correo = data["correo"].strip().lower()
        for candidato in self.querys.empresas_por_correo(correo):
            self.querys.entrar_a_empresa(candidato["empresa_id"], candidato["usuario_id"])
            usuario = self.querys.usuario_para_ingreso(candidato["usuario_id"])
            enviar_enlace(self.db, usuario, "recuperar")
            self.querys.audit("plataforma.usuario.pedir_recuperacion", "usuario", usuario.id, commit=False)
            self.db.commit()
        return self.tools.output(200, "Si el correo está registrado, te llegará un enlace para cambiar la clave.")

    # ---------- Refresh y salida ----------

    # Rota el refresh. Reusar uno ya usado cierra la sesión: alguien pudo haberlo copiado
    def refrescar(self, cookie: str):
        partes = leer_cookie_refresh(cookie)
        if not partes or not all(como_uuid(p) for p in partes[:2]):
            raise sesion_invalida()
        empresa_id, sesion_id, secreto = como_uuid(partes[0]), como_uuid(partes[1]), partes[2]

        self.querys.entrar_a_empresa(empresa_id)
        sesion = self.querys.sesion(sesion_id, lock=True)
        if not sesion or sesion.fin is not None:
            raise sesion_invalida()
        self.querys.ctx.update({"usuario_id": sesion.usuario_id, "sesion_id": sesion.id})

        if not iguales(sesion.refresh_hash, sha256(secreto)):
            self.cerrar(sesion, "refresh_reutilizado", sospechosa=True)
            raise sesion_invalida("Por seguridad cerramos tu sesión. Ingresa de nuevo.")
        if sesion.ultimo_uso + timedelta(hours=REFRESH_HORAS) < now():
            self.cerrar(sesion, "vencida")
            raise sesion_invalida("Tu sesión venció. Ingresa de nuevo.")

        usuario = self.querys.usuario_para_ingreso(sesion.usuario_id)
        if not usuario.activo:
            self.cerrar(sesion, "usuario_inactivo")
            raise sesion_invalida()

        nuevo = nuevo_secreto()
        sesion.refresh_hash = sha256(nuevo)
        sesion.ultimo_uso = now()
        self.db.commit()
        return self.respuesta_sesion(usuario, sesion.id, nuevo, "Sesión renovada.")

    def salir(self):
        sesion = self.querys.sesion(self.ctx["sesion_id"], lock=True)
        if sesion and sesion.fin is None:
            self.cerrar(sesion, "salida")
        respuesta = self.tools.output(200, "Sesión cerrada.")
        respuesta.delete_cookie(COOKIE_REFRESH, path="/")
        return respuesta

    def yo(self):
        datos = {k: v for k, v in self.ctx.items() if k not in ("ip", "agente", "modo", "autorizacion", "idempotencia")}
        return self.tools.output(200, "Datos de la sesión.", datos)

    def cerrar(self, sesion, motivo: str, sospechosa=False):
        sesion.fin = now()
        sesion.motivo_fin = motivo
        sesion.sospechosa = sesion.sospechosa or sospechosa
        self.querys.audit("plataforma.sesion.cerrar", "sesion", sesion.id, motivo=motivo, commit=False)
        self.db.commit()

    def respuesta_sesion(self, usuario, sesion_id, secreto: str, mensaje: str):
        sesion = self.querys.sesion(sesion_id)
        datos = datos_de_usuario(self.db, usuario, sesion)
        respuesta = self.tools.output(200, mensaje, {
            "token": crear_acceso(usuario.id, usuario.empresa_id, sesion_id),
            "usuario": datos,
        })
        respuesta.set_cookie(
            COOKIE_REFRESH, valor_cookie_refresh(usuario.empresa_id, sesion_id, secreto),
            max_age=REFRESH_HORAS * 3600, httponly=True, secure=EN_PRODUCCION, samesite="strict", path="/",
        )
        self.db.commit()
        return respuesta
