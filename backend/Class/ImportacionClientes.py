"""
Importación de clientes desde Excel o CSV (11-01, F3-01 3.1), como la de productos pero en un paso:

1. revisar: lee el archivo, relaciona columnas por nombre y devuelve cuántas filas entran y los errores (fila, columna, motivo).
2. aplicar: crea solo las filas correctas en una transacción. Las repetidas (mismo documento) se reportan y no se tocan.

Las autorizaciones de datos que traiga el archivo quedan con canal «importacion» (evidencia de la droguería). El cupo
solo se importa si quien importa puede asignar cupos (clientes.cupo).
"""
from Utils.tools import Tools, CustomException, clean_text, normalize_text, nuevo_id
from Utils.archivos import leer_tabla, pesos_enteros, generar_xlsx, respuesta_archivo
from Utils.imagenes import decodificar
from Utils.clientes import TIPOS_DOCUMENTO
from Utils import nit as nits
from Querys.cliente import ClienteQuerys
from Models.cliente_model import ClienteModel
from Models.autorizacion_datos_model import AutorizacionDatosModel
from Models.lista_precios_model import ListaPreciosModel
from Class.Importacion import proponer, texto, SI
from Class.Cliente import limpiar_documento

MAX_FILAS = 5000
# campo: (título en la plantilla, obligatorio, sinónimos)
CAMPOS = {
    "tipo_documento": ("Tipo de documento", False, ["tipo de documento", "tipo documento", "tipo doc", "tipo"]),
    "documento": ("Documento", True, ["documento", "cedula", "nit", "numero de documento", "identificacion", "cc"]),
    "nombre": ("Nombre", True, ["nombre", "nombres", "cliente", "razon social", "nombre completo"]),
    "telefono": ("Teléfono", False, ["telefono", "celular", "movil", "whatsapp", "tel"]),
    "correo": ("Correo", False, ["correo", "email", "e mail", "correo electronico", "mail"]),
    "direccion": ("Dirección", False, ["direccion", "dir"]),
    "municipio": ("Municipio", False, ["municipio", "ciudad"]),
    "tipo_cliente": ("Tipo de cliente", False, ["tipo de cliente", "lista de precios", "lista", "convenio"]),
    "cupo": ("Cupo de crédito", False, ["cupo de credito", "cupo", "credito"]),
    "autoriza_comprobante": ("Autoriza comprobante digital", False, ["autoriza comprobante digital", "autoriza comprobante", "comprobante"]),
    "autoriza_promociones": ("Autoriza promociones", False, ["autoriza promociones", "promociones", "publicidad"]),
}
NO = {"no", "n", "0", "false", "falso"}
TIPOS_TEXTO = {normalize_text(v): k for k, v in TIPOS_DOCUMENTO.items()} | {k.lower(): k for k in TIPOS_DOCUMENTO} | {"cedula": "CC"}


class ImportacionClientes:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = ClienteQuerys(db, ctx)

    def plantilla(self, data: dict):
        titulos = [t for t, _, _ in CAMPOS.values()]
        ejemplos = [["CC", "52381904", "María Rodríguez Pérez", "3104821190", "maria@correo.com", "Calle 10 # 4-21", "Medellín", "Adulto mayor",
                     "300000", "Sí", "No"],
                    ["NIT", "900482117", "Hogar Los Almendros S.A.S.", "6044482210", "", "Cra 43 # 12-50", "Medellín", "Convenio empresa",
                     "2000000", "Sí", "Sí"]]
        return respuesta_archivo("plantilla-clientes", "xlsx", generar_xlsx("Clientes", titulos, ejemplos))

    def revisar(self, data: dict):
        return self.tools.output(200, "Archivo revisado.", self.procesar(data, aplicar=False))

    def aplicar(self, data: dict):
        resultado = self.procesar(data, aplicar=True)
        mensaje = f"{resultado['creados']} cliente{'s' if resultado['creados'] != 1 else ''} importado{'s' if resultado['creados'] != 1 else ''}."
        return self.tools.output(201, mensaje, resultado)

    def procesar(self, data: dict, aplicar: bool) -> dict:
        nombre = str(data.get("nombre") or "")
        formato = "xlsx" if nombre.lower().endswith(".xlsx") else "csv"
        titulos, filas = leer_tabla(decodificar(data.get("archivo"), "El archivo"), formato, MAX_FILAS)
        validos, errores, _, mapeo = self.revisar_filas(titulos, filas)
        creados = 0
        if aplicar:
            if not validos:
                raise CustomException("No hay filas correctas para importar. Revisa los errores.", 409, {"errores": errores[:500]})
            for v in validos:
                self.crear(v)
                creados += 1
            self.querys.audit("cliente.importar", "cliente", None, despues={"archivo": clean_text(nombre)[:120], "creados": creados,
                                                                            "con_error": len({e["fila"] for e in errores})}, commit=False)
            self.db.commit()
        return {"filas": len(filas), "correctas": len(validos) if not aplicar else creados, "creados": creados,
                "con_error": len({e["fila"] for e in errores}), "errores": errores[:500],
                "columnas": {CAMPOS[c][0]: str(titulos[i]) for i, c in mapeo.items()},
                "vista": [{k: v for k, v in x.items() if not k.startswith("_") and k not in ("lista_precios_id",)} for x in validos[:20]]
                if not aplicar else []}

    def crear(self, v: dict):
        cliente = ClienteModel({**v, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
        self.db.add(cliente)
        self.db.flush()
        for finalidad, otorgada in v["_autorizaciones"].items():
            self.db.add(AutorizacionDatosModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "cliente_id": cliente.id,
                                                "finalidad": finalidad, "otorgada": otorgada, "canal": "importacion",
                                                "usuario_id": self.ctx["usuario_id"]}))
        return cliente

    def revisar_filas(self, titulos: list, filas: list) -> tuple:
        """ (clientes por crear, errores, filas de clientes que ya existen, columnas relacionadas) """
        mapeo = {int(k): v for k, v in proponer(titulos, CAMPOS).items()}
        faltan = [CAMPOS[c][0] for c, (_, obligatorio, _) in CAMPOS.items() if obligatorio and c not in mapeo.values()]
        if faltan:
            raise CustomException(f"Al archivo le falta la columna {', '.join(faltan)}. Usa la plantilla.")
        listas = {normalize_text(l.nombre): l for l in self.querys.scoped(ListaPreciosModel).filter(ListaPreciosModel.activo.is_(True)).all()}
        existentes = {(c.tipo_documento, c.documento) for c in self.querys.scoped(ClienteModel).with_entities(
            ClienteModel.tipo_documento, ClienteModel.documento).all()}
        puede_cupo = bool(self.ctx["permisos"].get("clientes.cupo"))
        errores, validos, vistos, repetidas = [], [], set(), []
        for numero, fila in filas:
            valores = {campo: texto(fila[i]) if i < len(fila) else None for i, campo in mapeo.items()}
            fila_errores = []

            def error(campo, motivo):
                fila_errores.append({"fila": numero, "columna": CAMPOS[campo][0], "motivo": motivo})

            tipo = TIPOS_TEXTO.get(normalize_text(valores.get("tipo_documento") or "cc"))
            if not tipo:
                error("tipo_documento", f"«{valores.get('tipo_documento')}» no es un tipo de documento conocido (CC, CE, NIT, TI, PA, PEP, PPT).")
                tipo = "CC"
            documento = limpiar_documento(valores.get("documento"), tipo)
            dv = None
            if tipo == "NIT" and documento and len(documento) >= 10 and nits.valido(documento[:-1], int(documento[-1])):
                documento = documento[:-1]  # venía con el dígito de verificación pegado
            if len(documento) < 3 or len(documento) > 20:
                error("documento", "Falta el documento o no es válido.")
            elif tipo == "NIT":
                dv = nits.digito_verificacion(documento)
            nombre_cliente = clean_text(valores.get("nombre"))
            if not nombre_cliente or len(nombre_cliente) < 2:
                error("nombre", "Falta el nombre.")
            telefono = "".join(ch for ch in str(valores.get("telefono") or "") if ch.isdigit()) or None
            if telefono and not 7 <= len(telefono) <= 12:
                error("telefono", "El teléfono debe tener entre 7 y 10 dígitos.")
            correo = (valores.get("correo") or "").strip().lower() or None
            if correo and ("@" not in correo or "." not in correo.split("@")[-1]):
                error("correo", f"«{correo}» no parece un correo.")
            lista = None
            if valores.get("tipo_cliente"):
                lista = listas.get(normalize_text(valores["tipo_cliente"]))
                if not lista:
                    error("tipo_cliente", f"No existe el tipo de cliente «{valores['tipo_cliente']}».")
            cupo = 0
            if valores.get("cupo"):
                valor_cupo = pesos_enteros(valores["cupo"])
                if valor_cupo is None or valor_cupo < 0:
                    error("cupo", "El cupo debe ser un valor en pesos.")
                elif not puede_cupo:
                    error("cupo", "No tienes permiso para asignar cupos: deja la columna vacía.")
                else:
                    cupo = valor_cupo
            autorizaciones = {}
            for campo, finalidad in (("autoriza_comprobante", "comprobante"), ("autoriza_promociones", "promociones")):
                valor = normalize_text(valores.get(campo) or "")
                if valor in SI:
                    autorizaciones[finalidad] = True
                elif valor and valor not in NO:
                    error(campo, "Escribe Sí o No.")
            clave = (tipo, documento)
            if not fila_errores and clave in existentes:
                error("documento", "Ya existe un cliente con ese documento: no se modifica.")
                repetidas.append(numero)
            elif not fila_errores and clave in vistos:
                error("documento", "Ese documento está repetido en el archivo.")
            if fila_errores:
                errores += fila_errores
                continue
            vistos.add(clave)
            validos.append({"tipo_documento": tipo, "documento": documento, "dv": dv, "nombre": nombre_cliente, "telefono": telefono,
                            "correo": correo, "direccion": clean_text(valores.get("direccion")), "municipio": clean_text(valores.get("municipio")),
                            "tipo_persona": "juridica" if tipo in ("NIT", "NIE") and len(documento) >= 9 and documento[0] in "89" else "natural",
                            "lista_precios_id": lista.id if lista else None, "cupo_credito": cupo, "_autorizaciones": autorizaciones})
        return validos, errores, repetidas, mapeo
