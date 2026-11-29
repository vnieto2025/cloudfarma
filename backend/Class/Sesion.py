from Utils.tools import Tools, CustomException, clean_text, now
from Querys.plataforma import PlataformaQuerys, dispositivo
from Models.sesion_model import SesionModel
from Models.usuario_model import UsuarioModel
from Models.terminal_model import TerminalModel


class Sesion:
    """ Sesiones activas y cierre remoto (F1-02 §3 y §7) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = PlataformaQuerys(db, ctx)

    def list(self, data: dict):
        filas = self.db.query(SesionModel, UsuarioModel.nombre, TerminalModel.nombre).join(
            UsuarioModel, UsuarioModel.id == SesionModel.usuario_id).outerjoin(
            TerminalModel, TerminalModel.id == SesionModel.terminal_id).filter(
            SesionModel.empresa_id == self.ctx["empresa_id"], SesionModel.fin.is_(None)).order_by(SesionModel.ultimo_uso.desc()).all()
        return self.tools.output(200, "Sesiones activas.", [{
            "id": sesion.id, "usuario": nombre, "usuario_id": sesion.usuario_id, "inicio": sesion.inicio,
            "ultimo_uso": sesion.ultimo_uso, "ip": str(sesion.ip) if sesion.ip else None,
            "dispositivo": dispositivo(sesion.agente, terminal), "sospechosa": sesion.sospechosa,
            "actual": sesion.id == self.ctx.get("sesion_id"),
        } for sesion, nombre, terminal in filas])

    def cerrar(self, data: dict):
        sesion = self.querys.get_own(SesionModel, data["sesion_id"], "sesión", lock=True)
        if sesion.fin is not None:
            raise CustomException("La sesión ya estaba cerrada.")
        sesion.fin, sesion.motivo_fin = now(), "cierre_remoto"
        self.querys.audit("plataforma.sesion.cerrar", "sesion", sesion.id, motivo=clean_text(data.get("motivo")) or "Cierre remoto",
                          despues={"usuario_id": str(sesion.usuario_id)}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Sesión cerrada. El usuario tendrá que ingresar de nuevo.")
