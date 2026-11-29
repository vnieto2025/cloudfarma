from datetime import timedelta
from sqlalchemy import text
from Utils.tools import Tools, CustomException, now, clean_text, nuevo_id
from Utils.seguridad import nuevo_secreto, sha256, hash_clave, problema_clave
from Utils.empresa_nueva import crear_empresa
from Utils import correo, nit as nits
from Models.registro_pendiente_model import RegistroPendienteModel
from Models.usuario_model import UsuarioModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.usuario_sede_model import UsuarioSedeModel
from Class.Auth import Auth

VIGENCIA = timedelta(hours=24)


class Registro:
    """ Alta de una empresa (F1-02 §2): formulario → correo de verificación → clave → 2FA → asistente.
        No existe ningún usuario sin que su dueño haya definido la clave; si algo falla, no queda nada creado. """

    def __init__(self, db):
        self.db = db
        self.tools = Tools()

    def solicitar(self, data: dict):
        nit = nits.limpiar(data["nit"])
        if not nits.valido(nit, data["dv"]):
            raise CustomException("El dígito de verificación no corresponde al NIT.")
        if data.get("acepta_terminos") is not True:
            raise CustomException("Debes aceptar los términos y la política de datos.")
        if self.nit_registrado(nit):
            raise CustomException("Ya existe una droguería registrada con ese NIT. Si es la tuya, ingresa o recupera la clave.")

        secreto = nuevo_secreto()
        datos = {
            "nit": nit, "dv": int(data["dv"]),
            "razon_social": clean_text(data["razon_social"]), "nombre_comercial": clean_text(data["nombre_comercial"]),
            "admin_nombre": clean_text(data["admin_nombre"]), "telefono": clean_text(data.get("telefono")),
            "sede_nombre": clean_text(data["sede_nombre"]), "acepto_terminos_en": now().isoformat(),
        }
        correo_admin = data["admin_correo"].strip().lower()
        self.db.add(RegistroPendienteModel({"id": nuevo_id(), "correo": correo_admin, "datos": datos,
                                            "token_hash": sha256(secreto), "vence_en": now() + VIGENCIA}))
        self.db.commit()
        url = correo.url_publica(f"/registro/verificar?t={secreto}")
        correo.enviar(correo_admin, f"Confirma el registro de {datos['nombre_comercial']} en CloudFarma",
                      f"Hola {datos['admin_nombre']}:\n\nPara terminar el registro de {datos['nombre_comercial']} y crear tu clave, "
                      f"abre este enlace (sirve una vez y vence en 24 horas):\n\n{url}\n\nSi no hiciste este registro, ignora el correo.")
        return self.tools.output(201, "Te enviamos un correo para confirmar el registro. Revisa tu bandeja de entrada.")

    def nit_registrado(self, nit: str) -> bool:
        registrado = self.db.execute(text("SELECT nit_registrado(:n)"), {"n": nit}).scalar()
        self.db.rollback()
        return bool(registrado)

    def pendiente(self, token: str, lock=False):
        query = self.db.query(RegistroPendienteModel).filter(RegistroPendienteModel.token_hash == sha256(token or ""))
        registro = (query.with_for_update() if lock else query).first()
        if not registro:
            raise CustomException("El enlace no es válido.", 404)
        if registro.usado_en:
            raise CustomException("Este registro ya se completó. Ingresa con tu correo y clave.", 410)
        if registro.vence_en < now():
            raise CustomException("El enlace venció. Haz el registro de nuevo.", 410)
        return registro

    def verificar(self, data: dict):
        registro = self.pendiente(data["token"])
        return self.tools.output(200, "Correo verificado. Crea tu clave.", {
            "nombre_comercial": registro.datos["nombre_comercial"], "correo": str(registro.correo),
            "nombre": registro.datos["admin_nombre"]})

    # Crea todo en una transacción: empresa, sede, caja, roles, parámetros y el administrador con su clave.
    # El administrador sigue a configurar el 2FA (obligatorio) antes de entrar
    def completar(self, data: dict, ip=None, agente=None):
        problema = problema_clave(data["clave"])
        if problema:
            raise CustomException(problema)
        registro = self.pendiente(data["token"], lock=True)
        datos, correo_admin = dict(registro.datos), str(registro.correo)
        if self.nit_registrado(datos["nit"]):
            raise CustomException("Ya existe una droguería registrada con ese NIT.")
        registro_id = registro.id

        # crear_empresa abre la transacción con la empresa nueva; el registro se marca usado dentro de ella.
        # Si dos pestañas completan a la vez, solo una lo marca (y el NIT único frena a la otra)
        creada = crear_empresa(self.db, {k: datos[k] for k in ("nit", "dv", "razon_social", "nombre_comercial")}, datos["sede_nombre"])
        marcados = self.db.query(RegistroPendienteModel).filter(
            RegistroPendienteModel.id == registro_id, RegistroPendienteModel.usado_en.is_(None)).update({"usado_en": now()})
        if marcados != 1:
            raise CustomException("Este registro ya se completó. Ingresa con tu correo y clave.", 410)
        usuario = UsuarioModel({"id": nuevo_id(), "empresa_id": creada["empresa_id"], "nombre": datos["admin_nombre"],
                                "correo": correo_admin, "telefono": datos.get("telefono"), "cargo": "Administrador",
                                "hash_clave": hash_clave(data["clave"]), "debe_cambiar_clave": False})
        self.db.add(usuario)
        self.db.flush()
        self.db.add(UsuarioRolModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id,
                                     "rol_id": creada["roles"]["administrador"]}))
        self.db.add(UsuarioSedeModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "sede_id": creada["sede_id"]}))
        self.db.flush()
        auth = Auth(self.db, {"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "ip": ip})
        return auth.continuar(usuario, ip, agente)
