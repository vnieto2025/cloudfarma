from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id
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
        return {
            "id": c.id, **datos, "activo": c.activo, "lista": lista.nombre if lista else None, "cupo_credito": c.cupo_credito,
            "credito_usado": 0, "en_mora": False,  # llegan con el módulo de Créditos (11-02)
            "ultima_compra": {"fecha": ultima.finalizada_en, "total": ultima.total} if ultima else None,
            "compras": self.querys.compras(c.id), "formulas": self.formulas_de(c.id),
            "autoriza_comprobante": bool(autorizaciones.get("comprobante", {}).get("otorgada")),
            "autoriza_promociones": bool(autorizaciones.get("promociones", {}).get("otorgada")),
            "autorizaciones": autorizaciones,
            "faltan_factura": faltantes(datos, "factura"),
        }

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
        repetido = [c for c in self.querys.por_documento(documento, tipo) if c.id != cliente_id]
        if repetido:
            raise CustomException(f"Ya existe un cliente con {TIPOS_DOCUMENTO[tipo]} {documento}: {repetido[0].nombre}.", 409,
                                  {"codigo": "cliente_repetido", "cliente_id": str(repetido[0].id)})
        if cliente_id:
            cliente = self.querys.get_own(ClienteModel, cliente_id, "cliente", lock=True)
            antes = {k: getattr(cliente, k) for k in CAMPOS}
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
