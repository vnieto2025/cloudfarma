import re
from datetime import date, timedelta
from sqlalchemy import func, or_
from zoneinfo import ZoneInfo
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, DEFAULT_TIMEZONE
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils.formulas import descifrar_json, huella, documento_limpio
from Utils.clientes import TIPOS_DOCUMENTO
from Querys.base import Querys
from Class.Gasto import inicio_dia
from Models.medico_model import MedicoModel
from Models.formula_model import FormulaModel
from Models.formula_linea_model import FormulaLineaModel
from Models.venta_model import VentaModel
from Models.venta_linea_model import VentaLineaModel
from Models.venta_linea_lote_model import VentaLineaLoteModel
from Models.devolucion_linea_model import DevolucionLineaModel
from Models.lote_model import LoteModel
from Models.producto_model import ProductoModel
from Models.existencia_model import ExistenciaModel
from Models.ubicacion_model import UbicacionModel
from Models.sede_model import SedeModel
from Models.usuario_model import UsuarioModel

# El grupo que siempre existe: los productos con tipo de venta «controlado». Los demás grupos de libro (RN-CTR-03) salen de
# producto.libro_grupo (por ejemplo «Antibióticos»)
CONTROLADOS = "controlados"
LIMITE = 1000


def enmascarar(valor, visibles: int) -> str:
    """ Deja ver solo los últimos dígitos: «****4231» (boceto 20) """
    v = re.sub(r"\s", "", str(valor or ""))
    if not v:
        return ""
    return "****" + v[-visibles:] if len(v) > visibles else "****"


class Controlado:
    """ Medicamentos controlados (11-10, F4-01 bloque 1): dispensaciones, médicos prescriptores y grupos de libro.
        La lista muestra al paciente y el registro del médico enmascarados; verlos completos (y la foto) es ver un dato
        sensible: pide ver.datos_sensibles y queda en la auditoría (RG-18) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def sensible(self) -> bool:
        return bool(self.ctx["permisos"].get("ver.datos_sensibles"))

    def sede_de(self, sede_id=None) -> SedeModel:
        sedes = self.ctx.get("sedes") or []
        sede_id = como_uuid(sede_id) or (sedes[0]["id"] if sedes else None)
        if not sede_id or not any(str(x["id"]) == str(sede_id) for x in sedes):
            raise CustomException("No tienes acceso a esa sede.", 403)
        return self.db.get(SedeModel, sede_id)

    @staticmethod
    def periodo(data: dict) -> tuple:
        hoy = fecha_local()
        desde = date.fromisoformat(str(data["desde"])[:10]) if data.get("desde") else hoy.replace(day=1)
        hasta = date.fromisoformat(str(data["hasta"])[:10]) if data.get("hasta") else hoy
        if hasta < desde:
            raise CustomException("La fecha final es anterior a la inicial.")
        return desde, hasta

    # ---------- Grupos de libro (RN-CTR-03) ----------

    def grupos_de_libro(self) -> list:
        controlados = self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True), ProductoModel.tipo_venta == "controlado").count()
        otros = self.querys.scoped(ProductoModel).with_entities(ProductoModel.libro_grupo, func.count(ProductoModel.id)).filter(
            ProductoModel.activo.is_(True), ProductoModel.libro_grupo.isnot(None), ProductoModel.libro_grupo != "",
            func.lower(ProductoModel.libro_grupo) != CONTROLADOS).group_by(ProductoModel.libro_grupo).order_by(ProductoModel.libro_grupo).all()
        return [{"clave": CONTROLADOS, "nombre": "Controlados", "productos": controlados}] + \
               [{"clave": nombre, "nombre": nombre, "productos": int(n)} for nombre, n in otros]

    def grupos(self, data: dict):
        return self.tools.output(200, "Grupos de libro.", self.grupos_de_libro())

    # ---------- Dispensaciones ----------

    def consulta(self, data: dict):
        sede = self.sede_de(data.get("sede_id"))
        desde, hasta = self.periodo(data)
        grupo = clean_text(data.get("grupo")) or CONTROLADOS
        query = self.db.query(FormulaLineaModel, FormulaModel, VentaLineaModel, VentaModel, ProductoModel, MedicoModel).join(
            FormulaModel, FormulaModel.id == FormulaLineaModel.formula_id).join(
            VentaLineaModel, VentaLineaModel.id == FormulaLineaModel.venta_linea_id).join(
            VentaModel, VentaModel.id == FormulaModel.venta_id).join(
            ProductoModel, ProductoModel.id == FormulaLineaModel.producto_id).join(
            MedicoModel, MedicoModel.id == FormulaModel.medico_id).filter(
            FormulaLineaModel.empresa_id == self.empresa_id, VentaModel.sede_id == sede.id,
            VentaModel.finalizada_en >= inicio_dia(desde), VentaModel.finalizada_en < inicio_dia(hasta + timedelta(days=1)))
        if grupo.lower() == CONTROLADOS:
            query = query.filter(FormulaLineaModel.controlado.is_(True))
        else:
            query = query.filter(ProductoModel.libro_grupo == grupo)
        if data.get("producto_id"):
            query = query.filter(FormulaLineaModel.producto_id == como_uuid(data["producto_id"]))
        if data.get("medico_id"):
            query = query.filter(FormulaModel.medico_id == como_uuid(data["medico_id"]))
        texto = clean_text(data.get("q"))
        if texto:
            condiciones = [MedicoModel.nombre.ilike(f"%{texto}%"), MedicoModel.registro_profesional.ilike(f"{texto}%"),
                           FormulaModel.numero.ilike(f"{texto}%"), ProductoModel.nombre.ilike(f"%{texto}%"),
                           VentaLineaModel.id.in_(self.db.query(VentaLineaLoteModel.venta_linea_id).join(
                               LoteModel, LoteModel.id == VentaLineaLoteModel.lote_id).filter(
                               VentaLineaLoteModel.empresa_id == self.empresa_id, LoteModel.numero.ilike(f"{texto.upper()}%")))]
            # El documento del paciente no se guarda en claro: se busca por su huella con cada tipo de documento
            # (las fórmulas anteriores al bloque 1 de la fase 4 guardaron el documento tal como se escribió: se prueban las dos formas)
            documento = documento_limpio(texto)
            if documento.isalnum() and len(documento) >= 5 and any(ch.isdigit() for ch in documento):
                formas = {documento, texto}
                condiciones.append(FormulaModel.paciente_huella.in_([huella(t, d) for t in TIPOS_DOCUMENTO for d in formas]))
            query = query.filter(or_(*condiciones))
        return sede, desde, hasta, grupo, query.order_by(VentaModel.finalizada_en.desc(), VentaLineaModel.numero).limit(LIMITE).all()

    def filas(self, data: dict, completo=False) -> tuple:
        sede, desde, hasta, grupo, resultado = self.consulta(data)
        lineas = [vl.id for _, _, vl, _, _, _ in resultado] or [None]
        lotes = {}
        for venta_linea_id, numero in self.db.query(VentaLineaLoteModel.venta_linea_id, LoteModel.numero).join(
                LoteModel, LoteModel.id == VentaLineaLoteModel.lote_id).filter(VentaLineaLoteModel.venta_linea_id.in_(lineas)).all():
            lotes.setdefault(venta_linea_id, [])
            if numero not in lotes[venta_linea_id]:
                lotes[venta_linea_id].append(numero)
        devueltas = dict(self.db.query(DevolucionLineaModel.venta_linea_id, func.sum(DevolucionLineaModel.unidades)).filter(
            DevolucionLineaModel.venta_linea_id.in_(lineas)).group_by(DevolucionLineaModel.venta_linea_id).all())
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(
            UsuarioModel.id.in_({v.usuario_id for _, _, _, v, _, _ in resultado} or {None})).all()}
        filas = []
        for fl, f, vl, v, p, m in resultado:
            paciente = descifrar_json(f.paciente_cifrado)
            fila = {
                "formula_linea_id": fl.id, "formula_id": f.id, "venta_id": v.id, "fecha": v.finalizada_en,
                "producto_id": p.id, "producto": p.nombre, "descripcion": vl.descripcion, "lotes": lotes.get(vl.id, []),
                "unidades": fl.dispensada_unidades, "formuladas": fl.formulada_unidades, "parcial": fl.parcial, "unidad": p.unidad_minima,
                "devueltas": int(devueltas.get(vl.id) or 0), "venta_anulada": v.estado == "anulada",
                "paciente": f"{paciente.get('tipo_documento') or 'CC'} {enmascarar(paciente.get('documento'), 4)}",
                "medico_id": m.id, "medico": m.nombre, "medico_registro": enmascarar(m.registro_profesional, 3),
                "numero": f.numero, "con_foto": bool(f.foto_archivo), "dispenso": usuarios.get(v.usuario_id),
            }
            if completo:
                fila.update({"paciente_nombre": paciente.get("nombre"), "paciente": f"{paciente.get('tipo_documento') or 'CC'} {paciente.get('documento') or ''}",
                             "medico_registro": m.registro_profesional, "entidad": f.entidad, "fecha_formula": f.fecha_expedicion})
            filas.append(fila)
        return sede, desde, hasta, grupo, filas

    def listar(self, data: dict):
        sede, desde, hasta, grupo, filas = self.filas(data)
        return self.tools.output(200, "Dispensaciones.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "desde": desde, "hasta": hasta, "grupo": grupo,
            "dispensaciones": filas[:500], "total": len(filas), "recortado": len(filas) >= LIMITE,
        })

    # ---------- Indicadores y panel (boceto 20) ----------

    def resumen(self, data: dict):
        from Class.LibroControlado import LibroControlado
        sede = self.sede_de(data.get("sede_id"))
        hoy = fecha_local()
        mes = hoy.replace(day=1)
        controlados = self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True), ProductoModel.tipo_venta == "controlado")
        total = controlados.count()
        # RN-CTR-02: el inventario ya no deja ubicar un controlado fuera de control especial; los que quedaron antes de marcarlo
        # como controlado aparecen aquí (cuarentena y devoluciones reciben todo y no cuentan)
        fuera = self.db.query(ProductoModel.id, ProductoModel.nombre, func.sum(ExistenciaModel.unidades)).join(
            ExistenciaModel, ExistenciaModel.producto_id == ProductoModel.id).join(
            UbicacionModel, UbicacionModel.id == ExistenciaModel.ubicacion_id).filter(
            ProductoModel.empresa_id == self.empresa_id, ProductoModel.tipo_venta == "controlado", ExistenciaModel.sede_id == sede.id,
            ExistenciaModel.unidades > 0, UbicacionModel.condicion.notin_(["control_especial", "cuarentena", "devoluciones"])).group_by(
            ProductoModel.id, ProductoModel.nombre).order_by(ProductoModel.nombre).all()
        del_mes = self.db.query(FormulaLineaModel.formula_id, FormulaModel.foto_archivo).join(
            FormulaModel, FormulaModel.id == FormulaLineaModel.formula_id).join(VentaModel, VentaModel.id == FormulaModel.venta_id).filter(
            FormulaLineaModel.empresa_id == self.empresa_id, FormulaLineaModel.controlado.is_(True), VentaModel.sede_id == sede.id,
            VentaModel.finalizada_en >= inicio_dia(mes)).all()
        formulas = {fid: bool(foto) for fid, foto in del_mes}
        con_foto = sum(1 for v in formulas.values() if v)
        medicos = self.querys.scoped(MedicoModel).filter(MedicoModel.activo.is_(True))
        return self.tools.output(200, "Resumen de controlados.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "mes": mes,
            "productos_controlados": total,
            "fuera_de_control": [{"producto_id": pid, "producto": nombre, "unidades": int(u)} for pid, nombre, u in fuera],
            "dispensaciones_mes": len(del_mes), "formulas_mes": len(formulas),
            "formulas_con_foto_pct": round(con_foto * 100 / len(formulas)) if formulas else None,
            "medicos": medicos.count(), "medicos_mes": medicos.filter(MedicoModel.creado_en >= inicio_dia(mes)).count(),
            "grupos": self.grupos_de_libro(),
            "conteo": LibroControlado(self.db, self.ctx).diferencias(sede.id),
            "ve_datos_sensibles": self.sensible(),
        })

    # ---------- Exportar ----------

    def exportar(self, data: dict):
        """ Excel o PDF de las dispensaciones. Con «completo» (paciente y registro sin enmascarar) pide ver.datos_sensibles y motivo,
            y queda en la auditoría como consulta sensible """
        completo = data.get("completo") is True
        motivo = clean_text(data.get("motivo"))
        if completo:
            if not self.sensible():
                raise CustomException("Para exportar los datos completos del paciente necesitas el permiso de datos sensibles.", 403)
            if not motivo or len(motivo) < 5:
                raise CustomException("Escribe para qué necesitas los datos completos del paciente.")
        sede, desde, hasta, grupo, filas = self.filas(data, completo=completo)
        nombre_grupo = next((g["nombre"] for g in self.grupos_de_libro() if g["clave"].lower() == grupo.lower()), grupo)
        titulos = ["Fecha", "Medicamento", "Lote", "Unidades", "Paciente"] + (["Nombre del paciente"] if completo else []) + \
                  ["Médico", "Registro", "Fórmula", "Foto", "Dispensó", "Novedad"]

        def fila(f):
            novedad = "Venta anulada" if f["venta_anulada"] else (f"Devueltas {f['devueltas']}" if f["devueltas"] else
                                                                   ("Dispensación parcial" if f["parcial"] else ""))
            return [f["fecha"].astimezone(ZoneInfo(DEFAULT_TIMEZONE)).strftime("%Y-%m-%d %H:%M") if f["fecha"] else "", f["producto"], ", ".join(f["lotes"]),
                    f["unidades"], f["paciente"]] + ([f.get("paciente_nombre") or ""] if completo else []) + \
                [f["medico"], f["medico_registro"], f["numero"] or "", "Sí" if f["con_foto"] else "No", f["dispenso"] or "", novedad]

        cuerpo = [fila(f) for f in filas]
        self.querys.audit("controlados.exportar", "sede", sede.id, despues={"filas": len(filas), "grupo": grupo, "completo": completo},
                          motivo=motivo if completo else None, sensible=completo, commit=True)
        nombre = f"dispensaciones-{nombre_grupo.lower().replace(' ', '-')}-{desde.isoformat()}"
        if data.get("formato") == "pdf":
            from Utils.pdf import generar_pdf
            subtitulo = f"{sede.nombre} · {nombre_grupo} · del {desde.isoformat()} al {hasta.isoformat()} · {len(filas)} dispensaciones"
            anchos = [11, 20, 9, 7, 11] + ([14] if completo else []) + [14, 9, 8, 5, 10, 11]
            return respuesta_archivo(nombre, "pdf", generar_pdf("Dispensaciones", subtitulo, titulos, cuerpo, anchos=anchos, numericas={3}))
        return respuesta_archivo(nombre, "xlsx", generar_xlsx("Dispensaciones", titulos, cuerpo))

    # ---------- Médicos prescriptores (RN-CTR-04) ----------

    @staticmethod
    def medico_dict(m, formulas=0, ultima=None) -> dict:
        return {"id": m.id, "nombre": m.nombre, "registro_profesional": m.registro_profesional, "especialidad": m.especialidad,
                "activo": m.activo, "formulas": int(formulas or 0), "ultima_formula": ultima, "creado_en": m.creado_en}

    def medicos(self, data: dict):
        query = self.querys.scoped(MedicoModel)
        estado = data.get("estado") or "activos"
        if estado == "activos":
            query = query.filter(MedicoModel.activo.is_(True))
        elif estado == "inactivos":
            query = query.filter(MedicoModel.activo.is_(False))
        texto = clean_text(data.get("q"))
        if texto:
            query = query.filter(MedicoModel.nombre.ilike(f"%{texto}%") | MedicoModel.registro_profesional.ilike(f"{texto}%")
                                 | MedicoModel.especialidad.ilike(f"%{texto}%"))
        medicos = query.order_by(MedicoModel.nombre).limit(500).all()
        uso = {mid: (n, ultima) for mid, n, ultima in self.querys.scoped(FormulaModel).with_entities(
            FormulaModel.medico_id, func.count(FormulaModel.id), func.max(FormulaModel.creado_en)).filter(
            FormulaModel.medico_id.in_([m.id for m in medicos] or [None])).group_by(FormulaModel.medico_id).all()}
        return self.tools.output(200, "Médicos prescriptores.", [self.medico_dict(m, *uso.get(m.id, (0, None))) for m in medicos])

    def guardar_medico(self, data: dict):
        medico_id = como_uuid(data.get("medico_id"))
        nombre = clean_text(data["nombre"])
        registro = clean_text(data["registro_profesional"]).upper()
        especialidad = clean_text(data.get("especialidad"))
        repetido = self.querys.scoped(MedicoModel).filter(func.upper(MedicoModel.registro_profesional) == registro)
        if medico_id:
            repetido = repetido.filter(MedicoModel.id != medico_id)
        otro = repetido.first()
        if otro:
            raise CustomException(f"El registro {registro} ya es de {otro.nombre}{'' if otro.activo else ' (inactivo)'}.", 409,
                                  {"codigo": "medico_repetido", "medico": self.medico_dict(otro)})
        if medico_id:
            medico = self.querys.get_own(MedicoModel, medico_id, "médico", lock=True)
            antes = {"nombre": medico.nombre, "registro": medico.registro_profesional, "especialidad": medico.especialidad, "activo": medico.activo}
            medico.nombre, medico.registro_profesional, medico.especialidad = nombre, registro, especialidad
            if data.get("activo") is not None:
                medico.activo = data["activo"] is True
            despues = {"nombre": medico.nombre, "registro": medico.registro_profesional, "especialidad": medico.especialidad, "activo": medico.activo}
            self.querys.audit("controlados.medico.editar", "medico", medico.id, antes=antes, despues=despues, commit=False)
            mensaje = "Médico actualizado." if medico.activo or antes["activo"] is False else "Médico inactivo: ya no aparece en la caja."
            codigo = 200
        else:
            medico = MedicoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "nombre": nombre, "registro_profesional": registro,
                                  "especialidad": especialidad})
            self.db.add(medico)
            self.db.flush()
            self.querys.audit("controlados.medico.crear", "medico", medico.id, despues={"nombre": nombre, "registro": registro}, commit=False)
            mensaje, codigo = "Médico agregado al directorio.", 201
        self.db.commit()
        return self.tools.output(codigo, mensaje, self.medico_dict(medico))
