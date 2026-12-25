"""
Migración asistida desde el sistema anterior (F4-01 tarea 8.1, ADR-047).

Un solo Excel con todas las hojas (proveedores, clientes, productos, inventario, saldos por cobrar y por pagar, bancos y los totales
de control). Dos pasos:

1. revisar: hace la carga completa dentro de una transacción que se deshace. Los errores que muestra son los que darían de verdad,
   también entre hojas (un lote de un producto que viene en el mismo archivo).
2. aplicar: la misma carga, ahora sí guardada. Es una sola transacción: si algo inesperado falla, no queda nada a medias.

Las filas con error no entran y salen en un único reporte. Lo que ya se cargó antes se reconoce y se omite: se puede corregir el
mismo archivo y subirlo otra vez. El archivo trae datos personales y deudas: se guarda cifrado en PRIVADO_DIR, nunca bajo /media.
"""
import secrets
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session
from Config.db import engine
from Utils import nit as nits, trabajos
from Utils.tools import Tools, CustomException, clean_text, normalize_text, nuevo_id, fecha_local
from Utils.archivos import generar_libro, generar_xlsx, leer_libro, leer_pesos, pesos_enteros, respuesta_archivo
from Utils.cartera import ServicioCartera
from Utils.cifrado import _fernet
from Utils.creditos import ServicioCreditos
from Utils.formulas import PRIVADO_DIR
from Utils.imagenes import decodificar
from Utils.inventario import ServicioInventario
from Querys.base import Querys
from Models.ajuste_model import AjusteModel
from Models.cartera_model import CuentaBancariaModel, CuentaPorPagarModel
from Models.cliente_model import ClienteModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.credito_model import CreditoModel
from Models.importacion_model import ImportacionModel
from Models.laboratorio_model import LaboratorioModel
from Models.producto_model import ProductoModel
from Models.proveedor_model import ProveedorModel
from Class.Cartera import Cartera
from Class.Cliente import limpiar_documento
from Class.Importacion import Importacion, CAMPOS as CAMPOS_PRODUCTOS, MAX_FILAS, SI, proponer, texto
from Class.ImportacionClientes import ImportacionClientes, CAMPOS as CAMPOS_CLIENTES
from Class.ImportacionInventario import ImportacionInventario, CAMPOS_INVENTARIO, leer_fecha
from Class.Producto import Producto, decimas
from Class.Proveedor import Proveedor
from Class.Ubicacion import Ubicacion

TIPO = "migracion"
MUESTRA_ERRORES = 200
# Lo que puede repetirse en otra fila del mismo producto (una por presentación); lo demás se hereda de la primera
PROPIOS_DE_LA_PRESENTACION = {"codigo", "presentacion", "factor", "precio"}

CAMPOS = {
    "proveedores": {
        "nit": ("NIT", True, ["nit", "documento", "identificacion"]),
        "nombre": ("Nombre", True, ["nombre", "proveedor", "razon social"]),
        "contacto": ("Contacto", False, ["contacto", "asesor"]),
        "telefono": ("Teléfono", False, ["telefono", "celular", "tel"]),
        "correo": ("Correo", False, ["correo", "email", "correo electronico"]),
        "plazo": ("Plazo en días", False, ["plazo en dias", "plazo", "dias de credito", "dias credito"]),
    },
    "clientes": CAMPOS_CLIENTES,
    "productos": {
        **CAMPOS_PRODUCTOS,
        "temp_min": ("Temperatura mínima", False, ["temperatura minima", "temp min", "temp minima"]),
        "temp_max": ("Temperatura máxima", False, ["temperatura maxima", "temp max", "temp maxima"]),
        "cum": ("CUM", False, ["cum", "codigo cum"]),
    },
    "inventario": {**CAMPOS_INVENTARIO, "ubicacion": (CAMPOS_INVENTARIO["ubicacion"][0], False, CAMPOS_INVENTARIO["ubicacion"][2])},
    "por_cobrar": {
        "documento": ("Documento del cliente", True, ["documento del cliente", "documento", "cedula", "nit", "identificacion"]),
        "numero": ("Factura o documento", True, ["factura o documento", "factura", "numero", "numero de factura", "credito"]),
        "fecha": ("Fecha", False, ["fecha", "fecha factura", "fecha de la venta"]),
        "vence": ("Vence", True, ["vence", "vencimiento", "fecha de vencimiento"]),
        "saldo": ("Saldo", True, ["saldo", "saldo pendiente", "debe", "valor"]),
    },
    "por_pagar": {
        "nit": ("NIT del proveedor", True, ["nit del proveedor", "nit", "documento", "proveedor"]),
        "factura": ("Factura", True, ["factura", "numero", "numero de factura", "documento factura"]),
        "fecha": ("Fecha de la factura", True, ["fecha de la factura", "fecha", "fecha factura"]),
        "vence": ("Vence", True, ["vence", "vencimiento", "fecha de vencimiento"]),
        "saldo": ("Saldo", True, ["saldo", "saldo pendiente", "debe", "valor"]),
    },
    "bancos": {
        "nombre": ("Cuenta", True, ["cuenta", "nombre", "nombre de la cuenta"]),
        "banco": ("Banco", False, ["banco", "entidad"]),
        "tipo": ("Tipo", False, ["tipo", "tipo de cuenta"]),
        "numero": ("Últimos 4 dígitos", False, ["ultimos 4 digitos", "numero", "termina en"]),
        "saldo": ("Saldo", True, ["saldo", "saldo inicial", "valor"]),
    },
    "totales": {
        "concepto": ("Concepto", True, ["concepto", "total"]),
        "valor": ("Valor en el sistema anterior", True, ["valor en el sistema anterior", "valor", "total sistema anterior"]),
    },
}
# clave: (nombre de la hoja, otros nombres con que se reconoce). El orden es el de carga
HOJAS = {
    "proveedores": ("Proveedores", ["proveedor"]), "clientes": ("Clientes", ["cliente"]),
    "productos": ("Productos", ["producto", "catalogo", "articulos"]), "inventario": ("Inventario", ["inventario inicial", "existencias", "lotes"]),
    "por_cobrar": ("Por cobrar", ["cartera por cobrar", "cuentas por cobrar", "creditos"]),
    "por_pagar": ("Por pagar", ["cartera por pagar", "cuentas por pagar"]), "bancos": ("Bancos", ["cuentas bancarias"]),
    "totales": ("Totales", ["totales de control", "control"]),
}
CUADRE = {"inventario_unidades": ("Unidades de inventario", "entero"), "inventario_costo": ("Inventario a costo", "dinero"),
          "por_cobrar": ("Por cobrar a clientes", "dinero"), "por_pagar": ("Por pagar a proveedores", "dinero"), "bancos": ("Saldo en bancos", "dinero")}
TIPOS_BANCO = {"ahorros": "ahorros", "cuenta de ahorros": "ahorros", "corriente": "corriente", "cuenta corriente": "corriente",
               "billetera": "billetera", "billetera digital": "billetera", "otra": "otra"}
LEEME = [
    ["Cómo se usa", "Llena las hojas que necesites y deja vacías las demás. No cambies los nombres de las hojas. Las columnas con * son obligatorias."],
    ["Cómo se usa", "Primero se revisa sin guardar nada. Corrige lo que diga el reporte de errores y sube el mismo archivo otra vez: lo que ya entró no se repite."],
    ["Proveedores", "NIT sin puntos, con o sin dígito de verificación. Ejemplo: 900123456-8 · Distribuidora Ejemplo S.A.S. · plazo 30."],
    ["Clientes", "Una fila por cliente. Tipo de documento: CC, CE, NIT, TI, PA, PEP o PPT. El tipo de cliente es el nombre de la lista de precios."],
    ["Clientes", "Escribe Sí en las autorizaciones solo si la droguería tiene la evidencia del cliente."],
    ["Productos", "Una fila por presentación. Si un producto se vende por caja y por unidad, repite el nombre y el laboratorio: caja con sus unidades (30) y "
                  "unidad con 1. Las demás columnas basta llenarlas en la primera fila."],
    ["Productos", "Principio activo con su concentración: «Ibuprofeno 400 mg». Si son varios, sepáralos con punto y coma."],
    ["Productos", "Tipo de venta: libre, fórmula o controlado. Un producto refrigerado necesita su temperatura mínima y máxima, según su etiqueta."],
    ["Inventario", "Una fila por lote. Cantidad: «2 cajas + 37 u» o el total en unidades. El costo es el de la presentación de compra (la caja)."],
    ["Inventario", "Si no escribes la ubicación, los refrigerados van a la nevera, los controlados al control especial y lo demás a la ubicación general."],
    ["Por cobrar", "Una fila por cada factura o crédito que el cliente debe, con lo que falta por pagar. El cliente debe estar en Clientes o ya creado."],
    ["Por pagar", "Una fila por factura pendiente con el proveedor, con lo que falta por pagar."],
    ["Bancos", "Saldo del extracto a la fecha del cambio de sistema. Tipo: ahorros, corriente, billetera u otra."],
    ["Totales", "Copia aquí los totales del sistema anterior. CloudFarma los compara con lo que cargó y muestra la diferencia."],
]


class ProductosMigracion(Importacion):
    CAMPOS = CAMPOS["productos"]


class InventarioMigracion(ImportacionInventario):
    CAMPOS = CAMPOS["inventario"]
    SUGERIR_UBICACION = True


class Hoja:
    """ Lo que pasó con cada fila de una hoja """

    def __init__(self, clave: str):
        self.clave, self.nombre = clave, HOJAS[clave][0]
        self.filas, self.nuevas, self.omitidas = 0, 0, 0
        self.errores, self.avisos = [], []  # (fila, columna, motivo)

    def error(self, fila, campo, motivo):
        self.errores.append((fila, CAMPOS[self.clave][campo][0] if campo in CAMPOS[self.clave] else campo or "", motivo))

    def aviso(self, fila, motivo):
        self.avisos.append((fila, "", motivo))

    def con_error(self) -> int:
        return len({fila for fila, _, _ in self.errores})

    def resumen(self) -> dict:
        return {"clave": self.clave, "nombre": self.nombre, "filas": self.filas, "nuevas": self.nuevas, "omitidas": self.omitidas,
                "con_error": self.con_error(), "avisos": len(self.avisos)}


class Carga:
    """ Una pasada completa del archivo sobre una sesión ya abierta. Cada fila se guarda en su propio punto de guardado """

    def __init__(self, db, ctx: dict, sede, avance=None):
        self.db, self.ctx, self.sede = db, ctx, sede
        self.querys = Querys(db, ctx)
        self.avance = avance or (lambda hechas, total: None)
        self.hojas, self.archivo, self.control, self.hechas, self.total = {}, {k: Decimal(0) for k in CUADRE}, {}, 0, 0

    def correr(self, libro: list):
        presentes, ajenas = self.reconocer(libro)
        self.total = sum(len(filas) for _, filas in presentes.values()) or 1
        for clave in HOJAS:
            if clave in presentes:
                titulos, filas = presentes[clave]
                hoja = self.hojas[clave] = Hoja(clave)
                hoja.filas = len(filas)
                mapeo = proponer(titulos, CAMPOS[clave])
                faltan = [t for c, (t, obligatorio, _) in CAMPOS[clave].items() if obligatorio and c not in mapeo.values()]
                if faltan:
                    hoja.errores += [(numero, ", ".join(faltan), "A la hoja le falta esa columna. Usa la plantilla.") for numero, _ in filas]
                elif filas:
                    getattr(self, clave)(hoja, titulos, filas, mapeo)
        return ajenas

    @staticmethod
    def reconocer(libro: list) -> tuple:
        presentes, ajenas = {}, []
        for nombre, titulos, filas in libro:
            normal = normalize_text(nombre)
            clave = next((c for c, (n, otros) in HOJAS.items() if normal in [normalize_text(n), *otros]), None)
            # La plantilla marca con * lo obligatorio
            if clave and clave not in presentes:
                presentes[clave] = ([str(t or "").replace("*", "").strip() for t in titulos], filas)
            elif normal != "leeme":
                ajenas.append(nombre)
        if not any(filas for clave, (_, filas) in presentes.items() if clave != "totales"):
            raise CustomException("El archivo no tiene datos en ninguna hoja conocida. Descarga la plantilla y no cambies los nombres de las hojas.")
        return presentes, ajenas

    def paso(self, cuantas=1):
        self.hechas += cuantas
        if self.hechas % 100 < cuantas:
            self.avance(self.hechas, self.total)

    def guardar(self, hoja: Hoja, fila, funcion):
        """ Cada commit libera el punto de guardado de la fila (la transacción de afuera sigue abierta) """
        try:
            funcion()
            self.db.commit()
            hoja.nuevas += 1
            return True
        except CustomException as error:
            self.db.rollback()
            hoja.error(fila, None, error.message)
            return False

    @staticmethod
    def valores(mapeo, fila) -> dict:
        return {campo: texto(fila[int(i)]) if int(i) < len(fila) else None for i, campo in mapeo.items()}

    # ---------- Hojas ----------

    def proveedores(self, hoja, titulos, filas, mapeo):
        servicio = Proveedor(self.db, self.ctx)
        existentes, vistos = {n for (n,) in self.querys.scoped(ProveedorModel).with_entities(ProveedorModel.nit).all()}, {}
        for numero, fila in filas:
            self.paso()
            v = self.valores(mapeo, fila)
            nit, dv = separar_nit(v.get("nit"))
            if nit in existentes:
                hoja.omitidas += 1
                continue
            antes = len(hoja.errores)
            if not nit:
                hoja.error(numero, "nit", "Falta el NIT.")
            elif nit in vistos:
                hoja.error(numero, "nit", f"Ese NIT ya viene en la fila {vistos[nit]}.")
            if not v.get("nombre"):
                hoja.error(numero, "nombre", "Falta el nombre.")
            plazo = v.get("plazo") or "0"
            if not plazo.isdigit():
                hoja.error(numero, "plazo", "El plazo debe ser un número de días.")
            if len(hoja.errores) == antes and self.guardar(hoja, numero, lambda: servicio.save({
                    "nit": nit, "dv": dv, "nombre": v["nombre"], "contacto": v.get("contacto"), "telefono": v.get("telefono"),
                    "correo": v.get("correo"), "plazo_dias": plazo})):
                vistos[nit] = numero

    def clientes(self, hoja, titulos, filas, mapeo):
        servicio = ImportacionClientes(self.db, self.ctx)
        validos, errores, repetidas, _ = servicio.revisar_filas(titulos, filas)
        hoja.omitidas = len(repetidas)
        hoja.errores += [(e["fila"], e["columna"], e["motivo"]) for e in errores if e["fila"] not in set(repetidas)]
        for v in validos:
            servicio.crear(v)
        self.db.commit()
        hoja.nuevas = len(validos)
        self.paso(len(filas))

    def productos(self, hoja, titulos, filas, mapeo):
        importador = ProductosMigracion(self.db, self.ctx)
        servicio = Producto(self.db, self.ctx)
        codigos = {c for (c,) in self.querys.scoped(CodigoBarrasModel).with_entities(CodigoBarrasModel.codigo).all()}
        laboratorios = {l.id: l.nombre for l in self.querys.scoped(LaboratorioModel).all()}
        nombres = {(normalize_text(n), normalize_text(laboratorios.get(lab)))
                   for n, lab in self.querys.scoped(ProductoModel).with_entities(ProductoModel.nombre, ProductoModel.laboratorio_id).all()}

        # Las filas con el mismo nombre y laboratorio son presentaciones de un producto
        grupos, indice = {}, {campo: int(i) for i, campo in mapeo.items()}
        for numero, fila in filas:
            v = self.valores(mapeo, fila)
            grupos.setdefault((normalize_text(v.get("nombre")), normalize_text(v.get("laboratorio"))) if v.get("nombre") else ("", numero), []).append((numero, list(fila), v))
        # Una segunda fila sin laboratorio es del único producto con ese nombre
        for llave in [k for k in grupos if k[0] and k[1] == ""]:
            otras = [k for k in grupos if k[0] == llave[0] and k[1]]
            if len(otras) == 1:
                grupos[otras[0]] = sorted(grupos[otras[0]] + grupos.pop(llave), key=lambda g: g[0])
        por_revisar, pendientes = [], []
        for llave, miembros in grupos.items():
            codigo_conocido = next((v["codigo"] for _, _, v in miembros if v.get("codigo") and "".join(v["codigo"].split()) in codigos), None)
            if codigo_conocido or llave in nombres:
                hoja.omitidas += len(miembros)
                self.paso(len(miembros))
                continue
            for campo, i in indice.items():
                primero = next((f[i] for _, f, _ in miembros if i < len(f) and f[i] not in (None, "")), None)
                for _, f, _ in miembros:
                    if campo not in PROPIOS_DE_LA_PRESENTACION and primero is not None:
                        f.extend([None] * (i + 1 - len(f)))
                        f[i] = f[i] if f[i] not in (None, "") else primero
            por_revisar += [(numero, f) for numero, f, _ in miembros]
            pendientes.append([numero for numero, _, _ in miembros])
        por_revisar.sort(key=lambda x: x[0])
        revisadas = {r["fila"]: r for r in importador.revisar(por_revisar, mapeo)}

        categorias = {}
        for numeros in pendientes:
            self.paso(len(numeros))
            miembros = [revisadas[n] for n in numeros]
            for r in miembros:
                extra = r["vista"]
                if normalize_text(extra.get("refrigerado")) in SI:
                    try:
                        minima, maxima = decimas(extra.get("temp_min"), "La temperatura mínima"), decimas(extra.get("temp_max"), "La temperatura máxima")
                    except CustomException as error:
                        r["errores"].append((CAMPOS["productos"]["temp_min"][0], error.message))
                    else:
                        if minima is None or maxima is None or minima >= maxima:
                            r["errores"].append((CAMPOS["productos"]["temp_min"][0],
                                                 "Un producto refrigerado necesita su temperatura mínima y máxima, como dice su etiqueta."))
            malas = [r for r in miembros if r["errores"]]
            for r in miembros:
                hoja.errores += [(r["fila"], columna, motivo) for columna, motivo in r["errores"]]
                if malas and r not in malas:
                    hoja.error(r["fila"], None, f"No entró porque otra presentación del mismo producto tiene un error (fila {malas[0]['fila']}).")
            if malas:
                continue
            for r in miembros:
                for aviso in r["advertencias"]:
                    if not aviso.startswith("Refrigerado"):
                        hoja.aviso(r["fila"], aviso)
            datos = juntar_presentaciones([r["datos"] for r in miembros], miembros[0]["vista"])
            try:
                importador.crear(servicio, datos, categorias)
                self.db.commit()
                hoja.nuevas += len(miembros)
            except CustomException as error:
                self.db.rollback()
                for r in miembros:
                    hoja.error(r["fila"], None, error.message)

    def inventario(self, hoja, titulos, filas, mapeo):
        importador = InventarioMigracion(self.db, {**self.ctx, "_sede": {"sede_id": self.sede.id}})
        servicio = ServicioInventario(self.db, self.ctx)
        try:
            limpio = importador.limpiar_mapeo(mapeo)
        except CustomException as error:
            hoja.errores += [(numero, "", error.message) for numero, _ in filas]
            return
        # Lo que ya entró como carga inicial (en otra subida o con el importador de Lotes) no se suma dos veces
        cargados = {(str(p), n, v, str(u)) for p, n, v, u in self.db.execute(text(
            "SELECT DISTINCT m.producto_id, l.numero, l.vence_en, m.ubicacion_id FROM movimiento_inventario m JOIN lote l ON l.id = m.lote_id "
            "WHERE m.empresa_id = :e AND m.sede_id = :s AND m.tipo = 'carga_inicial'"), {"e": self.ctx["empresa_id"], "s": self.sede.id}).all()}
        ajuste_id = None
        for r in importador.revisar(filas, limpio):
            self.paso()
            hoja.errores += [(r["fila"], columna, motivo) for columna, motivo in r["errores"]]
            if r["errores"]:
                continue
            d = r["datos"]
            self.archivo["inventario_unidades"] += d["unidades"]
            self.archivo["inventario_costo"] += Decimal(d["unidades"] * (d["costo_milesimas"] or 0)) / 1000
            producto = servicio.producto(d["producto_id"])
            lote = ((d["lote"] or "").upper(), d["vence_en"]) if producto.maneja_lote else ("SIN-LOTE", None)
            if (str(producto.id), *lote, str(d["ubicacion_id"])) in cargados:
                hoja.omitidas += 1
                continue
            for aviso in r["advertencias"]:
                hoja.aviso(r["fila"], aviso)
            if not ajuste_id:
                ajuste_id = nuevo_id()
                self.db.add(AjusteModel({"id": ajuste_id, "empresa_id": self.ctx["empresa_id"], "sede_id": self.sede.id, "tipo": "carga_inicial",
                                         "motivo_codigo": "carga_inicial", "observacion": "Migración del sistema anterior",
                                         "usuario_id": self.ctx["usuario_id"]}))
                self.db.commit()
            self.guardar(hoja, r["fila"], lambda: servicio.registrar_entrada(
                producto, servicio.lote(producto, d["lote"], d["vence_en"]), servicio.ubicacion(d["ubicacion_id"]), d["unidades"], "carga_inicial",
                "ajuste", ajuste_id, costo_milesimas=d["costo_milesimas"]))

    def saldo_y_fechas(self, hoja, numero, v, fecha_obligatoria: bool) -> tuple:
        saldo = pesos_enteros(v.get("saldo"))
        if saldo is None or saldo <= 0:
            hoja.error(numero, "saldo", f"El saldo «{v.get('saldo') or ''}» debe ser un valor en pesos mayor que cero.")
        fechas = []
        for campo, obligatoria in (("fecha", fecha_obligatoria), ("vence", True)):
            fecha = leer_fecha(v[campo]) if v.get(campo) else None
            if not fecha and (obligatoria or v.get(campo)):
                hoja.error(numero, campo, "La fecha debe ser AAAA-MM-DD o DD/MM/AAAA.")
            fechas.append(fecha)
        fecha, vence = fechas
        if fecha and fecha > fecha_local():
            hoja.error(numero, "fecha", "La fecha no puede ser futura.")
        if fecha and vence and vence < fecha:
            hoja.error(numero, "vence", "Vence antes de la fecha del documento.")
        return saldo, fecha, vence

    def por_cobrar(self, hoja, titulos, filas, mapeo):
        servicio = ServicioCreditos(self.db, self.ctx)
        clientes = {}
        for c in self.querys.scoped(ClienteModel).filter(ClienteModel.activo.is_(True)).all():
            clientes.setdefault(c.documento, []).append(c)
        self.saldos(hoja, filas, mapeo, "por_cobrar", False, "numero",
                    {(c, d) for c, d in self.querys.scoped(CreditoModel).filter(CreditoModel.documento_anterior.isnot(None)).with_entities(
                        CreditoModel.cliente_id, CreditoModel.documento_anterior).all()},
                    lambda v: self.cliente_de(clientes, v.get("documento")),
                    lambda dueno, documento, saldo, fecha, vence: servicio.crear_inicial(dueno.id, self.sede.id, documento, saldo, vence, fecha))

    def por_pagar(self, hoja, titulos, filas, mapeo):
        servicio = ServicioCartera(self.db, self.ctx)
        proveedores = {p.nit: p for p in self.querys.scoped(ProveedorModel).all()}
        self.saldos(hoja, filas, mapeo, "por_pagar", True, "factura",
                    {(p, f) for p, f in self.querys.scoped(CuentaPorPagarModel).filter(CuentaPorPagarModel.factura_anterior.isnot(None)).with_entities(
                        CuentaPorPagarModel.proveedor_id, CuentaPorPagarModel.factura_anterior).all()},
                    lambda v: (proveedores.get(separar_nit(v.get("nit"))[0]), "nit", f"No hay un proveedor con el NIT {v.get('nit') or ''}. Agrégalo en la hoja Proveedores."),
                    lambda dueno, factura, saldo, fecha, vence: servicio.crear_inicial(dueno.id, self.sede.id, factura, saldo, fecha, vence))

    @staticmethod
    def cliente_de(clientes, documento):
        encontrados = clientes.get(limpiar_documento(documento, None)) or clientes.get(separar_nit(documento)[0]) or []
        if len(encontrados) > 1:
            return None, "documento", f"Hay {len(encontrados)} clientes con el documento {documento}: registra ese saldo a mano."
        return (encontrados or [None])[0], "documento", f"No hay un cliente con el documento {documento or ''}. Agrégalo en la hoja Clientes."

    def saldos(self, hoja, filas, mapeo, total, fecha_obligatoria, campo_numero, cargados, buscar, crear):
        """ Por cobrar y por pagar: quién debe, qué documento, cuánto falta y cuándo vence """
        vistos = {}
        for numero, fila in filas:
            self.paso()
            v = self.valores(mapeo, fila)
            antes = len(hoja.errores)
            dueno, campo, motivo = buscar(v)
            if not dueno:
                hoja.error(numero, campo, motivo)
            documento = (v.get(campo_numero) or "").upper()
            if not documento:
                hoja.error(numero, campo_numero, "Falta el número del documento.")
            saldo, fecha, vence = self.saldo_y_fechas(hoja, numero, v, fecha_obligatoria)
            llave = (dueno.id, documento) if dueno else None
            if len(hoja.errores) == antes and llave in vistos:
                hoja.error(numero, campo_numero, f"Ese documento ya viene en la fila {vistos[llave]}.")
            if len(hoja.errores) > antes:
                continue
            vistos[llave] = numero
            self.archivo[total] += saldo
            if llave in cargados:
                hoja.omitidas += 1
            else:
                self.guardar(hoja, numero, lambda: crear(dueno, documento, saldo, fecha, vence))

    def bancos(self, hoja, titulos, filas, mapeo):
        servicio = Cartera(self.db, self.ctx)
        existentes = {n for (n,) in self.querys.scoped(CuentaBancariaModel).with_entities(CuentaBancariaModel.nombre).all()}
        vistos = {}
        for numero, fila in filas:
            self.paso()
            v = self.valores(mapeo, fila)
            nombre, saldo, antes = v.get("nombre"), pesos_enteros(v.get("saldo")), len(hoja.errores)
            tipo = TIPOS_BANCO.get(normalize_text(v.get("tipo") or "otra"))
            if not nombre:
                hoja.error(numero, "nombre", "Falta el nombre de la cuenta.")
            elif nombre in vistos:
                hoja.error(numero, "nombre", f"Esa cuenta ya viene en la fila {vistos[nombre]}.")
            if not tipo:
                hoja.error(numero, "tipo", "El tipo debe ser ahorros, corriente, billetera u otra.")
            if saldo is None:
                hoja.error(numero, "saldo", f"El saldo «{v.get('saldo') or ''}» no es un valor en pesos.")
            if len(hoja.errores) > antes:
                continue
            vistos[nombre] = numero
            self.archivo["bancos"] += saldo
            if nombre in existentes:
                hoja.omitidas += 1
            else:
                self.guardar(hoja, numero, lambda: servicio.guardar_cuenta({
                    "nombre": nombre, "banco": v.get("banco"), "tipo": tipo, "numero_final": v.get("numero"), "saldo_inicial": saldo,
                    "motivo": "Saldo inicial de la migración"}))

    def totales(self, hoja, titulos, filas, mapeo):
        nombres = {normalize_text(n): c for c, (n, _) in CUADRE.items()}
        for numero, fila in filas:
            self.paso()
            v = self.valores(mapeo, fila)
            clave = nombres.get(normalize_text(v.get("concepto")))
            if not clave:
                hoja.error(numero, "concepto", f"No se reconoce «{v.get('concepto') or ''}». Usa los conceptos de la plantilla.")
            elif v.get("valor"):
                valor = leer_pesos(v["valor"])
                if valor is None:
                    hoja.error(numero, "valor", f"«{v['valor']}» no es un número.")
                else:
                    self.control[clave] = valor
                    hoja.nuevas += 1

    # ---------- Cuadre ----------

    def cuadre(self) -> list:
        """ Lo que quedó en CloudFarma como saldo inicial frente al total del sistema anterior (o, si no lo dieron, al del archivo) """
        e = {"e": self.ctx["empresa_id"], "s": self.sede.id}
        unidades, costo = self.db.execute(text(
            "SELECT coalesce(sum(unidades), 0), coalesce(sum(unidades::numeric * costo_unitario_milesimas), 0) / 1000 FROM movimiento_inventario "
            "WHERE empresa_id = :e AND sede_id = :s AND tipo = 'carga_inicial'"), e).one()
        cargado = {
            "inventario_unidades": Decimal(unidades), "inventario_costo": Decimal(costo),
            "por_cobrar": Decimal(self.db.execute(text("SELECT coalesce(sum(total), 0) FROM credito WHERE empresa_id = :e AND sede_id = :s "
                                                       "AND documento_anterior IS NOT NULL"), e).scalar()),
            "por_pagar": Decimal(self.db.execute(text("SELECT coalesce(sum(valor), 0) FROM cuenta_por_pagar WHERE empresa_id = :e AND sede_id = :s "
                                                      "AND factura_anterior IS NOT NULL"), e).scalar()),
            "bancos": Decimal(self.db.execute(text("SELECT coalesce(sum(valor), 0) FROM movimiento_bancario WHERE empresa_id = :e "
                                                   "AND tipo = 'saldo_inicial'"), {"e": e["e"]}).scalar()),
        }
        filas = []
        for clave, (nombre, tipo) in CUADRE.items():
            esperado = self.control.get(clave, self.archivo[clave])
            if not esperado and not cargado[clave]:
                continue
            # El costo por unidad se guarda en milésimas de peso: se acepta solo lo que puede sumar ese redondeo
            margen = Decimal(unidades) / 2000 + 1 if clave == "inventario_costo" else 0
            diferencia = cargado[clave] - esperado
            filas.append({"clave": clave, "nombre": nombre, "tipo": tipo, "esperado": int(round(esperado)), "cargado": int(round(cargado[clave])),
                          "diferencia": int(round(diferencia)), "cuadra": abs(diferencia) <= margen,
                          "contra": "Sistema anterior" if clave in self.control else "Archivo"})
        return filas


class Migracion:

    def __init__(self, db, ctx: dict):
        self.db, self.ctx, self.tools = db, ctx, Tools()
        self.querys = Querys(db, ctx)

    def plantilla(self, data: dict):
        hojas = [("Léeme", ["Hoja", "Qué escribir"], LEEME)]
        for clave, (nombre, _) in HOJAS.items():
            filas = [[n, None] for n, _ in CUADRE.values()] if clave == "totales" else []
            hojas.append((nombre, [f"{t} *" if obligatorio else t for t, obligatorio, _ in CAMPOS[clave].values()], filas))
        return respuesta_archivo("migracion-cloudfarma", "xlsx", generar_libro(hojas))

    # ---------- Revisar y aplicar ----------

    def revisar(self, data: dict):
        nombre = clean_text(data.get("nombre_archivo")) or "migracion.xlsx"
        if not nombre.lower().endswith(".xlsx"):
            raise CustomException("La migración se sube en un Excel (.xlsx) con las hojas de la plantilla.")
        contenido = decodificar(data["archivo"], "El archivo")
        libro = leer_libro(contenido, MAX_FILAS)
        Carga.reconocer(libro)
        sede = Ubicacion(self.db, self.ctx).sede(data)
        importacion = ImportacionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "tipo": TIPO, "nombre_archivo": nombre[:120],
                                        "archivo_url": guardar_privado(contenido, self.ctx["empresa_id"]), "mapeo": {"sede_id": str(sede.id)},
                                        "estado": "cargado", "filas_total": sum(len(f) for _, _, f in libro), "creado_por": self.ctx["usuario_id"]})
        self.db.add(importacion)
        self.db.commit()
        return self.lanzar(importacion, data, "_revisar", "validando", "Revisando el archivo…")

    def aplicar(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "migración", lock=True)
        if importacion.tipo != TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        if importacion.trabajo:
            raise CustomException("Ya se está procesando este archivo.", 409)
        if importacion.estado != "validado":
            raise CustomException("Esta migración ya se aplicó." if importacion.estado == "aplicado" else "Primero revisa el archivo.", 409)
        if importacion.filas_error and data.get("con_errores") is not True:
            raise CustomException(f"Hay {importacion.filas_error} filas con error que no van a entrar. Confirma para cargar solo las correctas.", 409,
                                  {"codigo": "hay_errores"})
        return self.lanzar(importacion, data, "_aplicar", "aplicando", "Cargando los datos…")

    def lanzar(self, importacion, data, metodo, trabajo, mensaje):
        datos = {"importacion_id": str(importacion.id)}
        if data.get("segundo_plano") is False:
            self.db.commit()
            return getattr(self, metodo)(datos)
        importacion.trabajo, importacion.progreso, importacion.resultado = trabajo, 0, None
        self.db.commit()
        trabajos.lanzar(Migracion, self.ctx, metodo, datos, importacion.id)
        return self.tools.output(202, mensaje, {"importacion_id": importacion.id, "trabajo": trabajo})

    def _revisar(self, data):
        return self.correr(data, aplicar=False)

    def _aplicar(self, data):
        return self.correr(data, aplicar=True)

    def correr(self, data: dict, aplicar: bool):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "migración")
        importacion_id, revisados, archivo, sede_id = importacion.id, importacion.filas_error, importacion.archivo_url, importacion.mapeo["sede_id"]
        libro = leer_libro(leer_privado(archivo), MAX_FILAS)
        self.db.commit()
        conexion = engine.connect()
        externa = conexion.begin()
        # Todo lo que hagan las clases con commit() o rollback() queda en puntos de guardado dentro de la transacción de afuera
        db = Session(bind=conexion, autoflush=False, expire_on_commit=False, join_transaction_mode="create_savepoint")
        db.info.update(empresa_id=str(self.ctx["empresa_id"]), usuario_id=str(self.ctx["usuario_id"]))
        try:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:e, 8))"), {"e": f"migracion:{self.ctx['empresa_id']}"})
            db.commit()
            sede = Ubicacion(db, self.ctx).sede({"sede_id": sede_id})
            carga = Carga(db, self.ctx, sede, lambda hechas, total: trabajos.guardar_estado(self.ctx, importacion_id,
                                                                                            progreso=min(99, int(hechas * 100 / total))))
            ajenas = carga.correr(libro)
            db.commit()
            cuadre = carga.cuadre()
            errores = sum(h.con_error() for h in carga.hojas.values())
            if aplicar and errores > (revisados or 0):
                raise CustomException("Los datos cambiaron desde la revisión y ahora hay más filas con error. Revisa el archivo otra vez.", 409)
            nuevas = sum(h.nuevas for c, h in carga.hojas.items() if c != "totales")
            if aplicar:
                Querys(db, self.ctx).audit("plataforma.migracion.aplicar", "importacion", importacion_id, despues={
                    "sede": sede.nombre, "con_error": errores, **{h.nombre: h.nuevas for h in carga.hojas.values()}}, commit=False)
                db.commit()
                externa.commit()
            sede_nombre = sede.nombre
        finally:
            db.close()
            if externa.is_active:
                externa.rollback()
            conexion.close()

        detalle = [[h.nombre, fila, columna, motivo, "Error"] for h in carga.hojas.values() for fila, columna, motivo in sorted(h.errores)]
        detalle += [[h.nombre, fila, columna, motivo, "Aviso"] for h in carga.hojas.values() for fila, columna, motivo in sorted(h.avisos)]
        importacion = self.querys.get_own(ImportacionModel, importacion_id, "migración", lock=True)
        importacion.estado = "aplicado" if aplicar else "validado"
        importacion.filas_ok, importacion.filas_error = nuevas, errores
        importacion.errores_url = guardar_privado(generar_xlsx("Revisión", ["Hoja", "Fila", "Columna", "Motivo", "Tipo"], detalle),
                                                  self.ctx["empresa_id"]) if detalle else None
        self.db.commit()
        mensaje = f"Se cargaron {nuevas} filas." if aplicar else f"{nuevas} filas listas para cargar, {errores} con error."
        return self.tools.output(200, mensaje, {
            "importacion_id": importacion_id, "aplicada": aplicar, "sede": sede_nombre, "nuevas": nuevas, "con_error": errores,
            "hojas": [h.resumen() for h in carga.hojas.values()], "hojas_ignoradas": ajenas, "cuadre": cuadre,
            "detalle": [{"hoja": d[0], "fila": d[1], "columna": d[2], "motivo": d[3], "tipo": d[4]} for d in detalle[:MUESTRA_ERRORES]],
            "detalle_total": len(detalle)})

    # ---------- Consultas ----------

    def estado(self, data: dict):
        i = self.querys.get_own(ImportacionModel, data["importacion_id"], "migración")
        if i.tipo != TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        return self.tools.output(200, "Estado de la migración.", {"estado": i.estado, "trabajo": i.trabajo, "progreso": i.progreso,
                                                                  "resultado": i.resultado})

    def errores(self, data: dict):
        i = self.querys.get_own(ImportacionModel, data["importacion_id"], "migración")
        if i.tipo != TIPO or not i.errores_url:
            raise CustomException("Esa migración no tiene errores.", 404)
        return respuesta_archivo("migracion-errores", "xlsx", leer_privado(i.errores_url))

    def list(self, data: dict):
        filas = self.querys.scoped(ImportacionModel).filter(ImportacionModel.tipo == TIPO).order_by(ImportacionModel.creado_en.desc()).limit(20).all()
        return self.tools.output(200, "Migraciones.", [{
            "id": i.id, "nombre_archivo": i.nombre_archivo, "estado": i.estado, "trabajo": i.trabajo, "filas_ok": i.filas_ok,
            "filas_error": i.filas_error, "tiene_errores": bool(i.errores_url), "creado_en": i.creado_en} for i in filas])


def separar_nit(valor) -> tuple:
    """ «900.123.456-8» y «9001234568» son el NIT 900123456 con dígito 8. El dígito solo se separa si viene con guion o si cuadra """
    crudo = str(valor or "").strip()
    if "-" in crudo:
        numero, dv = crudo.rsplit("-", 1)
        return nits.limpiar(numero), dv.strip() if dv.strip().isdigit() else None
    numero = nits.limpiar(crudo)
    if len(numero) == 10 and nits.valido(numero[:-1], numero[-1]):
        return numero[:-1], numero[-1]
    return numero, None


def juntar_presentaciones(filas: list, vista: dict) -> dict:
    """ Un producto con todas sus presentaciones. Si se vende por unidad y por caja, la mayor es la caja que se abre """
    datos = dict(filas[0])
    presentaciones = [dict(f["presentaciones"][0]) for f in filas]
    mayor = max(presentaciones, key=lambda p: p["factor"])
    mayor["es_compra"] = True
    if mayor["factor"] > 1 and any(p["factor"] == 1 for p in presentaciones):
        datos["fraccionable"], mayor["cerrada"] = True, True
    datos["presentaciones"] = presentaciones
    datos["cum"] = vista.get("cum")
    if datos["cum"]:
        mayor["cum_reporte"] = True
    if datos.get("_refrigerado_texto"):
        datos.update(refrigerado=True, temp_min=vista.get("temp_min"), temp_max=vista.get("temp_max"))
    return datos


def guardar_privado(contenido: bytes, empresa_id) -> str:
    relativa = f"migraciones/{empresa_id}/{secrets.token_urlsafe(18)}.bin"
    destino = PRIVADO_DIR / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(_fernet().encrypt(contenido))
    return relativa


def leer_privado(relativa: str) -> bytes:
    archivo = (PRIVADO_DIR / (relativa or "")).resolve()
    if not relativa or not archivo.is_relative_to(PRIVADO_DIR.resolve()) or not archivo.exists():
        raise CustomException("El archivo de la migración ya no está. Súbelo otra vez.", 404)
    return _fernet().decrypt(archivo.read_bytes())
