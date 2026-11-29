from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import or_, and_
from Utils.tools import Tools, CustomException, como_uuid, DEFAULT_TIMEZONE
from Querys.base import Querys
from Models.auditoria_model import AuditoriaModel
from Models.usuario_model import UsuarioModel

POR_PAGINA = 50


def inicio_del_dia(texto: str):
    try:
        dia = datetime.strptime(texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise CustomException("La fecha no es válida.")
    return datetime.combine(dia, time(0, 0), tzinfo=ZoneInfo(DEFAULT_TIMEZONE))


class Auditoria:
    """ Consulta de la auditoría (F1-02 §7): filtros por fecha, usuario, acción y entidad; de la más reciente a la más antigua """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def list(self, data: dict):
        query = self.db.query(AuditoriaModel, UsuarioModel.nombre).outerjoin(
            UsuarioModel, UsuarioModel.id == AuditoriaModel.usuario_id).filter(AuditoriaModel.empresa_id == self.ctx["empresa_id"])
        if data.get("desde"):
            query = query.filter(AuditoriaModel.creado_en >= inicio_del_dia(data["desde"]))
        if data.get("hasta"):
            query = query.filter(AuditoriaModel.creado_en < inicio_del_dia(data["hasta"]) + timedelta(days=1))
        if como_uuid(data.get("usuario_id")):
            query = query.filter(AuditoriaModel.usuario_id == como_uuid(data["usuario_id"]))
        if data.get("accion"):
            query = query.filter(AuditoriaModel.accion.like(f"{data['accion'].strip()}%"))
        if data.get("entidad"):
            query = query.filter(AuditoriaModel.entidad == data["entidad"].strip())
        if como_uuid(data.get("entidad_id")):
            query = query.filter(AuditoriaModel.entidad_id == como_uuid(data["entidad_id"]))
        # Paginación por cursor: (fecha, id) del último registro de la página anterior
        cursor = data.get("despues_de") or {}
        if cursor.get("creado_en") and como_uuid(cursor.get("id")):
            fecha = datetime.fromisoformat(cursor["creado_en"])
            query = query.filter(or_(AuditoriaModel.creado_en < fecha,
                                     and_(AuditoriaModel.creado_en == fecha, AuditoriaModel.id < como_uuid(cursor["id"]))))
        filas = query.order_by(AuditoriaModel.creado_en.desc(), AuditoriaModel.id.desc()).limit(POR_PAGINA + 1).all()
        hay_mas = len(filas) > POR_PAGINA
        filas = filas[:POR_PAGINA]
        registros = [{
            "id": a.id, "creado_en": a.creado_en, "usuario": nombre, "usuario_id": a.usuario_id, "accion": a.accion,
            "entidad": a.entidad, "entidad_id": a.entidad_id, "antes": a.antes, "despues": a.despues, "motivo": a.motivo,
            "ip": str(a.ip) if a.ip else None, "terminal_id": a.terminal_id, "autorizacion_id": a.autorizacion_id,
            "sensible": a.sensible,
        } for a, nombre in filas]
        siguiente = {"creado_en": filas[-1][0].creado_en.isoformat(), "id": str(filas[-1][0].id)} if hay_mas and filas else None
        return self.tools.output(200, "Auditoría.", {"registros": registros, "siguiente": siguiente})
