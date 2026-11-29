from fastapi.encoders import jsonable_encoder
from Utils.tools import Tools, CustomException, como_uuid
from Utils.contexto import fijar_empresa
from Models.auditoria_model import AuditoriaModel


class Querys:
    """ Consultas comunes a todos los módulos. Cada módulo tiene su clase en Querys/<modulo>.py que hereda de esta.

        ctx es el contexto de la petición (Utils/contexto.py). Con él, la sesión de base de datos fija
        app.empresa_id y app.usuario_id en cada transacción y RLS limita todo a la empresa (RN-PLA-01).
        Además, las consultas filtran por empresa_id: son dos capas, la base de datos es la que no falla. """

    def __init__(self, db, ctx: dict = None):
        self.db = db
        self.ctx = ctx or {}
        self.tools = Tools()
        if self.empresa_id and self.db.info.get("empresa_id") != str(self.empresa_id):
            fijar_empresa(self.db, self.empresa_id, self.ctx.get("usuario_id"))

    @property
    def empresa_id(self):
        return self.ctx.get("empresa_id")

    @property
    def usuario_id(self):
        return self.ctx.get("usuario_id")

    # Fija la empresa del contexto en los datos a guardar (nunca la que mande el cliente)
    def _with_tenant(self, model, data: dict):
        data = dict(data)
        if "empresa_id" in model.__table__.columns.keys() and self.empresa_id:
            data["empresa_id"] = self.empresa_id
        return data

    # Consulta de un modelo limitada a la empresa de la petición
    def scoped(self, model):
        query = self.db.query(model)
        if "empresa_id" in model.__table__.columns.keys() and self.empresa_id:
            query = query.filter(model.empresa_id == self.empresa_id)
        return query

    # Obtiene un registro propio; si es de otra empresa responde igual que si no existiera
    def get_own(self, model, record_id, field: str = "registro", lock=False):
        record_id = como_uuid(record_id)
        if not record_id:
            raise CustomException(f"El campo {field} no es válido.")
        query = self.scoped(model).filter(model.id == record_id)
        if lock:
            query = query.with_for_update()
        record = query.first()
        if not record:
            raise CustomException(f"El {field} no existe.", 404)
        return record

    # Inserta. Con commit=False solo se agrega a la transacción en curso (la acción y su auditoría van juntas)
    def insert_data(self, model, data: dict, commit=True):
        record = model(self._with_tenant(model, data))
        self.db.add(record)
        if commit:
            self.db.commit()
        else:
            self.db.flush()
        return getattr(record, "id", None)

    # Actualiza un registro propio (solo maestros: los documentos confirmados no se modifican, RG-01)
    def update_data(self, model, record_id, data: dict, field: str = "registro", commit=True):
        record = self.get_own(model, record_id, field)
        columns = model.__table__.columns.keys()
        for key, value in data.items():
            if key in columns and key not in ["id", "empresa_id"]:
                setattr(record, key, value)
        if commit:
            self.db.commit()
        else:
            self.db.flush()
        return record

    # Auditoría (F1-02 §7): en la misma transacción de la acción; si la acción se revierte, la auditoría también.
    # antes y despues guardan solo los campos cambiados.
    def audit(self, accion: str, entidad: str = None, entidad_id=None, antes=None, despues=None, motivo=None,
              autorizacion_id=None, sensible=False, commit=True):
        if antes and despues:
            cambiados = [k for k in set(antes) | set(despues) if antes.get(k) != despues.get(k)]
            antes = {k: antes.get(k) for k in cambiados}
            despues = {k: despues.get(k) for k in cambiados}
        self.insert_data(AuditoriaModel, {
            "usuario_id": self.usuario_id,
            "terminal_id": self.ctx.get("terminal_id"),
            "sesion_id": self.ctx.get("sesion_id"),
            "ip": self.ctx.get("ip"),
            "accion": accion,
            "entidad": entidad,
            "entidad_id": entidad_id,
            "antes": jsonable_encoder(antes),
            "despues": jsonable_encoder(despues),
            "motivo": motivo,
            "autorizacion_id": autorizacion_id,
            "sensible": sensible,
        }, commit=commit)

    def commit(self):
        self.db.commit()
