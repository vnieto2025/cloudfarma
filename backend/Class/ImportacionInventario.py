"""
Importación del inventario inicial (F1-04 §9.1 y F1-03 §8): código o producto, lote, vencimiento, ubicación (código),
cantidad ("2 cajas + 37 u", o columnas separadas de cajas y sueltas) y costo de la presentación de compra.
Crea un solo documento `ajuste` de tipo carga_inicial con sus movimientos.
"""
import re
from datetime import date, datetime
from Utils.tools import CustomException, clean_text, normalize_text, nuevo_id, fecha_local
from Utils.archivos import leer_pesos, generar_csv, generar_xlsx, respuesta_archivo
from Utils.imagenes import guardar_bytes
from Utils.inventario import ServicioInventario
from Models.importacion_model import ImportacionModel
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.ubicacion_model import UbicacionModel
from Models.ajuste_model import AjusteModel
from Class.Importacion import Importacion, texto, LOTE
from Class.Ubicacion import Ubicacion

CAMPOS_INVENTARIO = {
    "codigo": ("Código de barras", False, ["codigo", "codigo de barras", "ean", "barras", "gtin"]),
    "producto": ("Producto", False, ["producto", "nombre", "descripcion", "articulo"]),
    "lote": ("Lote", False, ["lote", "numero de lote", "no lote"]),
    "vence": ("Vencimiento", False, ["vencimiento", "vence", "fecha de vencimiento", "fecha vencimiento"]),
    "ubicacion": ("Ubicación (código)", True, ["ubicacion", "codigo ubicacion", "ubicacion codigo", "estante", "ubicación (código)"]),
    "cantidad": ("Cantidad", False, ["cantidad", "existencia", "stock", "saldo"]),
    "cajas": ("Cajas", False, ["cajas", "cajas cerradas"]),
    "sueltas": ("Sueltas", False, ["sueltas", "unidades sueltas", "unidades"]),
    "costo": ("Costo de la presentación de compra", False, ["costo", "costo unitario", "costo caja", "costo de la presentacion de compra"]),
}
CANTIDAD = re.compile(r"^\s*(?:(\d+)\s*cajas?)?\s*\+?\s*(?:(\d+)\s*(?:u|und|unidades?))?\s*$", re.I)


def leer_cantidad(valor: str, factor: int):
    """ "2 cajas + 37 u" → 2×F + 37; "37 u" → 37; "120" → 120 unidades """
    valor = (valor or "").strip()
    if re.fullmatch(r"\d+", valor):
        return int(valor)
    m = CANTIDAD.match(valor)
    if not valor or not m or not (m.group(1) or m.group(2)):
        return None
    return int(m.group(1) or 0) * factor + int(m.group(2) or 0)


def leer_fecha(valor: str):
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%m/%Y", "%Y-%m"):
        try:
            fecha = datetime.strptime(valor[:10], formato).date()
            if formato in ("%m/%Y", "%Y-%m"):
                # Mes y año (así viene en muchos empaques): último día del mes
                siguiente = date(fecha.year + (fecha.month == 12), fecha.month % 12 + 1, 1)
                fecha = date.fromordinal(siguiente.toordinal() - 1)
            return fecha
        except ValueError:
            continue
    return None


class ImportacionInventario(Importacion):

    TIPO = "inventario_inicial"
    CAMPOS = CAMPOS_INVENTARIO
    # La migración completa la ubicación que falte según la condición del producto
    SUGERIR_UBICACION = False

    def sugerida(self, producto, ubicaciones: list):
        """ Refrigerado a nevera, controlado a control especial y lo demás a la primera ubicación ambiente de venta """
        condicion = "refrigerado" if producto.refrigerado else "control_especial" if producto.tipo_venta == "controlado" else "ambiente"
        padres = {u.padre_id for u in ubicaciones}
        return min((u for u in ubicaciones if u.condicion == condicion and u.vendible and u.id not in padres),
                   key=lambda u: (u.prioridad_venta, u.codigo), default=None)

    def plantilla(self, data: dict):
        titulos = [t for t, _, _ in CAMPOS_INVENTARIO.values()]
        ejemplos = [["7702001000012", "", "IB402", "2028-05-31", "CEN-EXH-A-02", "8 cajas + 4 u", "", "", 8900],
                    ["", "Protector solar FPS 50", "PS801", "2029-01-31", "CEN-EXH-B-01", "", "", 9, 26000]]
        return respuesta_archivo("plantilla-inventario-inicial", "xlsx", generar_xlsx("Inventario", titulos, ejemplos))

    def limpiar_mapeo(self, mapeo: dict) -> dict:
        limpio = super().limpiar_mapeo(mapeo)
        campos = set(limpio.values())
        if not {"codigo", "producto"} & campos:
            raise CustomException("Relaciona la columna del código de barras o la del nombre del producto.")
        if not {"cantidad", "cajas", "sueltas"} & campos:
            raise CustomException("Relaciona la cantidad, o las columnas de cajas y sueltas.")
        return limpio

    def revisar(self, filas: list, mapeo: dict) -> list:
        sede = Ubicacion(self.db, self.ctx).sede(self.ctx.get("_sede") or {})
        servicio = ServicioInventario(self.db, self.ctx)
        codigos = {c.codigo: c.presentacion_id for c in self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.activo.is_(True)).all()}
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).all()}
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True)).all()}
        por_nombre = {}
        for p in productos.values():
            por_nombre.setdefault(normalize_text(p.nombre), []).append(p)
        ubicaciones = {u.codigo.upper(): u for u in self.querys.scoped(UbicacionModel).filter(UbicacionModel.sede_id == sede.id,
                                                                                            UbicacionModel.activo.is_(True)).all()}
        factores, hoy, resultados = {}, fecha_local(), []
        for numero, valores in filas:
            fila = {campo: texto(valores[int(i)]) if int(i) < len(valores) else None for i, campo in mapeo.items()}
            errores, advertencias = [], []
            r = {"fila": numero, "errores": errores, "advertencias": advertencias, "datos": None, "vista": fila}

            def falla(campo, motivo):
                errores.append((CAMPOS_INVENTARIO[campo][0], motivo))
            producto = None
            if fila.get("codigo"):
                presentacion = presentaciones.get(codigos.get(re.sub(r"\s+", "", fila["codigo"])))
                producto = productos.get(presentacion.producto_id) if presentacion else None
                if not producto:
                    falla("codigo", f"El código {fila['codigo']} no es de ningún producto activo.")
            elif fila.get("producto"):
                encontrados = por_nombre.get(normalize_text(fila["producto"]), [])
                if len(encontrados) == 1:
                    producto = encontrados[0]
                else:
                    falla("producto", f"No hay un producto activo llamado «{fila['producto']}»." if not encontrados
                          else f"Hay {len(encontrados)} productos llamados «{fila['producto']}»: usa el código de barras.")
            else:
                falla("producto", "Falta el código o el nombre del producto.")
            if producto and producto.tipo == "servicio":
                falla("producto", f"«{producto.nombre}» es un servicio: no tiene inventario.")
                producto = None
            ubicacion = ubicaciones.get((fila.get("ubicacion") or "").upper())
            if self.SUGERIR_UBICACION and not fila.get("ubicacion"):
                ubicacion = self.sugerida(producto, list(ubicaciones.values())) if producto else None
                if producto and not ubicacion:
                    falla("ubicacion", f"No hay una ubicación para «{producto.nombre}» en {sede.nombre}: crea la nevera o el gabinete de "
                                       "control especial en Ubicaciones, o escribe el código.")
                elif ubicacion:
                    advertencias.append(f"Sin ubicación: quedará en {ubicacion.nombre} ({ubicacion.codigo}).")
            elif not ubicacion:
                falla("ubicacion", f"La ubicación «{fila.get('ubicacion') or ''}» no existe en {sede.nombre}.")
            vence = None
            if fila.get("vence"):
                vence = leer_fecha(fila["vence"])
                if not vence:
                    falla("vence", "La fecha debe ser AAAA-MM-DD, DD/MM/AAAA o MM/AAAA.")
            if producto and producto.maneja_lote and (not fila.get("lote") or not vence):
                falla("lote", f"«{producto.nombre}» maneja lote: el lote y el vencimiento son obligatorios.")
            unidades = None
            if producto:
                if producto.id not in factores:
                    factores[producto.id] = servicio.factor_mostrar(producto)
                f = factores[producto.id]
                if fila.get("cajas") or fila.get("sueltas"):
                    try:
                        unidades = int(fila.get("cajas") or 0) * f + int(fila.get("sueltas") or 0)
                    except ValueError:
                        falla("cajas", "Las cajas y sueltas deben ser números enteros.")
                else:
                    unidades = leer_cantidad(fila.get("cantidad"), f)
                    if unidades is None:
                        falla("cantidad", f"No se entiende la cantidad «{fila.get('cantidad') or ''}». Escríbela como «2 cajas + 37 u» o en unidades.")
                if unidades is not None and unidades <= 0:
                    falla("cantidad", "La cantidad debe ser mayor que cero.")
            if producto and ubicacion:
                try:
                    servicio.validar_destino(producto, ubicacion)
                except CustomException as error:
                    falla("ubicacion", error.message)
            costo = None
            if fila.get("costo"):
                costo = leer_pesos(fila["costo"])
                if costo is None or costo < 0:
                    falla("costo", f"El costo «{fila['costo']}» no es un número.")
            elif producto:
                advertencias.append("Sin costo: no tendrá costo promedio hasta la primera compra.")
            if vence and vence < hoy and ubicacion and ubicacion.vendible:
                advertencias.append("Lote vencido: quedará bloqueado para la venta. Muévelo a cuarentena.")
            if not errores:
                compra = factor_compra(presentaciones, producto)
                r["datos"] = {"producto_id": producto.id, "lote": fila.get("lote"), "vence_en": vence, "ubicacion_id": ubicacion.id,
                              "unidades": unidades, "costo_milesimas": round(costo * 1000 / compra) if costo is not None else None}
                fila["cantidad_unidades"] = unidades
            resultados.append(r)
        return resultados

    def _validar_sync(self, data: dict):
        self.ctx["_sede"] = {"sede_id": data.get("sede_id")}
        return super()._validar_sync(data)

    def _aplicar_sync(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación", lock=True)
        if importacion.tipo != self.TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        if importacion.estado != "validado":
            raise CustomException("Primero valida el archivo." if importacion.estado != "aplicado" else "Esta importación ya se aplicó.")
        self.ctx["_sede"] = {"sede_id": data.get("sede_id")}
        sede = Ubicacion(self.db, self.ctx).sede(self.ctx["_sede"])
        resultados = self.revisar(self.leer(importacion), importacion.mapeo)
        if data.get("todo_o_nada") is True and any(r["errores"] for r in resultados):
            raise CustomException("Hay filas con error y elegiste todo o nada: corrige el archivo y vuelve a cargarlo.")
        servicio = ServicioInventario(self.db, self.ctx)
        ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id, "tipo": "carga_inicial",
                              "motivo_codigo": "carga_inicial", "observacion": f"Importación {importacion.nombre_archivo}",
                              "usuario_id": self.ctx["usuario_id"]})
        self.db.add(ajuste)
        importacion_id, ajuste_id = importacion.id, ajuste.id
        self.db.commit()
        aplicadas, fallidas = 0, []
        correctas = [r for r in resultados if not r["errores"]]
        for inicio in range(0, len(correctas), LOTE):
            for r in correctas[inicio:inicio + LOTE]:
                d = r["datos"]
                try:
                    with self.db.begin_nested():
                        producto = servicio.producto(d["producto_id"])
                        lote = servicio.lote(producto, d["lote"], d["vence_en"])
                        servicio.registrar_entrada(producto, lote, servicio.ubicacion(d["ubicacion_id"]), d["unidades"], "carga_inicial", "ajuste",
                                                   ajuste_id, costo_milesimas=d["costo_milesimas"])
                    aplicadas += 1
                except CustomException as error:
                    fallidas.append((r["fila"], "", error.message))
            self.db.commit()
            self.progreso(importacion_id, inicio + LOTE, len(correctas))
        importacion = self.querys.get_own(ImportacionModel, importacion_id, "importación", lock=True)
        importacion.estado, importacion.filas_ok, importacion.filas_error = "aplicado", aplicadas, len(resultados) - aplicadas
        if fallidas:
            previas = [(r["fila"], c, m) for r in resultados for c, m in r["errores"]]
            importacion.errores_url = guardar_bytes(generar_csv(["Fila", "Columna", "Motivo"], previas + fallidas), self.ctx["empresa_id"],
                                                    "importaciones", "csv")
        self.querys.audit("inventario.importacion.aplicar", "ajuste", ajuste_id, despues={"aplicadas": aplicadas, "con_error": importacion.filas_error},
                          commit=False)
        self.db.commit()
        return self.tools.output(200, f"Se cargaron {aplicadas} líneas de inventario." + (f" {importacion.filas_error} quedaron sin cargar." if importacion.filas_error else ""),
                                 {"aplicadas": aplicadas, "con_error": importacion.filas_error, "errores_url": importacion.errores_url})


def factor_compra(presentaciones: dict, producto) -> int:
    """ Factor de la presentación de compra (o la mayor): el costo del archivo es por esa presentación """
    propias = [p for p in presentaciones.values() if p.producto_id == producto.id and p.activo]
    compra = [p for p in propias if p.es_compra] or propias
    return max(p.factor_unidades for p in compra) if compra else 1
