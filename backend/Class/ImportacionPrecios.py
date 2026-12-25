"""
Importación de precios (F1-05 6.1): código de barras o producto, presentación (si no viene el código), precio y lista
de precios (si no viene, la de por defecto). Cada cambio queda en historial_precio y en la auditoría.
"""
import re
from Utils.tools import CustomException, normalize_text
from Utils.archivos import generar_csv, generar_xlsx, respuesta_archivo
from Utils.imagenes import guardar_bytes
from Models.importacion_model import ImportacionModel
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.lista_precios_model import ListaPreciosModel
from Models.precio_lista_model import PrecioListaModel
from Models.historial_precio_model import HistorialPrecioModel
from Class.Importacion import Importacion, texto, LOTE
from Class.Producto import Producto
from Utils.tools import nuevo_id

CAMPOS_PRECIOS = {
    "codigo": ("Código de barras", False, ["codigo", "codigo de barras", "ean", "barras", "gtin"]),
    "producto": ("Producto", False, ["producto", "nombre", "descripcion", "articulo"]),
    "presentacion": ("Presentación", False, ["presentacion", "empaque", "unidad de venta"]),
    "precio": ("Precio", True, ["precio", "precio de venta", "pvp", "valor", "precio nuevo"]),
    "lista": ("Lista de precios", False, ["lista", "lista de precios", "convenio"]),
}


class ImportacionPrecios(Importacion):

    TIPO = "precios"
    CAMPOS = CAMPOS_PRECIOS

    def plantilla(self, data: dict):
        titulos = [t for t, _, _ in CAMPOS_PRECIOS.values()]
        ejemplos = [["7702001000012", "", "", 12900, ""], ["", "Ibuprofeno 400 mg", "Blíster x10", 2900, ""],
                    ["", "Ibuprofeno 400 mg", "Caja x50", 11500, "Convenio EPS"]]
        return respuesta_archivo("plantilla-precios", "xlsx", generar_xlsx("Precios", titulos, ejemplos))

    def limpiar_mapeo(self, mapeo: dict) -> dict:
        limpio = super().limpiar_mapeo(mapeo)
        if not {"codigo", "producto"} & set(limpio.values()):
            raise CustomException("Relaciona la columna del código de barras o la del nombre del producto.")
        return limpio

    def revisar(self, filas: list, mapeo: dict) -> list:
        if self.ctx["permisos"].get("catalogo.precios") != "directo":
            raise CustomException("No tienes permiso para cambiar precios.", 403)
        codigos = {c.codigo: c.presentacion_id for c in self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.activo.is_(True)).all()}
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(PresentacionModel.activo.is_(True)).all()}
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True)).all()}
        por_nombre = {}
        for p in productos.values():
            por_nombre.setdefault(normalize_text(p.nombre), []).append(p)
        listas = {normalize_text(l.nombre): l for l in self.querys.scoped(ListaPreciosModel).filter(ListaPreciosModel.activo.is_(True)).all()}
        defecto = next(l for l in listas.values() if l.defecto)
        vistas, resultados = {}, []
        for numero, valores in filas:
            fila = {campo: texto(valores[int(i)]) if int(i) < len(valores) else None for i, campo in mapeo.items()}
            errores, advertencias = [], []
            r = {"fila": numero, "errores": errores, "advertencias": advertencias, "datos": None, "vista": fila}

            def falla(campo, motivo):
                errores.append((CAMPOS_PRECIOS[campo][0], motivo))
            presentacion = None
            if fila.get("codigo"):
                presentacion = presentaciones.get(codigos.get(re.sub(r"\s+", "", fila["codigo"])))
                if not presentacion or presentacion.producto_id not in productos:
                    falla("codigo", f"El código {fila['codigo']} no es de ninguna presentación activa.")
                    presentacion = None
            elif fila.get("producto"):
                encontrados = por_nombre.get(normalize_text(fila["producto"]), [])
                if len(encontrados) != 1:
                    falla("producto", f"No hay un producto activo llamado «{fila['producto']}»." if not encontrados
                          else f"Hay {len(encontrados)} productos llamados «{fila['producto']}»: usa el código de barras.")
                else:
                    propias = [p for p in presentaciones.values() if p.producto_id == encontrados[0].id and p.es_venta]
                    if fila.get("presentacion"):
                        presentacion = next((p for p in propias if normalize_text(p.nombre) == normalize_text(fila["presentacion"])), None)
                        if not presentacion:
                            falla("presentacion", f"«{encontrados[0].nombre}» no tiene la presentación «{fila['presentacion']}». "
                                  f"Tiene: {', '.join(p.nombre for p in propias)}.")
                    elif len(propias) == 1:
                        presentacion = propias[0]
                    else:
                        falla("presentacion", f"«{encontrados[0].nombre}» tiene varias presentaciones: indica cuál.")
            else:
                falla("producto", "Falta el código o el nombre del producto.")
            precio = None
            limpio = re.sub(r"[$\s.]", "", fila.get("precio") or "").replace(",", ".")
            try:
                precio = int(float(limpio))
                if precio < 0:
                    raise ValueError
            except ValueError:
                falla("precio", f"El precio «{fila.get('precio') or ''}» no es un número.")
            lista = defecto
            if fila.get("lista"):
                lista = listas.get(normalize_text(fila["lista"]))
                if not lista:
                    falla("lista", f"La lista «{fila['lista']}» no existe. Créala en Configuración → Impuestos y precios.")
            if presentacion and lista and not errores:
                llave = (presentacion.id, lista.id)
                if llave in vistas:
                    falla("precio", f"Ese precio ya viene en la fila {vistas[llave]}.")
                vistas.setdefault(llave, numero)
                # RN-PRM-09: ningún precio supera el máximo regulado
                if presentacion.precio_maximo is not None and precio is not None and precio > presentacion.precio_maximo:
                    falla("precio", f"Supera el precio máximo regulado (${presentacion.precio_maximo:,}).".replace(",", "."))
            if not errores:
                actual = presentacion.precio_base if lista.defecto else None
                if actual is not None and precio != actual and abs(precio - actual) > actual * 0.5:
                    advertencias.append(f"Cambia más del 50 %: de ${actual:,} a ${precio:,}.".replace(",", "."))
                r["datos"] = {"presentacion_id": presentacion.id, "lista_id": lista.id, "defecto": lista.defecto, "precio": precio}
            resultados.append(r)
        return resultados

    def _aplicar_sync(self, data: dict):
        importacion = self.querys.get_own(ImportacionModel, data["importacion_id"], "importación", lock=True)
        if importacion.tipo != self.TIPO:
            raise CustomException("Esta importación es de otro tipo.")
        if importacion.estado != "validado":
            raise CustomException("Primero valida el archivo." if importacion.estado != "aplicado" else "Esta importación ya se aplicó.")
        resultados = self.revisar(self.leer(importacion), importacion.mapeo)
        if data.get("todo_o_nada") is True and any(r["errores"] for r in resultados):
            raise CustomException("Hay filas con error y elegiste todo o nada: corrige el archivo y vuelve a cargarlo.")
        importacion_id = importacion.id
        self.db.commit()
        servicio = Producto(self.db, self.ctx)
        cambios, correctas = 0, [r for r in resultados if not r["errores"]]
        for inicio in range(0, len(correctas), LOTE):
            for r in correctas[inicio:inicio + LOTE]:
                d = r["datos"]
                presentacion = self.db.get(PresentacionModel, d["presentacion_id"])
                if d["defecto"]:
                    if presentacion.precio_base != d["precio"]:
                        servicio.cambiar_precio(presentacion, d["precio"])
                        cambios += 1
                    continue
                actual = self.db.query(PrecioListaModel).filter(PrecioListaModel.lista_precios_id == d["lista_id"],
                                                                PrecioListaModel.presentacion_id == presentacion.id).first()
                anterior = actual.precio if actual else None
                if anterior == d["precio"]:
                    continue
                if actual:
                    actual.precio = d["precio"]
                else:
                    self.db.add(PrecioListaModel({"empresa_id": self.ctx["empresa_id"], "lista_precios_id": d["lista_id"],
                                                  "presentacion_id": presentacion.id, "precio": d["precio"]}))
                self.db.add(HistorialPrecioModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "presentacion_id": presentacion.id,
                                                  "lista_precios_id": d["lista_id"], "precio_anterior": anterior, "precio_nuevo": d["precio"],
                                                  "usuario_id": self.ctx["usuario_id"]}))
                cambios += 1
            self.db.commit()
            self.progreso(importacion_id, inicio + LOTE, len(correctas))
        importacion = self.querys.get_own(ImportacionModel, importacion_id, "importación", lock=True)
        importacion.estado, importacion.filas_ok, importacion.filas_error = "aplicado", len(correctas), len(resultados) - len(correctas)
        self.querys.audit("catalogo.importacion.precios", "importacion", importacion.id, despues={"cambios": cambios, "con_error": importacion.filas_error},
                          commit=False)
        self.db.commit()
        return self.tools.output(200, f"Se cambiaron {cambios} precios." + (f" {importacion.filas_error} filas con error." if importacion.filas_error else ""),
                                 {"aplicadas": cambios, "con_error": importacion.filas_error, "errores_url": importacion.errores_url})
