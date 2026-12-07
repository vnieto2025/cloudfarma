import base64
from sqlalchemy import func
from Utils.tools import Tools, CustomException, clean_text, nuevo_id
from Utils.imagenes import decodificar
from Utils.formulas import guardar_temporal, descifrar_json, leer_foto
from Querys.base import Querys
from Models.medico_model import MedicoModel
from Models.formula_model import FormulaModel
from Models.formula_linea_model import FormulaLineaModel
from Models.venta_model import VentaModel
from Models.venta_linea_model import VentaLineaModel


class Formula:
    """ Fórmula médica y controlados (F2-01 §4, 11-10). En la caja: directorio de médicos y foto temporal. Consultar una
        fórmula ya registrada es ver un dato sensible: solo con ver.datos_sensibles y cada consulta queda auditada (RG-18) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    # ---------- Directorio de médicos (RN-CTR-04) ----------

    def medicos(self, data: dict):
        texto = clean_text(data.get("texto")) or ""
        query = self.querys.scoped(MedicoModel).filter(MedicoModel.activo.is_(True))
        if texto:
            query = query.filter(MedicoModel.nombre.ilike(f"%{texto}%") | MedicoModel.registro_profesional.like(f"{texto}%"))
        medicos = query.order_by(MedicoModel.nombre).limit(10).all()
        conteo = dict(self.querys.scoped(FormulaModel).with_entities(FormulaModel.medico_id, func.count(FormulaModel.id)).filter(
            FormulaModel.medico_id.in_([m.id for m in medicos] or [None])).group_by(FormulaModel.medico_id).all())
        return self.tools.output(200, "Médicos.", [self.medico_dict(m, conteo.get(m.id, 0)) for m in medicos])

    @staticmethod
    def medico_dict(m, formulas=0):
        return {"id": m.id, "nombre": m.nombre, "registro_profesional": m.registro_profesional, "especialidad": m.especialidad, "formulas": formulas}

    def medico_save(self, data: dict):
        registro = clean_text(data["registro_profesional"])
        existente = self.querys.scoped(MedicoModel).filter(MedicoModel.registro_profesional == registro).first()
        if existente:
            raise CustomException(f"El registro {registro} ya es de {existente.nombre}.", 409,
                                  {"codigo": "medico_repetido", "medico": self.medico_dict(existente)})
        medico = MedicoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": clean_text(data["nombre"]),
                              "registro_profesional": registro, "especialidad": clean_text(data.get("especialidad"))})
        self.db.add(medico)
        self.db.flush()
        self.querys.audit("formula.medico.crear", "medico", medico.id, despues={"nombre": medico.nombre, "registro": registro}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Médico agregado al directorio.", self.medico_dict(medico))

    # ---------- Foto (temporal hasta finalizar la venta) ----------

    def subir_foto(self, data: dict):
        guardada = guardar_temporal(decodificar(data["archivo"], "La foto de la fórmula"), self.ctx["empresa_id"])
        return self.tools.output(201, "Foto de la fórmula lista.", guardada)

    # ---------- Consultar (dato sensible) ----------

    def de_venta(self, data: dict):
        venta = self.querys.get_own(VentaModel, data["venta_id"], "venta")
        formulas = self.querys.scoped(FormulaModel).filter(FormulaModel.venta_id == venta.id).order_by(FormulaModel.creado_en).all()
        resultado = []
        for f in formulas:
            medico = self.db.get(MedicoModel, f.medico_id)
            lineas = self.querys.scoped(FormulaLineaModel).filter(FormulaLineaModel.formula_id == f.id).all()
            descripciones = {l.id: l.descripcion for l in self.querys.scoped(VentaLineaModel).filter(
                VentaLineaModel.id.in_([x.venta_linea_id for x in lineas] or [None])).all()}
            resultado.append({
                "id": f.id, "numero": f.numero, "fecha_expedicion": f.fecha_expedicion, "entidad": f.entidad, "paciente": descifrar_json(f.paciente_cifrado),
                "medico": self.medico_dict(medico) if medico else None, "con_foto": bool(f.foto_archivo),
                "lineas": [{"descripcion": descripciones.get(l.venta_linea_id), "formulada_unidades": l.formulada_unidades,
                            "dispensada_unidades": l.dispensada_unidades, "parcial": l.parcial, "controlado": l.controlado,
                            **(descifrar_json(l.controlado_cifrado) if l.controlado else {})} for l in lineas],
            })
        self.querys.audit("formula.consultar", "venta", venta.id, despues={"formulas": len(resultado)}, sensible=True)
        return self.tools.output(200, "Fórmulas de la venta.", resultado)

    def foto(self, data: dict):
        formula = self.querys.get_own(FormulaModel, data["formula_id"], "fórmula")
        if not formula.foto_archivo:
            raise CustomException("Esta fórmula no tiene foto.", 404)
        contenido = leer_foto(formula.foto_archivo)
        self.querys.audit("formula.ver_foto", "formula", formula.id, sensible=True)
        return self.tools.output(200, "Foto de la fórmula.", {"imagen": "data:image/jpeg;base64," + base64.b64encode(contenido).decode()})
