import secrets
from datetime import timedelta
from Utils.tools import Tools, CustomException, clean_text, como_uuid, now, nuevo_id
from Utils.seguridad import nuevo_secreto, sha256, iguales
from Utils import llaves
from Querys.plataforma import PlataformaQuerys
from Models.terminal_model import TerminalModel, TIPOS_TERMINAL
from Models.caja_model import CajaModel
from Models.sesion_model import SesionModel

# Sin letras ni números que se confundan al dictarlos (0/O, 1/I/L)
ALFABETO_CODIGO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODIGO_MINUTOS = 10
NO_AUTORIZADA = "Este equipo ya no está autorizado. Pide al administrador que lo empareje de nuevo."


def nuevo_codigo() -> str:
    return "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(8))


def normalizar_codigo(codigo: str) -> str:
    return "".join(c for c in str(codigo or "").upper() if c.isalnum())


class Terminal:
    """ Terminales autorizadas para operar caja (F1-02 §6).

        Dos formas de emparejar: con llave de acceso del equipo (§6.1, Windows Hello en PC: no se puede copiar) o con token de
        dispositivo (§6.2). El token se entrega una sola vez y en la base solo queda su SHA-256. """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = PlataformaQuerys(db, ctx)

    def list(self, data: dict):
        terminales = self.querys.scoped(TerminalModel).order_by(TerminalModel.estado, TerminalModel.nombre).all()
        cajas = {c.id: c.nombre for c in self.querys.scoped(CajaModel).all()}
        return self.tools.output(200, "Terminales.", [{
            "id": t.id, "nombre": t.nombre, "tipo": t.tipo, "metodo": t.metodo, "estado": t.estado,
            "caja_id": t.caja_id, "caja": cajas.get(t.caja_id), "ultimo_uso": t.ultimo_uso, "creado_en": t.creado_en,
            "revocada_en": t.revocada_en,
            "codigo_vigente": t.estado == "pendiente" and bool(t.codigo_vence_en and t.codigo_vence_en > now()),
            "codigo_vence_en": t.codigo_vence_en if t.estado == "pendiente" else None,
            "esta_sesion": t.id == self.ctx.get("terminal_id"),
        } for t in terminales])

    # Alta en estado pendiente con su código de emparejamiento (se muestra una sola vez; vence en 10 minutos)
    def create(self, data: dict):
        if data["tipo"] not in TIPOS_TERMINAL:
            raise CustomException("El tipo de terminal no es válido.")
        caja_id = como_uuid(data.get("caja_id"))
        if caja_id:
            self.querys.get_own(CajaModel, caja_id, "caja")
        codigo = nuevo_codigo()
        terminal = TerminalModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": clean_text(data["nombre"]),
                                  "tipo": data["tipo"], "metodo": "token", "caja_id": caja_id,
                                  "codigo_emparejamiento_hash": sha256(codigo), "codigo_vence_en": now() + timedelta(minutes=CODIGO_MINUTOS)})
        self.db.add(terminal)
        self.db.flush()
        self.querys.audit("plataforma.terminal.crear", "terminal", terminal.id,
                          despues={"nombre": terminal.nombre, "tipo": terminal.tipo}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Terminal creada. Ingresa el código en el equipo antes de 10 minutos.",
                                 {"id": terminal.id, "codigo": codigo, "vence_en": terminal.codigo_vence_en})

    def generar_codigo(self, data: dict):
        terminal = self.querys.get_own(TerminalModel, data["terminal_id"], "terminal", lock=True)
        if terminal.estado != "pendiente":
            raise CustomException("Solo una terminal pendiente recibe código de emparejamiento.")
        codigo = nuevo_codigo()
        terminal.codigo_emparejamiento_hash = sha256(codigo)
        terminal.codigo_vence_en = now() + timedelta(minutes=CODIGO_MINUTOS)
        self.querys.audit("plataforma.terminal.codigo", "terminal", terminal.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Código nuevo generado.", {"codigo": codigo, "vence_en": terminal.codigo_vence_en})

    # En el equipo: con el código, la terminal queda activa y recibe su token (que guarda el navegador)
    def emparejar(self, data: dict):
        terminal = self.por_codigo(data["codigo"])
        token = nuevo_secreto()
        terminal.metodo = "token"
        terminal.token_hash = sha256(token)
        self.activar(terminal)
        return self.tools.output(200, f"Este equipo quedó emparejado como «{terminal.nombre}».",
                                 {"terminal_id": terminal.id, "nombre": terminal.nombre, "token": token})

    def por_codigo(self, codigo: str):
        terminal = self.querys.terminal_por_codigo(sha256(normalizar_codigo(codigo)))
        if not terminal or not terminal.codigo_vence_en or terminal.codigo_vence_en < now():
            self.querys.audit("plataforma.terminal.emparejar_fallido", "terminal", terminal.id if terminal else None, commit=False)
            self.db.commit()
            raise CustomException("El código no es válido o venció. Genera uno nuevo en Configuración → Terminales.")
        return terminal

    def activar(self, terminal):
        terminal.estado = "activa"
        terminal.codigo_emparejamiento_hash = None
        terminal.codigo_vence_en = None
        terminal.ultimo_uso = now()
        self.verificar_sesion(terminal)
        self.querys.audit("plataforma.terminal.emparejar", "terminal", terminal.id, despues={"metodo": terminal.metodo}, commit=False)
        self.db.commit()

    # ---------- Con llave de acceso del equipo (F1-02 §6.1) ----------

    def llave_opciones(self, data: dict):
        terminal = self.por_codigo(data["codigo"])
        r = llaves.opciones_registro(self.db, self.ctx["empresa_id"], "terminal_registrar", f"Terminal {terminal.nombre}", terminal.nombre,
                                     del_equipo=True, terminal_id=terminal.id)
        self.db.commit()
        return self.tools.output(200, "Confirma con Windows Hello o la huella del equipo.", r)

    def llave_emparejar(self, data: dict):
        terminal = self.por_codigo(data["codigo"])
        credencial = llaves.verificar_registro(self.db, como_uuid(data["reto_id"]), "terminal_registrar", data["credencial"], terminal_id=terminal.id)
        terminal.metodo, terminal.token_hash = "webauthn", None
        terminal.credencial_id, terminal.clave_publica = credencial.credential_id, credencial.credential_public_key
        terminal.contador_firma = credencial.sign_count
        self.activar(terminal)
        return self.tools.output(200, f"Este equipo quedó emparejado como «{terminal.nombre}».",
                                 {"terminal_id": terminal.id, "nombre": terminal.nombre, "metodo": "webauthn"})

    def con_llave(self, data: dict):
        terminal = self.querys.get_own(TerminalModel, data["terminal_id"], "terminal", lock=True)
        if terminal.estado != "activa" or terminal.metodo != "webauthn":
            raise CustomException(NO_AUTORIZADA, 403, {"codigo": "terminal_no_autorizada"})
        return terminal

    def llave_reto(self, data: dict):
        terminal = self.con_llave(data)
        r = llaves.opciones_firma(self.db, self.ctx["empresa_id"], "terminal_verificar", [terminal.credencial_id], terminal_id=terminal.id)
        self.db.commit()
        return self.tools.output(200, "Confirma con la llave de este equipo.", r)

    def llave_verificar(self, data: dict):
        terminal = self.con_llave(data)
        if llaves.id_de(data["credencial"]) != bytes(terminal.credencial_id):
            raise CustomException(llaves.NO_VALIDA, 401)
        llaves.verificar_firma(self.db, como_uuid(data["reto_id"]), "terminal_verificar", data["credencial"], terminal, terminal_id=terminal.id)
        self.verificar_sesion(terminal)
        self.db.commit()
        return self.tools.output(200, "Terminal verificada.", {"terminal_id": terminal.id, "nombre": terminal.nombre})

    # Al ingresar (y al abrir turno, fase 2) el equipo presenta su token; la sesión queda con terminal verificada
    def verificar(self, data: dict):
        terminal = self.querys.get_own(TerminalModel, data["terminal_id"], "terminal", lock=True)
        if terminal.estado != "activa" or terminal.metodo != "token" or not iguales(terminal.token_hash, sha256(data["token"])):
            raise CustomException(NO_AUTORIZADA, 403,
                                  {"codigo": "terminal_no_autorizada"})
        terminal.ultimo_uso = now()
        self.verificar_sesion(terminal)
        self.db.commit()
        return self.tools.output(200, "Terminal verificada.", {"terminal_id": terminal.id, "nombre": terminal.nombre})

    def verificar_sesion(self, terminal):
        sesion = self.db.query(SesionModel).filter(SesionModel.id == self.ctx["sesion_id"]).with_for_update().first()
        if sesion:
            sesion.terminal_id = terminal.id
            sesion.terminal_verificada_en = now()

    # Revocar invalida al instante las sesiones abiertas desde esa terminal
    def revocar(self, data: dict):
        terminal = self.querys.get_own(TerminalModel, data["terminal_id"], "terminal", lock=True)
        if terminal.estado == "revocada":
            raise CustomException("La terminal ya estaba revocada.")
        terminal.estado = "revocada"
        terminal.revocada_en = now()
        terminal.revocada_por = self.ctx["usuario_id"]
        terminal.token_hash = None if terminal.metodo == "webauthn" else terminal.token_hash
        cerradas = self.querys.cerrar_sesiones(terminal_id=terminal.id, motivo="terminal_revocada", ahora=now())
        self.querys.audit("plataforma.terminal.revocar", "terminal", terminal.id, motivo=clean_text(data["motivo"]),
                          despues={"sesiones_cerradas": cerradas}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Terminal revocada." + (f" Se cerraron {cerradas} sesiones." if cerradas else ""))
