"""
Importación de productos con asistente (F1-03 §8, RN-PRO-07).

1. cargar: Excel (.xlsx) o CSV (separador detectado), hasta 20.000 filas; propone la relación de columnas por nombre.
2. validar: con la relación elegida revisa todo el archivo (códigos, números, presentaciones, categorías…) y deja
   un archivo de errores con fila, columna y motivo en lenguaje claro. Muestra las primeras 50 filas como quedarían.
3. aplicar: solo las correctas (o todo o nada), en lotes de 500 filas por transacción; cada fila en su propio
   punto de guardado, así una fila que falle al final no tumba el lote. Todo queda en `importacion` y en la auditoría.
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from Utils.tools import Tools, CustomException, clean_text, normalize_text, nuevo_id
from Utils.archivos import leer_tabla, pesos_enteros, generar_csv, generar_xlsx, respuesta_archivo
from Utils.imagenes import decodificar, guardar_bytes, ruta_segura
from Utils import codigos as cods
from Querys.catalogo import CatalogoQuerys
from Models.importacion_model import ImportacionModel
from Models.categoria_model import CategoriaModel, GRUPOS_MEDICAMENTO
from Models.laboratorio_model import LaboratorioModel
from Models.impuesto_model import ImpuestoModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.producto_model import FORMAS
from Models.producto_principio_model import UNIDADES_CONCENTRACION
from Class.Producto import Producto
from Utils import trabajos

MAX_FILAS = 20000
# Más filas que esto se procesan en segundo plano con progreso
UMBRAL_SEGUNDO_PLANO = 1000
LOTE = 500
VISTA = 50

# campo: (título en la plantilla, obligatorio, sinónimos para relacionar columnas)
CAMPOS = {
    "codigo": ("Código de barras", False, ["codigo", "codigo de barras", "ean", "barras", "cod barras", "gtin"]),
    "nombre": ("Nombre", True, ["nombre", "producto", "descripcion", "nombre comercial", "articulo"]),
    "principios": ("Principio activo", False, ["principio activo", "principio", "principios", "molecula", "generico"]),
    "forma": ("Forma farmacéutica", False, ["forma", "forma farmaceutica", "presentacion farmaceutica"]),
    "laboratorio": ("Laboratorio", False, ["laboratorio", "lab", "fabricante", "marca"]),
    "categoria": ("Categoría", False, ["categoria", "grupo", "linea", "familia"]),
    "tipo_venta": ("Tipo de venta", False, ["tipo de venta", "venta", "condicion de venta"]),
    "registro_invima": ("Registro INVIMA", False, ["registro invima", "invima", "registro sanitario", "registro"]),
    "invima_vence": ("Vence registro", False, ["vence registro", "vencimiento invima", "vence invima", "vigencia registro"]),
    "presentacion": ("Presentación", False, ["presentacion", "empaque", "unidad de venta"]),
    "factor": ("Unidades por presentación", False, ["unidades por presentacion", "factor", "unidades", "contenido", "cantidad por caja"]),
    "precio": ("Precio de venta", False, ["precio de venta", "precio", "pvp", "valor venta", "precio publico"]),
    "impuesto": ("Impuesto", False, ["impuesto", "iva", "tarifa iva"]),
    "refrigerado": ("Refrigerado", False, ["refrigerado", "cadena de frio", "nevera"]),
}
TIPOS_VENTA_TEXTO = {"libre": "libre", "venta libre": "libre", "otc": "libre", "formula": "formula", "con formula": "formula",
                     "bajo formula": "formula", "formula medica": "formula", "controlado": "controlado", "control especial": "controlado"}
SI = {"si", "s", "x", "1", "true", "verdadero"}
PRINCIPIO = re.compile(r"^\s*(.+?)\s+([\d.,]+)\s*([a-zA-Zµ%/0-9]+)\s*$")


def proponer(columnas: list, campos: dict = None) -> dict:
    """ Relación columna del archivo → campo, por similitud de nombres """
    campos = campos or CAMPOS
    mapeo = {}
    for indice, titulo in enumerate(columnas):
        texto = normalize_text(titulo)
        for campo, (_, _, sinonimos) in campos.items():
            if campo not in mapeo.values() and (texto in sinonimos or any(texto == normalize_text(s) for s in sinonimos)):
                mapeo[str(indice)] = campo
                break
    return mapeo


def texto(valor):
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    elif isinstance(valor, float):
        # Con coma decimal: el punto de «8900.5» se leería como separador de miles
        valor = f"{valor:.2f}".replace(".", ",")
    return clean_text(str(valor))


class Importacion:

    TIPO = "productos"
    CAMPOS = CAMPOS

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CatalogoQuerys(db, ctx)

    def plantilla(self, data: dict):
        titulos = [titulo for titulo, _, _ in CAMPOS.values()]
        ejemplos = [
            ["7702001000012", "Ibuprofeno 400 mg tableta", "Ibuprofeno 400 mg", "tableta", "Lab. Ejemplo", "Populares", "libre",
             "INVIMA 2020M-000000", "2030-12-31", "Caja x10", 10, 6900, "Excluido", "no"],
            ["", "Protector solar FPS 50", "", "", "Lab. Ejemplo", "Cuidado personal", "libre", "", "", "Tubo 60 g", 1, 38500, "IVA 19 %", "no"],
        ]
        return respuesta_archivo("plantilla-productos", "xlsx", generar_xlsx("Productos", titulos, ejemplos))

    def cargar(self, data: dict):
        nombre = clean_text(data.get("nombre_archivo")) or "archivo"
        formato = "xlsx" if nombre.lower().endswith(".xlsx") else "csv"
        contenido = decodificar(data["archivo"], "El archivo")
        columnas, filas = leer_tabla(contenido, formato, MAX_FILAS)
        ruta = guardar_bytes(contenido, self.ctx["empresa_id"], "importaciones", formato)
        importacion = ImportacionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "tipo": self.TIPO, "archivo_url": ruta,
                                        "nombre_archivo": nombre, "estado": "cargado", "filas_total": len(filas),
                                        "creado_por": self.ctx["usuario_id"]})
        self.db.add(importacion)
        self.querys.audit("catalogo.importacion.cargar", "importacion", importacion.id, despues={"archivo": nombre, "filas": len(filas)}, commit=False)
        self.db.commit()
        return self.tools.output(201, f"Archivo cargado: {len(filas)} filas.", {
            "id": importacion.id, "columnas": [texto(c) or f"Columna {i + 1}" for i, c in enumerate(columnas)],
            "mapeo": proponer(columnas, self.CAMPOS), "muestra": [[texto(v) for v in fila] for _, fila in filas[:5]], "filas_total": len(filas),
            "campos": [{"campo": c, "titulo": t, "obligatorio": o} for c, (t, o, _) in self.CAMPOS.items()],
        })

    def leer(self, importacion):
        archivo = ruta_segura(importacion.archivo_url)
        formato = "xlsx" if importacion.archivo_url.endswith(".xlsx") else "csv"
        return leer_tabla(archivo.read_bytes(), formato, MAX_FILAS)[1]

    def en_segundo_plano(self, data: dict, metodo: str, trabajo: str, mensaje: str):
        """ Archivos grandes (o si se pide): responde 202 y el trabajo sigue en un hilo con su progreso """
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación", lock=True)
        if importacion.tipo != self.TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        if importacion.trabajo:
            raise CustomException("Ya se está procesando este archivo.", 409)
        grande = (importacion.filas_total or 0) > UMBRAL_SEGUNDO_PLANO
        if not data.get("segundo_plano", grande):
            self.db.rollback()
            return None
        importacion.trabajo, importacion.progreso, importacion.resultado = trabajo, 0, None
        self.db.commit()
        trabajos.lanzar(type(self), self.ctx, metodo, {k: v for k, v in data.items() if k != "segundo_plano"}, importacion.id)
        return self.tools.output(202, mensaje, {"trabajo": trabajo, "importacion_id": importacion.id})

    def estado(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación")
        return self.tools.output(200, "Estado de la importación.", {"estado": importacion.estado, "trabajo": importacion.trabajo,
                                                                    "progreso": importacion.progreso, "resultado": importacion.resultado})

    def progreso(self, importacion_id, hechas: int, total: int):
        trabajos.guardar_estado(self.ctx, importacion_id, progreso=min(99, int(hechas * 100 / max(total, 1))))

    def validar(self, data: dict):
        return self.en_segundo_plano(data, "_validar_sync", "validando", "Revisando el archivo…") or self._validar_sync(data)

    def aplicar(self, data: dict):
        return self.en_segundo_plano(data, "_aplicar_sync", "aplicando", "Importando…") or self._aplicar_sync(data)

    def _validar_sync(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación", lock=True)
        if importacion.tipo != self.TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        if importacion.estado == "aplicado":
            raise CustomException("Esta importación ya se aplicó.")
        mapeo = self.limpiar_mapeo(data.get("mapeo") or {})
        resultados = self.revisar(self.leer(importacion), mapeo)
        errores = [r for r in resultados if r["errores"]]
        advertencias = [r for r in resultados if not r["errores"] and r["advertencias"]]
        filas_error = [(r["fila"], columna, motivo) for r in errores for columna, motivo in r["errores"]]
        importacion.mapeo = mapeo
        importacion.estado = "validado"
        importacion.filas_ok = len(resultados) - len(errores)
        importacion.filas_error = len(errores)
        importacion.errores_url = guardar_bytes(generar_csv(["Fila", "Columna", "Motivo"], filas_error), self.ctx["empresa_id"],
                                                "importaciones", "csv") if filas_error else None
        nuevas = sorted({r["categoria_nueva"] for r in resultados if r.get("categoria_nueva")} |
                        {r["laboratorio_nuevo"] for r in resultados if r.get("laboratorio_nuevo")})
        self.db.commit()
        return self.tools.output(200, f"{importacion.filas_ok} filas correctas, {len(errores)} con error.", {
            "total": len(resultados), "correctas": importacion.filas_ok, "con_advertencia": len(advertencias), "con_error": len(errores),
            "errores_url": importacion.errores_url, "se_crearan": nuevas,
            "vista_previa": [{"fila": r["fila"], "datos": r["vista"], "errores": [m for _, m in r["errores"]],
                              "advertencias": r["advertencias"]} for r in resultados[:VISTA]],
        })

    def limpiar_mapeo(self, mapeo: dict) -> dict:
        limpio = {str(k): v for k, v in mapeo.items() if v in self.CAMPOS}
        if len(set(limpio.values())) != len(limpio):
            raise CustomException("Dos columnas no pueden ir al mismo campo.")
        faltan = [self.CAMPOS[c][0] for c, (_, obligatorio, _) in self.CAMPOS.items() if obligatorio and c not in limpio.values()]
        if faltan:
            raise CustomException(f"Relaciona la columna obligatoria: {', '.join(faltan)}.")
        return limpio

    def revisar(self, filas: list, mapeo: dict) -> list:
        categorias = {normalize_text(c.nombre): c for c in self.querys.scoped(CategoriaModel).filter(CategoriaModel.activo.is_(True)).all()}
        impuestos = {normalize_text(i.nombre): i for i in self.querys.scoped(ImpuestoModel).filter(ImpuestoModel.activo.is_(True)).all()}
        existentes = {c for (c,) in self.querys.scoped(CodigoBarrasModel).with_entities(CodigoBarrasModel.codigo).all()}
        vistos = {}
        laboratorios_existentes = {normalize_text(lab.nombre) for lab in self.querys.scoped(LaboratorioModel).all()}
        resultados = []
        for numero, valores in filas:
            fila = {campo: texto(valores[int(i)]) if int(i) < len(valores) else None for i, campo in mapeo.items()}
            errores, advertencias = [], []
            r = {"fila": numero, "errores": errores, "advertencias": advertencias, "datos": None, "vista": fila}

            def falla(campo, motivo):
                errores.append((CAMPOS[campo][0], motivo))
            if not fila.get("nombre") or not 3 <= len(fila["nombre"]) <= 120:
                falla("nombre", "El nombre debe tener entre 3 y 120 caracteres.")
            codigo = cods.limpiar(fila.get("codigo")) if fila.get("codigo") else None
            if codigo:
                _, problema = cods.clasificar(codigo)
                if problema:
                    falla("codigo", problema)
                elif codigo in existentes:
                    falla("codigo", f"El código {codigo} ya existe en tu catálogo.")
                elif codigo in vistos:
                    falla("codigo", f"El código {codigo} está repetido en el archivo (fila {vistos[codigo]}).")
                vistos.setdefault(codigo, numero)
            principios = []
            for parte in [p for p in re.split(r"[;+]", fila.get("principios") or "") if p.strip()]:
                encontrado = PRINCIPIO.match(parte)
                unidad = encontrado and next((u for u in UNIDADES_CONCENTRACION if u.lower() == encontrado.group(3).lower()), None)
                if not encontrado or not unidad:
                    falla("principios", f"No se entiende «{parte.strip()}». Escríbelo como «Ibuprofeno 400 mg».")
                    continue
                principios.append({"nombre": encontrado.group(1), "valor": encontrado.group(2).replace(",", "."), "unidad": unidad})
            forma = None
            if fila.get("forma"):
                forma = next((f for f in FORMAS if normalize_text(f) == normalize_text(fila["forma"])), None)
                if not forma:
                    falla("forma", f"La forma «{fila['forma']}» no está en la lista (tableta, cápsula, jarabe…).")
            tipo_venta = TIPOS_VENTA_TEXTO.get(normalize_text(fila.get("tipo_venta") or "libre"))
            if not tipo_venta:
                falla("tipo_venta", "El tipo de venta debe ser libre, fórmula o controlado.")
            categoria = None
            if fila.get("categoria"):
                categoria = categorias.get(normalize_text(fila["categoria"]))
                if not categoria:
                    r["categoria_nueva"] = fila["categoria"]
                    advertencias.append(f"Se creará la categoría «{fila['categoria']}».")
            if fila.get("laboratorio") and normalize_text(fila["laboratorio"]) not in laboratorios_existentes:
                r["laboratorio_nuevo"] = fila["laboratorio"]
            impuesto = None
            if fila.get("impuesto"):
                impuesto = impuestos.get(normalize_text(fila["impuesto"]))
                if not impuesto:
                    falla("impuesto", f"El impuesto «{fila['impuesto']}» no existe. Usa uno de: {', '.join(i.nombre for i in impuestos.values())}.")
            factor = 1
            if fila.get("factor"):
                try:
                    factor = int(Decimal(fila["factor"]))
                    assert factor >= 1 and Decimal(fila["factor"]) == factor
                except (InvalidOperation, AssertionError):
                    falla("factor", "Las unidades por presentación deben ser un entero de 1 o más.")
            precio = None
            if fila.get("precio"):
                precio = pesos_enteros(fila["precio"])
                if precio is None or precio < 0:
                    falla("precio", f"El precio «{fila['precio']}» no es un número.")
            else:
                advertencias.append("Sin precio: no se podrá vender hasta ponerlo.")
            vence = None
            if fila.get("invima_vence"):
                try:
                    vence = date.fromisoformat(fila["invima_vence"][:10])
                except ValueError:
                    try:
                        vence = datetime.strptime(fila["invima_vence"], "%d/%m/%Y").date()
                    except ValueError:
                        falla("invima_vence", "La fecha debe ser AAAA-MM-DD o DD/MM/AAAA.")
            medicamento = (categoria and categoria.grupo in GRUPOS_MEDICAMENTO) or tipo_venta in ("formula", "controlado")
            if medicamento and not principios:
                falla("principios", "Un medicamento necesita principio activo y concentración.")
            if medicamento and not forma:
                falla("forma", "Un medicamento necesita forma farmacéutica.")
            if medicamento and not fila.get("registro_invima"):
                advertencias.append("Medicamento sin registro INVIMA: quedará en «Sin INVIMA».")
            if not errores:
                r["datos"] = {
                    "nombre": fila["nombre"], "tipo_venta": tipo_venta, "forma_farmaceutica": forma, "principios": principios,
                    "categoria_id": categoria.id if categoria else None, "categoria_nombre": fila.get("categoria") if not categoria else None,
                    "laboratorio_nombre": fila.get("laboratorio"), "registro_invima": fila.get("registro_invima"),
                    "registro_invima_vence": vence.isoformat() if vence else None, "impuesto_id": impuesto.id if impuesto else None,
                    "refrigerado": False, "_refrigerado_texto": normalize_text(fila.get("refrigerado") or "") in SI,
                    "presentaciones": [{"nombre": fila.get("presentacion") or ("Unidad" if factor == 1 else f"Caja x{factor}"),
                                        "factor": factor, "precio": precio, "codigos": [{"codigo": codigo}] if codigo else []}],
                }
                if r["datos"]["_refrigerado_texto"]:
                    advertencias.append("Refrigerado: completa el rango de temperatura en la ficha.")
            resultados.append(r)
        return resultados

    def _aplicar_sync(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación", lock=True)
        if importacion.estado != "validado":
            raise CustomException("Primero valida el archivo." if importacion.estado != "aplicado" else "Esta importación ya se aplicó.")
        resultados = self.revisar(self.leer(importacion), importacion.mapeo)
        if data.get("todo_o_nada") is True and any(r["errores"] for r in resultados):
            raise CustomException("Hay filas con error y elegiste todo o nada: corrige el archivo y vuelve a cargarlo.")
        importacion_id = importacion.id
        self.db.commit()

        servicio = Producto(self.db, self.ctx)
        categorias_creadas = {}
        aplicadas, fallidas = 0, []
        correctas = [r for r in resultados if not r["errores"]]
        for inicio in range(0, len(correctas), LOTE):
            for r in correctas[inicio:inicio + LOTE]:
                try:
                    with self.db.begin_nested():
                        self.crear(servicio, dict(r["datos"]), categorias_creadas)
                    aplicadas += 1
                except CustomException as error:
                    fallidas.append((r["fila"], "", error.message))
            self.db.commit()
            self.progreso(importacion_id, inicio + LOTE, len(correctas))

        importacion = self.querys.get_own(ImportacionModel, importacion_id, "importación", lock=True)
        importacion.estado = "aplicado"
        importacion.filas_ok = aplicadas
        importacion.filas_error = len(resultados) - aplicadas
        if fallidas:
            previas = [(r["fila"], c, m) for r in resultados for c, m in r["errores"]]
            importacion.errores_url = guardar_bytes(generar_csv(["Fila", "Columna", "Motivo"], previas + fallidas),
                                                    self.ctx["empresa_id"], "importaciones", "csv")
        self.querys.audit("catalogo.importacion.aplicar", "importacion", importacion.id,
                          despues={"aplicadas": aplicadas, "con_error": importacion.filas_error}, commit=False)
        self.db.commit()
        return self.tools.output(200, f"Se importaron {aplicadas} productos." + (f" {importacion.filas_error} filas quedaron sin importar." if importacion.filas_error else ""),
                                 {"aplicadas": aplicadas, "con_error": importacion.filas_error, "errores_url": importacion.errores_url})

    def crear(self, servicio, datos: dict, categorias_creadas: dict):
        """ Un producto, con su categoría si es nueva. La categoría solo se recuerda cuando el producto quedó guardado """
        nombre_categoria = datos.pop("categoria_nombre", None)
        datos.pop("_refrigerado_texto", None)
        llave = normalize_text(nombre_categoria) if nombre_categoria else None
        if llave:
            datos["categoria_id"] = categorias_creadas.get(llave)
            if not datos["categoria_id"]:
                categoria = CategoriaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": clean_text(nombre_categoria),
                                            "grupo": "otro"})
                self.db.add(categoria)
                self.db.flush()
                datos["categoria_id"] = categoria.id
        servicio.save(datos, commit=False, permitir_sin_invima=True)
        if llave:
            categorias_creadas[llave] = datos["categoria_id"]

    def list(self, data: dict):
        filas = self.querys.scoped(ImportacionModel).filter(ImportacionModel.tipo == self.TIPO).order_by(ImportacionModel.creado_en.desc()).limit(20).all()
        return self.tools.output(200, "Importaciones.", [{
            "id": i.id, "tipo": i.tipo, "nombre_archivo": i.nombre_archivo, "estado": i.estado, "filas_total": i.filas_total,
            "filas_ok": i.filas_ok, "filas_error": i.filas_error, "errores_url": i.errores_url, "creado_en": i.creado_en,
        } for i in filas])
