from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id
from Querys.caja import CajaQuerys
from Models.metodo_pago_model import MetodoPagoModel

CAMPOS = ["nombre", "tipo", "requiere_referencia", "conteo_manual", "orden"]


class MetodoPago:
    """ Configuración → Métodos de pago (modulos/11-14). Se inactivan; nunca se borran """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)

    @staticmethod
    def salida(m):
        return {"id": m.id, "nombre": m.nombre, "tipo": m.tipo, "requiere_referencia": m.requiere_referencia,
                "conteo_manual": m.conteo_manual, "orden": m.orden, "activo": m.activo}

    def list(self, data: dict):
        metodos = self.querys.metodos(solo_activos=data.get("todos") is not True)
        return self.tools.output(200, "Métodos de pago.", [self.salida(m) for m in metodos])

    def save(self, data: dict):
        campos = {"nombre": clean_text(data["nombre"]), "tipo": data["tipo"], "requiere_referencia": data.get("requiere_referencia") is True,
                  "conteo_manual": data.get("conteo_manual") is True, "orden": int(data.get("orden") or 100)}
        metodo_id = como_uuid(data.get("metodo_pago_id"))
        repetido = self.querys.scoped(MetodoPagoModel).filter(MetodoPagoModel.nombre == campos["nombre"])
        if metodo_id:
            repetido = repetido.filter(MetodoPagoModel.id != metodo_id)
        if repetido.first():
            raise CustomException("Ya existe un método de pago con ese nombre.")
        if metodo_id:
            metodo = self.querys.get_own(MetodoPagoModel, metodo_id, "método de pago", lock=True)
            if metodo.tipo == "efectivo" and campos["tipo"] != "efectivo":
                raise CustomException("El tipo del método Efectivo no se cambia.")
            antes = {k: getattr(metodo, k) for k in CAMPOS}
            for k, v in campos.items():
                setattr(metodo, k, v)
            self.querys.audit("config.metodo_pago.editar", "metodo_pago", metodo.id, antes=antes, despues=campos, commit=False)
        else:
            if campos["tipo"] == "efectivo" and self.querys.scoped(MetodoPagoModel).filter(MetodoPagoModel.tipo == "efectivo").first():
                raise CustomException("Ya existe el método Efectivo.")
            metodo = MetodoPagoModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
            self.db.add(metodo)
            self.db.flush()
            self.querys.audit("config.metodo_pago.crear", "metodo_pago", metodo.id, despues=campos, commit=False)
        self.db.commit()
        return self.tools.output(200, "Método de pago guardado.", self.salida(metodo))

    def change_status(self, data: dict):
        metodo = self.querys.get_own(MetodoPagoModel, data["metodo_pago_id"], "método de pago", lock=True)
        activo = data["activo"] is True
        if not activo and metodo.tipo == "efectivo":
            raise CustomException("La caja necesita el método Efectivo: no se puede inactivar.")
        metodo.activo = activo
        self.querys.audit("config.metodo_pago.estado", "metodo_pago", metodo.id, despues={"activo": activo}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Método de pago activado." if activo else "Método de pago inactivado.", self.salida(metodo))
