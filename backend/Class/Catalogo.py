from datetime import date
from datetime import datetime
from sqlalchemy import func, or_, text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id
from Utils.imagenes import decodificar, guardar_foto, guardar_documento
from Querys.catalogo import CatalogoQuerys
from Models.categoria_model import CategoriaModel, GRUPOS_CATEGORIA
from Models.laboratorio_model import LaboratorioModel
from Models.impuesto_model import ImpuestoModel, TIPOS_IMPUESTO
from Models.lista_precios_model import ListaPreciosModel
from Models.precio_lista_model import PrecioListaModel
from Models.historial_precio_model import HistorialPrecioModel
from Models.producto_model import ProductoModel, FORMAS, TIPOS_VENTA, LIBERACIONES, POBLACIONES
from Models.producto_principio_model import UNIDADES_CONCENTRACION
from Models.presentacion_model import PresentacionModel
from Models.producto_maestro_model import ProductoMaestroModel
from Models.foto_producto_model import FotoProductoModel
from Models.documento_producto_model import DocumentoProductoModel, TIPOS_DOCUMENTO
from Class.Producto import Producto, exigir_maximo

MAX_FOTOS = 5
REDONDEOS = [1, 50, 100, 500, 1000]


class Catalogo:
    """ Auxiliares del catálogo (F1-03): listas para el formulario, catálogo maestro, precios, fotos y documentos """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CatalogoQuerys(db, ctx)

    def opciones(self, data: dict):
        categorias = self.querys.scoped(CategoriaModel).filter(CategoriaModel.activo.is_(True)).order_by(CategoriaModel.orden, CategoriaModel.nombre).all()
        laboratorios = self.querys.scoped(LaboratorioModel).filter(LaboratorioModel.activo.is_(True)).order_by(LaboratorioModel.nombre).all()
        impuestos = self.querys.scoped(ImpuestoModel).order_by(ImpuestoModel.activo.desc(), ImpuestoModel.nombre).all()
        listas = self.querys.scoped(ListaPreciosModel).filter(ListaPreciosModel.activo.is_(True)).order_by(
            ListaPreciosModel.defecto.desc(), ListaPreciosModel.nombre).all()
        return self.tools.output(200, "Opciones del catálogo.", {
            "categorias": [{"id": c.id, "nombre": c.nombre, "grupo": c.grupo, "padre_id": c.padre_id} for c in categorias],
            "laboratorios": [{"id": lab.id, "nombre": lab.nombre} for lab in laboratorios],
            "impuestos": [{"id": i.id, "nombre": i.nombre, "tipo": i.tipo, "porcentaje_bp": i.porcentaje_bp, "valor_fijo": i.valor_fijo,
                           "activo": i.activo} for i in impuestos],
            "listas": [{"id": lista.id, "nombre": lista.nombre, "defecto": lista.defecto} for lista in listas],
            "formas": FORMAS, "tipos_venta": TIPOS_VENTA, "liberaciones": LIBERACIONES, "poblaciones": POBLACIONES,
            "unidades": UNIDADES_CONCENTRACION, "grupos": GRUPOS_CATEGORIA, "tipos_documento": TIPOS_DOCUMENTO,
            "tipos_impuesto": TIPOS_IMPUESTO,
            # Grupos de libro de movimientos que ya usa la droguería (RN-CTR-03), para sugerirlos en el formulario del producto
            "libros": [g for (g,) in self.querys.scoped(ProductoModel).with_entities(ProductoModel.libro_grupo).filter(
                ProductoModel.libro_grupo.isnot(None), ProductoModel.libro_grupo != "").distinct().order_by(ProductoModel.libro_grupo).all()],
        })

    # ---------- Auxiliares creados desde el formulario (RN-PRO-03) ----------

    def guardar_categoria(self, data: dict):
        nombre = clean_text(data["nombre"])
        padre = self.querys.get_own(CategoriaModel, data["padre_id"], "categoría padre") if data.get("padre_id") else None
        grupo = data.get("grupo") or (padre.grupo if padre else "otro")
        if grupo not in GRUPOS_CATEGORIA:
            raise CustomException("El grupo de la categoría no es válido.")
        categoria_id = como_uuid(data.get("categoria_id"))
        repetida = self.querys.scoped(CategoriaModel).filter(func.lower(CategoriaModel.nombre) == nombre.lower(),
                                                             CategoriaModel.padre_id == (padre.id if padre else None))
        if categoria_id:
            repetida = repetida.filter(CategoriaModel.id != categoria_id)
        if repetida.first():
            raise CustomException("Ya existe una categoría con ese nombre.")
        if categoria_id:
            categoria = self.querys.get_own(CategoriaModel, categoria_id, "categoría", lock=True)
            categoria.nombre, categoria.grupo = nombre, grupo
        else:
            categoria = CategoriaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": nombre, "grupo": grupo,
                                        "padre_id": padre.id if padre else None})
            self.db.add(categoria)
        self.db.flush()
        self.querys.audit("catalogo.categoria.guardar", "categoria", categoria.id, despues={"nombre": nombre, "grupo": grupo}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Categoría guardada.", {"id": categoria.id, "nombre": categoria.nombre, "grupo": categoria.grupo})

    def guardar_laboratorio(self, data: dict):
        laboratorio = self.querys.laboratorio(nombre=data["nombre"])
        self.querys.audit("catalogo.laboratorio.guardar", "laboratorio", laboratorio.id, despues={"nombre": laboratorio.nombre}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Laboratorio guardado.", {"id": laboratorio.id, "nombre": laboratorio.nombre})

    # Impuestos y listas: se configuran por la droguería (Configuración → Impuestos); los cambios se auditan
    def guardar_impuesto(self, data: dict):
        if data["tipo"] not in TIPOS_IMPUESTO:
            raise CustomException("El tipo de impuesto no es válido.")
        bp = data.get("porcentaje_bp")
        fijo = data.get("valor_fijo")
        if bp in (None, "") and fijo in (None, ""):
            raise CustomException("Indica el porcentaje o el valor fijo.")
        campos = {"nombre": clean_text(data["nombre"]), "tipo": data["tipo"],
                  "porcentaje_bp": int(bp) if bp not in (None, "") else None, "valor_fijo": int(fijo) if fijo not in (None, "") else None,
                  "activo": data.get("activo") is not False}
        impuesto_id = como_uuid(data.get("impuesto_id"))
        if impuesto_id:
            impuesto = self.querys.get_own(ImpuestoModel, impuesto_id, "impuesto", lock=True)
            antes = {k: getattr(impuesto, k) for k in campos}
            for key, value in campos.items():
                setattr(impuesto, key, value)
        else:
            antes = None
            impuesto = ImpuestoModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"]})
            self.db.add(impuesto)
        self.db.flush()
        self.querys.audit("catalogo.impuesto.guardar", "impuesto", impuesto.id, antes=antes, despues=campos, commit=False)
        self.db.commit()
        return self.tools.output(200, "Impuesto guardado.", {"id": impuesto.id})

    def guardar_lista(self, data: dict):
        nombre = clean_text(data["nombre"])
        lista_id = como_uuid(data.get("lista_id"))
        repetida = self.querys.scoped(ListaPreciosModel).filter(func.lower(ListaPreciosModel.nombre) == nombre.lower())
        if lista_id:
            repetida = repetida.filter(ListaPreciosModel.id != lista_id)
        if repetida.first():
            raise CustomException("Ya existe una lista con ese nombre.")
        if lista_id:
            lista = self.querys.get_own(ListaPreciosModel, lista_id, "lista", lock=True)
            lista.nombre = nombre
        else:
            lista = ListaPreciosModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": nombre})
            self.db.add(lista)
        self.db.flush()
        self.querys.audit("catalogo.lista.guardar", "lista_precios", lista.id, despues={"nombre": nombre}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Lista guardada.", {"id": lista.id})

    # ---------- Catálogo maestro (F1-03 §4): solo lectura ----------

    def maestro(self, data: dict):
        if data.get("codigo"):
            codigo = data["codigo"].strip()
            filas = self.db.query(ProductoMaestroModel).filter(ProductoMaestroModel.gtin.in_([codigo, codigo.zfill(14)])).all()
        else:
            q = clean_text(data.get("q")) or ""
            if len(q) < 3:
                raise CustomException("Escribe al menos 3 letras para buscar.")
            filas = self.db.query(ProductoMaestroModel).filter(ProductoMaestroModel.nombre.ilike(f"%{q}%")).order_by(
                func.similarity(ProductoMaestroModel.nombre, q).desc()).limit(20).all()
        return self.tools.output(200, "Catálogo maestro.", [Producto.maestro_dict(m) for m in filas])

    # ---------- Precios (F1-03 §5) ----------

    def precios(self, data: dict):
        """ Precio base y precios por lista de las presentaciones de un producto. Cada cambio deja historial """
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(PresentacionModel.producto_id == producto.id).all()}
        listas = {lista.id for lista in self.querys.scoped(ListaPreciosModel).all()}
        servicio = Producto(self.db, self.ctx)
        cambios = 0
        for fila in data.get("precios") or []:
            presentacion = presentaciones.get(como_uuid(fila.get("presentacion_id")))
            if not presentacion:
                raise CustomException("Una de las presentaciones no es de este producto.")
            precio = fila.get("precio")
            precio = None if precio in (None, "") else int(precio)
            if precio is not None and precio < 0:
                raise CustomException("El precio no puede ser negativo.")
            if precio != presentacion.precio_base:
                servicio.cambiar_precio(presentacion, precio)
                cambios += 1
            for lista_id, valor in (fila.get("listas") or {}).items():
                lista_id = como_uuid(lista_id)
                if lista_id not in listas:
                    raise CustomException("La lista de precios no existe.")
                actual = self.db.query(PrecioListaModel).filter(PrecioListaModel.lista_precios_id == lista_id,
                                                                PrecioListaModel.presentacion_id == presentacion.id).first()
                valor = None if valor in (None, "") else int(valor)
                exigir_maximo(self.db, presentacion, valor, "El precio de lista")
                anterior = actual.precio if actual else None
                if valor == anterior:
                    continue
                if valor is None:
                    self.db.delete(actual)
                    # Un precio de lista que se quita también debe llegar a la caja en la próxima sincronización
                    self.db.execute(text("UPDATE presentacion SET actualizado_en = now() WHERE id = :p"), {"p": presentacion.id})
                elif actual:
                    actual.precio = valor
                else:
                    self.db.add(PrecioListaModel({"empresa_id": self.ctx["empresa_id"], "lista_precios_id": lista_id,
                                                  "presentacion_id": presentacion.id, "precio": valor}))
                if valor is not None:
                    self.db.add(HistorialPrecioModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "presentacion_id": presentacion.id,
                                                      "lista_precios_id": lista_id, "precio_anterior": anterior, "precio_nuevo": valor,
                                                      "usuario_id": self.ctx["usuario_id"]}))
                self.querys.audit("catalogo.precio.cambiar", "presentacion", presentacion.id, antes={"lista": str(lista_id), "precio": anterior},
                                  despues={"lista": str(lista_id), "precio": valor}, commit=False)
                cambios += 1
        self.db.commit()
        return self.tools.output(200, "Precios guardados." if cambios else "No hubo cambios de precio.", {"cambios": cambios})

    def historial_precios(self, data: dict):
        presentacion = self.querys.get_own(PresentacionModel, data["presentacion_id"], "presentación")
        filas = self.querys.scoped(HistorialPrecioModel).filter(HistorialPrecioModel.presentacion_id == presentacion.id).order_by(
            HistorialPrecioModel.creado_en.desc()).limit(50).all()
        return self.tools.output(200, "Historial de precios.", [{"creado_en": h.creado_en, "lista_precios_id": h.lista_precios_id,
                                                                  "anterior": h.precio_anterior, "nuevo": h.precio_nuevo} for h in filas])

    def cambio_masivo(self, data: dict):
        """ Sube o baja por porcentaje los precios de venta de una categoría o laboratorio. Con vista_previa no guarda """
        try:
            porcentaje = float(str(data["porcentaje"]).replace(",", "."))
        except ValueError:
            raise CustomException("El porcentaje no es válido.")
        if porcentaje == 0 or not -90 <= porcentaje <= 300:
            raise CustomException("El porcentaje debe estar entre −90 % y 300 % y no ser cero.")
        redondeo = int(data.get("redondeo") or 50)
        if redondeo not in REDONDEOS:
            raise CustomException("El redondeo no es válido.")
        query = self.querys.scoped(PresentacionModel).join(ProductoModel, ProductoModel.id == PresentacionModel.producto_id).filter(
            ProductoModel.activo.is_(True), PresentacionModel.activo.is_(True), PresentacionModel.es_venta.is_(True),
            PresentacionModel.precio_base.isnot(None))
        if data.get("categoria_id"):
            query = query.filter(ProductoModel.categoria_id == como_uuid(data["categoria_id"]))
        if data.get("laboratorio_id"):
            query = query.filter(ProductoModel.laboratorio_id == como_uuid(data["laboratorio_id"]))
        if not data.get("categoria_id") and not data.get("laboratorio_id"):
            raise CustomException("Elige una categoría o un laboratorio.")
        filas = query.with_entities(PresentacionModel, ProductoModel.nombre).order_by(ProductoModel.nombre).all()
        cambios = []
        for presentacion, nombre in filas:
            nuevo = int(round(presentacion.precio_base * (1 + porcentaje / 100) / redondeo) * redondeo)
            # El precio máximo regulado es el techo (RN-PRM-09)
            if presentacion.precio_maximo is not None:
                nuevo = min(nuevo, presentacion.precio_maximo)
            if nuevo != presentacion.precio_base:
                cambios.append((presentacion, nombre, nuevo))
        resumen = [{"producto": n, "presentacion": p.nombre, "antes": p.precio_base, "despues": nuevo} for p, n, nuevo in cambios]
        if data.get("vista_previa") is not False:
            return self.tools.output(200, f"{len(cambios)} precios cambiarían.", {"cambios": resumen[:200], "total": len(cambios)})
        servicio = Producto(self.db, self.ctx)
        for presentacion, _, nuevo in cambios:
            servicio.cambiar_precio(presentacion, nuevo)
        self.querys.audit("catalogo.precio.cambio_masivo", None, None, despues={"porcentaje": porcentaje, "redondeo": redondeo,
                          "categoria_id": data.get("categoria_id"), "laboratorio_id": data.get("laboratorio_id"), "cambios": len(cambios)}, commit=False)
        self.db.commit()
        return self.tools.output(200, f"Se cambiaron {len(cambios)} precios.", {"total": len(cambios)})

    # ---------- Fotos (F1-03 §7) y documentos ----------

    def subir_foto(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        activas = self.querys.scoped(FotoProductoModel).filter(FotoProductoModel.producto_id == producto.id, FotoProductoModel.activo.is_(True)).all()
        if len(activas) >= MAX_FOTOS:
            raise CustomException("Ya tiene 5 fotos (1 principal + 4 de galería). Quita una antes de subir otra.")
        rutas = guardar_foto(decodificar(data["archivo"], "La foto"), self.ctx["empresa_id"])
        principal = not any(f.principal for f in activas) or data.get("principal") is True
        if principal:
            for foto in activas:
                foto.principal = False
            self.db.flush()
        foto = FotoProductoModel({**rutas, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "producto_id": producto.id,
                                  "principal": principal, "orden": len(activas)})
        self.db.add(foto)
        self.querys.audit("catalogo.foto.agregar", "producto", producto.id, commit=False)
        self.db.commit()
        return self.tools.output(201, "Foto guardada.", {"id": foto.id, **rutas, "principal": principal})

    def foto_principal(self, data: dict):
        foto = self.querys.get_own(FotoProductoModel, data["foto_id"], "foto", lock=True)
        for otra in self.querys.scoped(FotoProductoModel).filter(FotoProductoModel.producto_id == foto.producto_id).all():
            otra.principal = False
        self.db.flush()
        foto.principal = True
        self.db.commit()
        return self.tools.output(200, "Foto principal cambiada.")

    def quitar_foto(self, data: dict):
        foto = self.querys.get_own(FotoProductoModel, data["foto_id"], "foto", lock=True)
        foto.activo, era_principal = False, foto.principal
        foto.principal = False
        self.db.flush()
        if era_principal:
            siguiente = self.querys.scoped(FotoProductoModel).filter(FotoProductoModel.producto_id == foto.producto_id,
                                                                     FotoProductoModel.activo.is_(True)).order_by(FotoProductoModel.orden).first()
            if siguiente:
                siguiente.principal = True
        self.querys.audit("catalogo.foto.quitar", "producto", foto.producto_id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Foto quitada.")

    def subir_documento(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        if data["tipo"] not in TIPOS_DOCUMENTO:
            raise CustomException("El tipo de documento no es válido.")
        ruta = guardar_documento(decodificar(data["archivo"], "El documento"), self.ctx["empresa_id"])
        vence = date.fromisoformat(data["vence_en"]) if data.get("vence_en") else None
        documento = DocumentoProductoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "producto_id": producto.id,
                                            "tipo": data["tipo"], "archivo_url": ruta, "nombre_archivo": clean_text(data.get("nombre_archivo")),
                                            "vence_en": vence})
        self.db.add(documento)
        self.querys.audit("catalogo.documento.agregar", "producto", producto.id, despues={"tipo": data["tipo"]}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Documento guardado.", {"id": documento.id, "archivo_url": ruta})

    def quitar_documento(self, data: dict):
        documento = self.querys.get_own(DocumentoProductoModel, data["documento_id"], "documento", lock=True)
        documento.activo = False
        self.querys.audit("catalogo.documento.quitar", "producto", documento.producto_id, despues={"tipo": documento.tipo}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Documento quitado.")

    # ---------- Sincronización para la caja (F1-05 6.2) ----------

    def sincronizacion(self, data: dict):
        """ Productos que cambiaron desde `desde` (producto, presentaciones, códigos o precios de lista), de a 500,
            con lo que la caja necesita para vender sin consultar cada vez. `hasta` es el `desde` de la próxima vez """
        desde = datetime.fromisoformat(data["desde"]) if data.get("desde") else None
        despues_de = como_uuid(data.get("despues_de"))
        hasta = data.get("hasta") or self.db.execute(text("SELECT now()")).scalar().isoformat()
        filtro = "p.empresa_id = :e" + (" AND p.id > :despues" if despues_de else "")
        if desde:
            filtro += """ AND (p.actualizado_en > :desde
                OR EXISTS (SELECT 1 FROM presentacion pr WHERE pr.producto_id = p.id AND pr.actualizado_en > :desde)
                OR EXISTS (SELECT 1 FROM codigo_barras c JOIN presentacion pr ON pr.id = c.presentacion_id WHERE pr.producto_id = p.id AND c.actualizado_en > :desde)
                OR EXISTS (SELECT 1 FROM precio_lista pl JOIN presentacion pr ON pr.id = pl.presentacion_id WHERE pr.producto_id = p.id AND pl.actualizado_en > :desde))"""
        ids = [i for (i,) in self.db.execute(text(f"SELECT p.id FROM producto p WHERE {filtro} AND p.actualizado_en <= :hasta ORDER BY p.id LIMIT 501"),
                                              {"e": self.ctx["empresa_id"], "despues": despues_de, "desde": desde, "hasta": hasta}).all()]
        siguiente = ids[499] if len(ids) > 500 else None
        ids = ids[:500]
        productos = self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_(ids)).order_by(ProductoModel.id).all() if ids else []
        presentaciones = self.querys.presentaciones(ids, solo_activas=False)
        codigos = self.querys.codigos([x.id for lista in presentaciones.values() for x in lista])
        listas = self.querys.precios_lista([x.id for lista in presentaciones.values() for x in lista])
        principios = self.querys.principios_de(ids)
        fotos = self.querys.fotos_principales(ids)
        impuestos = {i.id: i for i in self.querys.scoped(ImpuestoModel).all()}
        resultado = []
        for p in productos:
            impuesto = impuestos.get(p.impuesto_id)
            foto = fotos.get(p.id)
            resultado.append({
                "id": p.id, "nombre": p.nombre, "activo": p.activo, "tipo": p.tipo, "tipo_venta": p.tipo_venta, "refrigerado": p.refrigerado,
                "fraccionable": p.fraccionable, "unidad_minima": p.unidad_minima, "maneja_lote": p.maneja_lote,
                "presentacion_cerrada_id": p.presentacion_cerrada_id, "firma_equivalencia": p.firma_equivalencia,
                "principios": principios.get(p.id, []), "foto": foto.miniatura_96 if foto else None,
                "impuesto": {"nombre": impuesto.nombre, "porcentaje_bp": impuesto.porcentaje_bp, "valor_fijo": impuesto.valor_fijo} if impuesto else None,
                "precio_incluye_impuesto": p.precio_incluye_impuesto,
                "presentaciones": [{"id": x.id, "nombre": x.nombre, "factor": x.factor_unidades, "es_venta": x.es_venta, "activo": x.activo,
                                    "precio": x.precio_base, "precios_lista": {str(k): v for k, v in listas.get(x.id, {}).items()},
                                    "codigos": [c.codigo for c in codigos.get(x.id, [])]} for x in presentaciones.get(p.id, [])],
            })
        return self.tools.output(200, "Cambios del catálogo.", {"productos": resultado, "hasta": hasta, "siguiente": siguiente})
