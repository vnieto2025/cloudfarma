import os
from datetime import timedelta
from Utils.tools import Tools, CustomException, now, como_uuid
from Utils.contexto import datos_de_usuario, sesion_invalida
from Utils.seguridad import (
    verificar_clave, crear_acceso, nuevo_secreto, sha256, iguales, HASH_FALSO, COOKIE_REFRESH, REFRESH_HORAS,
    valor_cookie_refresh, leer_cookie_refresh,
)
from Querys.auth import AuthQuerys
from Models.sesion_model import SesionModel

BLOQUEO_INTENTOS = 5
BLOQUEO_MINUTOS = 15
BLOQUEO_ADMINISTRADOR = 10
EN_PRODUCCION = os.getenv("APP_ENV", "production") == "production"
CREDENCIALES_MALAS = "Correo o clave incorrectos."


class Auth:
    """ Ingreso, refresh rotativo y salida (F1-02 §3) """

    def __init__(self, db, ctx: dict = None):
        self.db = db
        self.ctx = ctx or {}
        self.tools = Tools()
        self.querys = AuthQuerys(db, ctx)

    # Correo + clave. Si el correo existe en varias empresas con la misma clave, se pide elegir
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
        ahora = now()

        if usuario.intentos_fallidos >= BLOQUEO_ADMINISTRADOR:
            self.db.rollback()
            return "Tu usuario está bloqueado. Pide al administrador de la droguería que lo desbloquee."
        if usuario.bloqueado_hasta and usuario.bloqueado_hasta > ahora:
            self.db.rollback()
            minutos = max(1, int((usuario.bloqueado_hasta - ahora).total_seconds() // 60) + 1)
            return f"Demasiados intentos fallidos. Intenta de nuevo en {minutos} minutos."

        if verificar_clave(usuario.hash_clave, clave):
            usuario.intentos_fallidos = 0
            usuario.bloqueado_hasta = None
            self.db.commit()
            return True

        usuario.intentos_fallidos += 1
        mensaje = None
        if usuario.intentos_fallidos >= BLOQUEO_ADMINISTRADOR:
            mensaje = "Tu usuario quedó bloqueado. Pide al administrador de la droguería que lo desbloquee."
        elif usuario.intentos_fallidos % BLOQUEO_INTENTOS == 0:
            usuario.bloqueado_hasta = ahora + timedelta(minutes=BLOQUEO_MINUTOS)
            mensaje = f"Demasiados intentos fallidos. Intenta de nuevo en {BLOQUEO_MINUTOS} minutos."
        self.querys.ctx["ip"] = ip
        self.querys.audit("plataforma.sesion.ingreso_fallido", "usuario", usuario.id,
                          despues={"intentos_fallidos": usuario.intentos_fallidos}, commit=False)
        self.db.commit()
        return mensaje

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
        datos = {k: v for k, v in self.ctx.items() if k not in ("ip", "agente", "modo", "autorizacion")}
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
