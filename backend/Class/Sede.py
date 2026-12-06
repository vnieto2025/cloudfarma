from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id
from Querys.plataforma import PlataformaQuerys
from Utils.ubicaciones_iniciales import crear_ubicaciones
from Utils.caja_inicial import crear_numeracion_interna
from Models.sede_model import SedeModel
from Models.caja_model import CajaModel


class Sede:
    """ Sedes y cajas de la empresa (Configuración → Sedes y cajas). Se inactivan; nunca se borran """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = PlataformaQuerys(db, ctx)

    def list(self, data: dict):
        query = self.querys.scoped(SedeModel)
        if data.get("todas") is not True:
            query = query.filter(SedeModel.activo.is_(True))
        sedes = query.order_by(SedeModel.activo.desc(), SedeModel.nombre).all()
        cajas = self.querys.cajas_de([s.id for s in sedes])
        return self.tools.output(200, "Sedes.", [{
            "id": sede.id, "nombre": sede.nombre, "direccion": sede.direccion, "municipio": sede.municipio, "activo": sede.activo,
            "cajas": [{"id": c.id, "nombre": c.nombre, "base_defecto": c.base_defecto, "activo": c.activo} for c in cajas.get(sede.id, [])],
        } for sede in sedes])

    def save(self, data: dict):
        fields = {"nombre": clean_text(data["nombre"]), "direccion": clean_text(data.get("direccion")),
                  "municipio": clean_text(data.get("municipio"))}
        repetida = self.querys.scoped(SedeModel).filter(SedeModel.nombre == fields["nombre"])
        sede_id = como_uuid(data.get("sede_id"))
        if sede_id:
            repetida = repetida.filter(SedeModel.id != sede_id)
        if repetida.first():
            raise CustomException("Ya existe una sede con ese nombre.")
        if sede_id:
            sede = self.querys.get_own(SedeModel, sede_id, "sede", lock=True)
            antes = {k: getattr(sede, k) for k in fields}
            for key, value in fields.items():
                setattr(sede, key, value)
            self.querys.audit("plataforma.sede.editar", "sede", sede.id, antes=antes, despues=fields, commit=False)
            mensaje = "Sede actualizada."
        else:
            sede = SedeModel({**fields, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
            self.db.add(sede)
            self.db.flush()
            # Toda sede nace con su primera caja
            self.db.add(CajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id, "nombre": "Caja 1"}))
            # Y con sus ubicaciones General, Bodega, Cuarentena y Devoluciones
            crear_ubicaciones(self.db, self.ctx["empresa_id"], sede.id, sede.nombre)
            # Y con su consecutivo interno de comprobantes (F2-00 §8)
            crear_numeracion_interna(self.db, self.ctx["empresa_id"], sede.id)
            self.querys.audit("plataforma.sede.crear", "sede", sede.id, despues=fields, commit=False)
            mensaje = "Sede creada con su Caja 1 y sus ubicaciones."
        self.db.commit()
        return self.tools.output(200, mensaje, {"id": sede.id})

    def change_status(self, data: dict):
        sede = self.querys.get_own(SedeModel, data["sede_id"], "sede", lock=True)
        activo = data["activo"] is True
        if not activo and self.querys.scoped(SedeModel).filter(SedeModel.activo.is_(True), SedeModel.id != sede.id).count() == 0:
            raise CustomException("Es la única sede activa.")
        sede.activo = activo
        self.querys.audit("plataforma.sede.activar" if activo else "plataforma.sede.inactivar", "sede", sede.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Sede activada." if activo else "Sede inactivada.")

    def save_caja(self, data: dict):
        sede = self.querys.get_own(SedeModel, data["sede_id"], "sede")
        fields = {"nombre": clean_text(data["nombre"]), "base_defecto": int(data.get("base_defecto") or 0)}
        caja_id = como_uuid(data.get("caja_id"))
        repetida = self.querys.scoped(CajaModel).filter(CajaModel.sede_id == sede.id, CajaModel.nombre == fields["nombre"])
        if caja_id:
            repetida = repetida.filter(CajaModel.id != caja_id)
        if repetida.first():
            raise CustomException("Ya existe una caja con ese nombre en la sede.")
        if caja_id:
            caja = self.querys.get_own(CajaModel, caja_id, "caja", lock=True)
            antes = {k: getattr(caja, k) for k in fields}
            for key, value in fields.items():
                setattr(caja, key, value)
            self.querys.audit("plataforma.caja.editar", "caja", caja.id, antes=antes, despues=fields, commit=False)
        else:
            caja = CajaModel({**fields, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id})
            self.db.add(caja)
            self.db.flush()
            self.querys.audit("plataforma.caja.crear", "caja", caja.id, despues=fields, commit=False)
        self.db.commit()
        return self.tools.output(200, "Caja guardada.", {"id": caja.id})

    def change_status_caja(self, data: dict):
        caja = self.querys.get_own(CajaModel, data["caja_id"], "caja", lock=True)
        caja.activo = data["activo"] is True
        self.querys.audit("plataforma.caja.activar" if caja.activo else "plataforma.caja.inactivar", "caja", caja.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Caja activada." if caja.activo else "Caja inactivada.")
