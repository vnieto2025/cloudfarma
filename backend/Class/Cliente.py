from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, normalize_text, fecha_local, DEFAULT_TIMEZONE
from Utils.creditos import ServicioCreditos, NOMBRES_ESTADO
from Utils.facturacion import numero_visible
from Utils.clientes import TIPOS_DOCUMENTO, RESPONSABILIDADES, faltantes
from Utils import nit as nits
from Querys.cliente import ClienteQuerys
from Models.cliente_model import ClienteModel
from Models.autorizacion_datos_model import AutorizacionDatosModel
from Models.lista_precios_model import ListaPreciosModel

CAMPOS = ["tipo_persona", "tipo_documento", "documento", "dv", "nombre", "correo", "telefono", "direccion", "municipio",
          "responsabilidad_fiscal", "lista_precios_id", "comprobante_preferido"]


def limpiar_documento(valor, tipo) -> str:
    """ Sin puntos, espacios ni guiones; los documentos numéricos solo con dígitos """
    texto = "".join(c for c in str(valor or "").upper() if c.isalnum())
    return "".join(c for c in texto if c.isdigit()) if tipo in ("CC", "NIT", "TI") else texto


class Cliente:
    """ Clientes (11-01) desde la caja (F4, F2-01 §5) y el módulo. "Consumidor final" es la venta sin cliente (RN-CLI-01).
        Las autorizaciones de datos son registros con evidencia y nunca se editan (RG-17, RN-CLI-02) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = ClienteQuerys(db, ctx)

    def opciones(self, data: dict):
        listas = self.querys.scoped(ListaPreciosModel).filter(ListaPreciosModel.activo.is_(True)).order_by(
            ListaPreciosModel.defecto.desc(), ListaPreciosModel.nombre).all()
        return self.tools.output(200, "Opciones de clientes.", {
            "tipos_documento": [{"codigo": k, "nombre": v} for k, v in TIPOS_DOCUMENTO.items()],
            "responsabilidades": [{"codigo": k, "nombre": v} for k, v in RESPONSABILIDADES.items()],
            "listas": [{"id": l.id, "nombre": l.nombre, "defecto": l.defecto} for l in listas],
        })

    # ---------- Consultar ----------

    def buscar(self, data: dict):
        """ Documento exacto (Enter en F4) o texto (nombre, documento o teléfono) """
        texto = clean_text(data.get("texto"))
        if data.get("documento"):
            tipo = data.get("tipo_documento")
            documento = limpiar_documento(data["documento"], tipo)
            filas = self.querys.por_documento(documento, tipo)
        elif texto and len(texto) >= 3:
            filas = self.querys.buscar_texto(texto)
        else:
            raise CustomException("Escribe el documento o al menos 3 letras del nombre.")
        return self.tools.output(200, "Clientes.", {"clientes": [self.ficha(c) for c in filas]})

    def get(self, data: dict):
        cliente = self.querys.get_own(ClienteModel, data["cliente_id"], "cliente")
        return self.tools.output(200, "Cliente.", self.ficha(cliente))

    def ficha(self, c: ClienteModel) -> dict:
        lista = self.db.get(ListaPreciosModel, c.lista_precios_id) if c.lista_precios_id else None
        ultima = self.querys.ultima_compra(c.id)
        autorizaciones = self.querys.autorizaciones(c.id)
        datos = {k: getattr(c, k) for k in CAMPOS}
        creditos = ServicioCreditos(self.db, self.ctx)
        resumen = creditos.resumen_clientes([c.id]).get(c.id, {"usado": 0, "estado": None})
        return {
            "id": c.id, **datos, "activo": c.activo, "lista": lista.nombre if lista else None, "cupo_credito": c.cupo_credito,
            "credito_usado": resumen["usado"], "en_mora": resumen["estado"] == "en_mora", "credito_estado": resumen["estado"],
            "credito_disponible": max(c.cupo_credito - resumen["usado"], 0), "saldo_favor": creditos.saldo_favor(c.id),
            "ultima_compra": {"fecha": ultima.finalizada_en, "total": ultima.total} if ultima else None,
            "compras": self.querys.compras(c.id), "formulas": self.formulas_de(c.id),
            "autoriza_comprobante": bool(autorizaciones.get("comprobante", {}).get("otorgada")),
            "autoriza_promociones": bool(autorizaciones.get("promociones", {}).get("otorgada")),
            "autorizaciones": autorizaciones,
            "faltan_factura": faltantes(datos, "factura"),
        }

    def detalle(self, data: dict):
        """ Panel del módulo Clientes (boceto 11): la ficha más compras del año, últimas compras y autorizaciones con fecha """
        from Models.venta_model import VentaModel
        from Models.documento_venta_model import DocumentoVentaModel
        cliente = self.querys.get_own(ClienteModel, data["cliente_id"], "cliente")
        hoy = fecha_local()
        inicio = datetime(hoy.year, 1, 1, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
        estados = ("finalizada", "con_devolucion")
        anio = self.querys.scoped(VentaModel).with_entities(func.count(VentaModel.id), func.coalesce(func.sum(VentaModel.total), 0)).filter(
            VentaModel.cliente_id == cliente.id, VentaModel.estado.in_(estados), VentaModel.finalizada_en >= inicio).first()
        ultimas = self.querys.scoped(VentaModel).filter(VentaModel.cliente_id == cliente.id, VentaModel.estado.in_(estados + ("anulada",))).order_by(
            VentaModel.finalizada_en.desc()).limit(8).all()
        documentos = {d.venta_id: numero_visible(d) for d in self.querys.scoped(DocumentoVentaModel).filter(
            DocumentoVentaModel.venta_id.in_([v.id for v in ultimas] or [None]), DocumentoVentaModel.documento_origen_id.is_(None)).all()}
        from Models.autorizacion_datos_model import AutorizacionDatosModel
        from Models.usuario_model import UsuarioModel
        historial = self.querys.scoped(AutorizacionDatosModel).filter(AutorizacionDatosModel.cliente_id == cliente.id).order_by(
            AutorizacionDatosModel.creado_en.desc()).limit(20).all()
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({h.usuario_id for h in historial} or {None})).all()}
        return self.tools.output(200, "Cliente.", {
            **self.ficha(cliente), "compras_anio": {"numero": anio[0], "total": int(anio[1])},
            "ultimas_compras": [{"id": v.id, "fecha": v.finalizada_en, "numero": documentos.get(v.id), "total": v.total, "estado": v.estado}
                                for v in ultimas],
            "historial_autorizaciones": [{"finalidad": h.finalidad, "otorgada": h.otorgada, "canal": h.canal, "fecha": h.creado_en,
                                          "usuario": usuarios.get(h.usuario_id)} for h in historial],
            "puede_ver_formulas": bool(self.ctx["permisos"].get("ver.datos_sensibles")),
        })

    def formulas(self, data: dict):
        """ Historial de fórmulas del cliente: solo regente y administrador (ver.datos_sensibles) y cada consulta queda en la
            auditoría (RN-CLI-03). No se descifra el paciente: es el historial de lo dispensado al cliente de la venta """
        from Models.venta_model import VentaModel
        from Models.formula_model import FormulaModel
        from Models.formula_linea_model import FormulaLineaModel
        from Models.medico_model import MedicoModel
        from Models.venta_linea_model import VentaLineaModel
        cliente = self.querys.get_own(ClienteModel, data["cliente_id"], "cliente")
        filas = self.querys.scoped(FormulaModel).join(VentaModel, VentaModel.id == FormulaModel.venta_id).join(
            MedicoModel, MedicoModel.id == FormulaModel.medico_id).with_entities(FormulaModel, VentaModel.finalizada_en, MedicoModel.nombre).filter(
            VentaModel.cliente_id == cliente.id).order_by(VentaModel.finalizada_en.desc()).limit(100).all()
        ids = [f.id for f, _, _ in filas]
        lineas = {}
        for fl, descripcion in self.querys.scoped(FormulaLineaModel).join(VentaLineaModel, VentaLineaModel.id == FormulaLineaModel.venta_linea_id).with_entities(
                FormulaLineaModel, VentaLineaModel.descripcion).filter(FormulaLineaModel.formula_id.in_(ids or [None])).all():
            lineas.setdefault(fl.formula_id, []).append({"producto": descripcion, "formulada": fl.formulada_unidades,
                                                         "dispensada": fl.dispensada_unidades, "parcial": fl.parcial, "controlado": fl.controlado})
        self.querys.audit("cliente.formulas.consultar", "cliente", cliente.id, despues={"formulas": len(filas)}, sensible=True, commit=True)
        return self.tools.output(200, "Fórmulas del cliente.", [{
            "id": f.id, "dispensada_en": fecha, "numero": f.numero, "expedida": f.fecha_expedicion, "entidad": f.entidad, "medico": medico,
            "lineas": lineas.get(f.id, []), "controlado": any(l["controlado"] for l in lineas.get(f.id, []))} for f, fecha, medico in filas])

    # ---------- Lista del módulo (boceto 11) ----------

    def list(self, data: dict):
        from Models.venta_model import VentaModel
        from Models.autorizacion_datos_model import AutorizacionDatosModel
        clientes = self.querys.scoped(ClienteModel).filter(ClienteModel.activo.is_(True) if not data.get("inactivos") else True).order_by(
            ClienteModel.nombre).limit(20000).all()
        ids = [c.id for c in clientes]
        listas = {l.id: l.nombre for l in self.querys.scoped(ListaPreciosModel).all()}
        ultima = dict(self.querys.scoped(VentaModel).with_entities(VentaModel.cliente_id, func.max(VentaModel.finalizada_en)).filter(
            VentaModel.cliente_id.isnot(None), VentaModel.estado.in_(("finalizada", "con_devolucion"))).group_by(VentaModel.cliente_id).all())
        vigentes = {}
        for a in self.querys.scoped(AutorizacionDatosModel).order_by(AutorizacionDatosModel.creado_en, AutorizacionDatosModel.id).all():
            vigentes.setdefault(a.cliente_id, {})[a.finalidad] = a.otorgada
        servicio = ServicioCreditos(self.db, self.ctx)
        creditos = servicio.resumen_clientes(ids)
        saldos = servicio.saldos_favor(ids)
        hoy = fecha_local()
        inicio_mes = datetime(hoy.year, hoy.month, 1, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
        activos_mes = self.querys.scoped(VentaModel).with_entities(func.count(func.distinct(VentaModel.cliente_id))).filter(
            VentaModel.cliente_id.isnot(None), VentaModel.estado.in_(("finalizada", "con_devolucion")), VentaModel.finalizada_en >= inicio_mes).scalar()

        filas = []
        for c in clientes:
            a = vigentes.get(c.id, {})
            datos = {k: getattr(c, k) for k in CAMPOS}
            incompletos = not c.telefono or bool(faltantes(datos, "factura"))
            credito = creditos.get(c.id, {"usado": 0, "estado": None})
            filas.append({
                "id": c.id, "nombre": c.nombre, "tipo_documento": c.tipo_documento, "documento": enmascarar(c.documento, 2, 3),
                "telefono": enmascarar(c.telefono, 3, 4) if c.telefono else None, "lista": listas.get(c.lista_precios_id) or "Público general",
                "ultima_compra": ultima.get(c.id), "credito_usado": credito["usado"], "cupo_credito": c.cupo_credito,
                "credito_estado": credito["estado"] if credito["usado"] else None,
                "credito_estado_nombre": NOMBRES_ESTADO.get(credito["estado"]) if credito["usado"] else None,
                "datos": "comprobante_y_promos" if a.get("comprobante") and a.get("promociones") else
                         "solo_comprobante" if a.get("comprobante") else "solo_promociones" if a.get("promociones") else "sin_autorizacion",
                "saldo_favor": saldos.get(c.id, 0), "incompletos": incompletos, "activo": c.activo,
                "_promos": bool(a.get("promociones")), "_alguna": bool(a.get("comprobante") or a.get("promociones")),
            })
        total = len(filas)
        indicadores = {
            "registrados": total, "con_autorizacion": sum(1 for f in filas if f["_alguna"]),
            "activos_mes": int(activos_mes or 0), "con_credito": sum(1 for f in filas if f["credito_usado"] > 0),
            "saldo_favor": sum(f["saldo_favor"] for f in filas),
            "promociones_pct": round(sum(1 for f in filas if f["_promos"]) * 100 / total) if total else 0,
        }
        texto = normalize_text(clean_text(data.get("q")) or "")
        if texto:
            digitos = "".join(ch for ch in texto if ch.isdigit())
            completos = {c.id: c for c in clientes}
            filas = [f for f in filas if texto in normalize_text(f["nombre"]) or (digitos and len(digitos) >= 3 and (
                digitos in (completos[f["id"]].documento or "") or digitos in (completos[f["id"]].telefono or "")))]
        filtro = data.get("filtro") or "todos"
        if filtro == "con_credito":
            filas = [f for f in filas if f["credito_usado"] > 0]
        elif filtro == "convenio":
            filas = [f for f in filas if f["lista"] == "Convenio empresa"]
        elif filtro == "promociones":
            filas = [f for f in filas if f["_promos"]]
        elif filtro == "incompletos":
            filas = [f for f in filas if f["incompletos"]]
        for f in filas:
            f.pop("_promos")
            f.pop("_alguna")
        return self.tools.output(200, "Clientes.", {"clientes": filas[:300], "total": len(filas), "indicadores": indicadores})

    def formulas_de(self, cliente_id) -> int:
        """ Solo la cantidad: el contenido de las fórmulas es dato sensible (RN-CLI-03) """
        from Models.venta_model import VentaModel
        try:
            from Models.formula_model import FormulaModel
        except ImportError:
            return 0
        return self.querys.scoped(FormulaModel).join(VentaModel, VentaModel.id == FormulaModel.venta_id).filter(
            VentaModel.cliente_id == cliente_id).count()

    # ---------- Guardar ----------

    def save(self, data: dict):
        cliente_id = como_uuid(data.get("cliente_id"))
        tipo = data["tipo_documento"]
        documento = limpiar_documento(data["documento"], tipo)
        if len(documento) < 3:
            raise CustomException("El número de documento no es válido.")
        persona = data.get("tipo_persona") or "natural"
        if persona == "juridica" and tipo not in ("NIT", "NIE"):
            raise CustomException("Una persona jurídica se identifica con NIT.")
        dv = data.get("dv")
        if tipo == "NIT":
            calculado = nits.digito_verificacion(documento)
            if dv in (None, ""):
                dv = calculado
            elif int(dv) != calculado:
                raise CustomException(f"El dígito de verificación del NIT {documento} es {calculado}, no {dv}.")
        else:
            dv = None
        telefono = "".join(c for c in str(data.get("telefono") or "") if c.isdigit()) or None
        if telefono and not 7 <= len(telefono) <= 12:
            raise CustomException("El teléfono debe tener entre 7 y 10 dígitos.")
        lista_id = como_uuid(data.get("lista_precios_id"))
        if lista_id:
            lista = self.querys.get_own(ListaPreciosModel, lista_id, "lista de precios")
            if not lista.activo:
                raise CustomException("Esa lista de precios está inactiva.")
        campos = {
            "tipo_persona": persona, "tipo_documento": tipo, "documento": documento, "dv": dv, "nombre": clean_text(data["nombre"]),
            "correo": (clean_text(data.get("correo")) or "").lower() or None, "telefono": telefono, "direccion": clean_text(data.get("direccion")),
            "municipio": clean_text(data.get("municipio")), "responsabilidad_fiscal": data.get("responsabilidad_fiscal") or None,
            "lista_precios_id": lista_id, "comprobante_preferido": data.get("comprobante_preferido") or None,
        }
        if "cupo_credito" in data and data["cupo_credito"] not in (None, ""):
            cupo = int(data["cupo_credito"])
            if cupo < 0:
                raise CustomException("El cupo no puede ser negativo.")
            actual = self.db.get(ClienteModel, cliente_id).cupo_credito if cliente_id and self.db.get(ClienteModel, cliente_id) else 0
            if cupo != actual:
                if not self.ctx["permisos"].get("clientes.cupo"):
                    raise CustomException("No tienes permiso para cambiar el cupo de crédito.", 403)
                campos["cupo_credito"] = cupo
        repetido = [c for c in self.querys.por_documento(documento, tipo) if c.id != cliente_id]
        if repetido:
            raise CustomException(f"Ya existe un cliente con {TIPOS_DOCUMENTO[tipo]} {documento}: {repetido[0].nombre}.", 409,
                                  {"codigo": "cliente_repetido", "cliente_id": str(repetido[0].id)})
        if cliente_id:
            cliente = self.querys.get_own(ClienteModel, cliente_id, "cliente", lock=True)
            antes = {**{k: getattr(cliente, k) for k in CAMPOS}, "cupo_credito": cliente.cupo_credito}
            for k, v in campos.items():
                setattr(cliente, k, v)
            self.db.flush()
            self.querys.audit("cliente.editar", "cliente", cliente.id, antes=antes, despues=campos, commit=False)
        else:
            cliente = ClienteModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
            self.db.add(cliente)
            self.db.flush()
            self.querys.audit("cliente.crear", "cliente", cliente.id, despues={"nombre": campos["nombre"], "tipo_documento": tipo}, commit=False)
        self.registrar_autorizaciones(cliente, data, nuevo=not cliente_id)
        self.db.commit()
        return self.tools.output(201 if not cliente_id else 200, "Cliente guardado.", self.ficha(cliente))

    def registrar_autorizaciones(self, cliente, data: dict, nuevo: bool):
        """ Una fila por cambio con quién, cuándo, terminal y canal (RG-17). Al crear se deja constancia de ambas """
        vigentes = {} if nuevo else self.querys.autorizaciones(cliente.id)
        terminal = (self.ctx.get("terminal") or {}).get("id") if self.ctx.get("terminal_verificada") else None
        for finalidad, clave in (("comprobante", "autoriza_comprobante"), ("promociones", "autoriza_promociones")):
            if clave not in data or data[clave] is None:
                continue
            valor = data[clave] is True
            if not nuevo and finalidad in vigentes and vigentes[finalidad]["otorgada"] == valor:
                continue
            if not nuevo and finalidad not in vigentes and not valor:
                continue
            self.db.add(AutorizacionDatosModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "cliente_id": cliente.id,
                                                "finalidad": finalidad, "otorgada": valor, "canal": "caja" if terminal else "modulo",
                                                "terminal_id": terminal, "usuario_id": self.ctx["usuario_id"]}))


def enmascarar(valor, inicio: int, fin: int) -> str:
    """ Documento y teléfono enmascarados en la tabla (boceto 11): 52•••904 """
    valor = str(valor or "")
    if len(valor) <= inicio + fin:
        return valor[:1] + "•••" if valor else ""
    return f"{valor[:inicio]}•••{valor[-fin:]}"
