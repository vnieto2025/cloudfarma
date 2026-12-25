import re
from sqlalchemy import text
from datetime import date
from decimal import Decimal, InvalidOperation
from Utils.tools import Tools, CustomException, clean_text, como_uuid, now, nuevo_id
from Utils.visibilidad import filtrar
from Utils import codigos as cods
from Utils.equivalencia import firma
from Querys.catalogo import CatalogoQuerys
from Models.producto_model import ProductoModel, TIPOS_PRODUCTO, LIBERACIONES, TIPOS_VENTA, POBLACIONES, FORMAS
from Models.producto_principio_model import ProductoPrincipioModel, UNIDADES_CONCENTRACION
from Models.presentacion_model import PresentacionModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.categoria_model import CategoriaModel, GRUPOS_MEDICAMENTO
from Models.laboratorio_model import LaboratorioModel
from Models.impuesto_model import ImpuestoModel
from Models.historial_precio_model import HistorialPrecioModel
from Models.foto_producto_model import FotoProductoModel
from Models.documento_producto_model import DocumentoProductoModel
from Models.equivalencia_manual_model import EquivalenciaManualModel
from Models.producto_maestro_model import ProductoMaestroModel

POR_PAGINA = 50


def entero_o_none(valor, nombre):
    if valor in (None, ""):
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise CustomException(f"{nombre} debe ser un número entero.")
    if numero < 0:
        raise CustomException(f"{nombre} no puede ser negativo.")
    return numero


def decimas(valor, nombre):
    """ Temperatura en °C (admite coma decimal) a décimas de grado """
    if valor in (None, ""):
        return None
    try:
        return int((Decimal(str(valor).replace(",", ".")) * 10).to_integral_value())
    except InvalidOperation:
        raise CustomException(f"{nombre} no es una temperatura válida.")



def cum_limpio(valor):
    """ CUM: expediente y consecutivo ("19900427-1"); se guarda sin espacios. El formato exacto está [POR VERIFICAR] """
    texto = "".join(str(valor or "").split())
    if not texto:
        return None
    if not re.fullmatch(r"\d{3,12}(-\d{1,3})?", texto):
        raise CustomException("El CUM es el número de expediente y el consecutivo, por ejemplo 19900427-1.")
    return texto


def exigir_maximo(db, presentacion, precio, que="El precio"):
    """ RN-PRM-09: ningún precio (base, lista o importado) supera el precio máximo regulado de la presentación """
    if precio is not None and presentacion.precio_maximo is not None and int(precio) > presentacion.precio_maximo:
        producto = db.get(ProductoModel, presentacion.producto_id)
        raise CustomException(f"{que} de {producto.nombre} · {presentacion.nombre} (${int(precio):,}) supera el precio máximo regulado "
                              f"(${presentacion.precio_maximo:,}).".replace(",", "."), 409, {"codigo": "precio_sobre_maximo"})

class Producto:
    """ Productos, presentaciones, códigos y precios (F1-03). Guardar crea o actualiza todo en una transacción y
        nunca crea existencias (RN-PRO-01): el inventario entra por compra, ajuste o carga inicial """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CatalogoQuerys(db, ctx)

    # ---------- Consulta ----------

    def list(self, data: dict):
        query = self.querys.buscar(data)
        total = query.count()
        desde = max(int(data.get("desde") or 0), 0)
        productos = query.order_by(ProductoModel.nombre).offset(desde).limit(POR_PAGINA).all()
        filas = self.resumenes(productos)
        return self.tools.output(200, "Productos.", filtrar(self.ctx, {
            "productos": filas, "total": total, "siguiente": desde + POR_PAGINA if desde + POR_PAGINA < total else None,
            "conteos": self.querys.conteos(),
        }))

    def resumenes(self, productos: list):
        ids = [p.id for p in productos]
        presentaciones = self.querys.presentaciones(ids)
        principios = self.querys.principios_de(ids)
        fotos = self.querys.fotos_principales(ids)
        categorias = {c.id: c for c in self.querys.scoped(CategoriaModel).all()}
        laboratorios = {lab.id: lab.nombre for lab in self.querys.scoped(LaboratorioModel).all()}
        codigos = self.querys.codigos([x.id for lista in presentaciones.values() for x in lista])
        resultado = []
        for p in productos:
            categoria = categorias.get(p.categoria_id)
            venta = [x for x in presentaciones.get(p.id, []) if x.es_venta]
            # La presentación que se muestra en la lista es la mayor de venta (la caja), como en el boceto
            principal = max(venta, key=lambda x: x.factor_unidades) if venta else None
            foto = fotos.get(p.id)
            resultado.append({
                "id": p.id, "nombre": p.nombre, "tipo": p.tipo, "activo": p.activo, "laboratorio": laboratorios.get(p.laboratorio_id),
                "categoria": categoria.nombre if categoria else None, "grupo": categoria.grupo if categoria else None,
                "principios": principios.get(p.id, []), "forma_farmaceutica": p.forma_farmaceutica,
                "presentaciones": [x.nombre for x in presentaciones.get(p.id, [])],
                "precio": principal.precio_base if principal else None, "presentacion_precio": principal.nombre if principal else None,
                "tipo_venta": p.tipo_venta, "refrigerado": p.refrigerado, "fraccionable": p.fraccionable,
                "registro_invima": p.registro_invima, "registro_invima_vence": p.registro_invima_vence,
                "es_medicamento": self.es_medicamento(categoria, p.tipo_venta),
                "foto": foto.miniatura_96 if foto else None,
                "codigo": codigos[principal.id][0].codigo if principal and codigos.get(principal.id) else None,
            })
        return resultado

    @staticmethod
    def es_medicamento(categoria, tipo_venta) -> bool:
        return bool((categoria and categoria.grupo in GRUPOS_MEDICAMENTO) or tipo_venta != "libre")

    def get(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        return self.tools.output(200, "Producto.", filtrar(self.ctx, self.ficha(producto)))

    def ficha(self, producto):
        presentaciones = self.querys.presentaciones([producto.id]).get(producto.id, [])
        codigos = self.querys.codigos([p.id for p in presentaciones])
        listas = self.querys.precios_lista([p.id for p in presentaciones])
        categoria = self.db.get(CategoriaModel, producto.categoria_id) if producto.categoria_id else None
        laboratorio = self.db.get(LaboratorioModel, producto.laboratorio_id) if producto.laboratorio_id else None
        compra = self.presentacion_compra(presentaciones)
        fotos = self.querys.scoped(FotoProductoModel).filter(FotoProductoModel.producto_id == producto.id,
                                                             FotoProductoModel.activo.is_(True)).order_by(
            FotoProductoModel.principal.desc(), FotoProductoModel.orden).all()
        documentos = self.querys.scoped(DocumentoProductoModel).filter(DocumentoProductoModel.producto_id == producto.id,
                                                                       DocumentoProductoModel.activo.is_(True)).all()
        return {
            "id": producto.id, "nombre": producto.nombre, "tipo": producto.tipo, "activo": producto.activo,
            "producto_maestro_id": producto.producto_maestro_id,
            "categoria_id": producto.categoria_id, "categoria": categoria.nombre if categoria else None,
            "grupo": categoria.grupo if categoria else None,
            "laboratorio_id": producto.laboratorio_id, "laboratorio": laboratorio.nombre if laboratorio else None,
            "marca": producto.marca, "forma_farmaceutica": producto.forma_farmaceutica, "via": producto.via,
            "liberacion": producto.liberacion, "tipo_venta": producto.tipo_venta, "poblacion_objetivo": producto.poblacion_objetivo,
            "refrigerado": producto.refrigerado, "uso_cronico": producto.uso_cronico,
            "temp_min": producto.temp_min_c10 / 10 if producto.temp_min_c10 is not None else None,
            "temp_max": producto.temp_max_c10 / 10 if producto.temp_max_c10 is not None else None,
            "maneja_lote": producto.maneja_lote, "fraccionable": producto.fraccionable, "unidad_minima": producto.unidad_minima,
            "presentacion_cerrada_id": producto.presentacion_cerrada_id,
            "minimo_u": producto.minimo_u, "maximo_u": producto.maximo_u,
            "presentacion_compra": {"id": compra.id, "nombre": compra.nombre, "factor": compra.factor_unidades} if compra else None,
            "impuesto_id": producto.impuesto_id, "precio_incluye_impuesto": producto.precio_incluye_impuesto,
            "registro_invima": producto.registro_invima, "registro_invima_vence": producto.registro_invima_vence,
            "info_cliente": producto.info_cliente, "libro_grupo": producto.libro_grupo, "rapido": producto.rapido,
            "cum": producto.cum, "cum_presentacion_id": producto.cum_presentacion_id,
            "es_medicamento": self.es_medicamento(categoria, producto.tipo_venta),
            "principios": self.querys.principios_de([producto.id]).get(producto.id, []),
            "presentaciones": [{
                "id": p.id, "nombre": p.nombre, "factor": p.factor_unidades, "es_venta": p.es_venta, "es_compra": p.es_compra,
                "precio": p.precio_base, "cerrada": p.id == producto.presentacion_cerrada_id,
                "precio_maximo": p.precio_maximo, "cum_reporte": p.id == producto.cum_presentacion_id,
                "precios_lista": {str(k): v for k, v in listas.get(p.id, {}).items()},
                "codigos": [{"id": c.id, "codigo": c.codigo, "tipo": c.tipo, "principal": c.principal} for c in codigos.get(p.id, [])],
            } for p in presentaciones],
            "fotos": [{"id": f.id, "url": f.url, "miniatura_320": f.miniatura_320, "miniatura_96": f.miniatura_96,
                       "principal": f.principal} for f in fotos],
            "documentos": [{"id": d.id, "tipo": d.tipo, "archivo_url": d.archivo_url, "nombre_archivo": d.nombre_archivo,
                            "vence_en": d.vence_en} for d in documentos],
            "equivalentes": len(self.lista_equivalentes(producto)),
        }

    @staticmethod
    def presentacion_compra(presentaciones):
        compra = [p for p in presentaciones if p.es_compra]
        if compra:
            return max(compra, key=lambda p: p.factor_unidades)
        return max(presentaciones, key=lambda p: p.factor_unidades) if presentaciones else None

    # ---------- Guardar ----------

    def save(self, data: dict, commit=True, permitir_sin_invima=False):
        producto_id = como_uuid(data.get("producto_id"))
        producto = self.querys.get_own(ProductoModel, producto_id, "producto", lock=True) if producto_id else None
        if producto and not producto.activo:
            raise CustomException("El producto está inactivo. Actívalo antes de editarlo.")
        campos, principios = self.validar(data, permitir_sin_invima)
        antes = self.ficha(producto) if producto else None

        if producto:
            for key, value in campos.items():
                setattr(producto, key, value)
            producto.actualizado_en = now()
            producto.actualizado_por = self.ctx["usuario_id"]
        else:
            producto = ProductoModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "creado_por": self.ctx["usuario_id"]})
            self.db.add(producto)
        self.db.flush()

        self.guardar_principios(producto, principios)
        self.guardar_presentaciones(producto, data.get("presentaciones") or [], nuevo=antes is None)
        self.minimos(producto, data)
        producto.firma_equivalencia = firma([(p["nombre"], p["valor"], p["unidad"]) for p in principios],
                                            producto.forma_farmaceutica, producto.liberacion)
        self.db.flush()
        despues = self.ficha(producto) if antes else None  # al crear no se compara nada
        if antes:
            claves = ["nombre", "categoria_id", "laboratorio_id", "forma_farmaceutica", "tipo_venta", "registro_invima",
                      "registro_invima_vence", "refrigerado", "uso_cronico", "fraccionable", "impuesto_id", "principios"]
            self.querys.audit("catalogo.producto.editar", "producto", producto.id, antes={k: antes[k] for k in claves},
                              despues={k: despues[k] for k in claves}, commit=False)
        else:
            self.querys.audit("catalogo.producto.crear", "producto", producto.id, despues={"nombre": producto.nombre}, commit=False)
        if not commit:
            return producto
        self.db.commit()
        return self.tools.output(200 if antes else 201, "Producto actualizado." if antes else "Producto creado.",
                                 filtrar(self.ctx, self.ficha(producto)))

    def validar(self, data: dict, permitir_sin_invima=False):
        nombre = clean_text(data["nombre"])
        if not nombre or not 3 <= len(nombre) <= 120:
            raise CustomException("El nombre debe tener entre 3 y 120 caracteres.")
        tipo = data.get("tipo") or "producto"
        if tipo not in TIPOS_PRODUCTO:
            raise CustomException("El tipo de producto no es válido.")
        tipo_venta = data.get("tipo_venta") or "libre"
        if tipo_venta not in TIPOS_VENTA:
            raise CustomException("El tipo de venta no es válido.")
        categoria = self.querys.get_own(CategoriaModel, data["categoria_id"], "categoría") if data.get("categoria_id") else None
        laboratorio = self.querys.laboratorio(como_uuid(data.get("laboratorio_id")), data.get("laboratorio_nombre"))
        impuesto = self.querys.get_own(ImpuestoModel, data["impuesto_id"], "impuesto") if data.get("impuesto_id") else None
        forma = clean_text(data.get("forma_farmaceutica"))
        if forma and forma not in FORMAS:
            raise CustomException("La forma farmacéutica no es válida.")
        liberacion = data.get("liberacion") or None
        if liberacion and liberacion not in LIBERACIONES:
            raise CustomException("El tipo de liberación no es válido.")
        poblacion = data.get("poblacion_objetivo") or None
        if poblacion and poblacion not in POBLACIONES:
            raise CustomException("La población objetivo no es válida.")

        principios = []
        for posicion, p in enumerate(data.get("principios") or [], start=1):
            nombre_p = clean_text(p.get("nombre"))
            try:
                valor = Decimal(str(p.get("valor")).replace(",", "."))
            except InvalidOperation:
                raise CustomException(f"La concentración del principio {posicion} no es un número.")
            if not nombre_p or valor <= 0:
                raise CustomException(f"El principio activo {posicion} necesita nombre y concentración mayor que cero.")
            if p.get("unidad") not in UNIDADES_CONCENTRACION:
                raise CustomException(f"La unidad del principio {nombre_p} no es válida.")
            principios.append({"nombre": nombre_p, "valor": valor, "unidad": p["unidad"]})
        if len({p["nombre"].lower() for p in principios}) != len(principios):
            raise CustomException("Hay un principio activo repetido.")

        # Medicamentos: principio activo, forma e INVIMA obligatorios (F1-03 §2, RN-PRO-05)
        if tipo == "producto" and self.es_medicamento(categoria, tipo_venta):
            if not principios:
                raise CustomException("Un medicamento debe tener al menos un principio activo con su concentración.")
            if not forma:
                raise CustomException("Un medicamento debe tener forma farmacéutica.")
            # La importación lo deja pasar como advertencia: queda en "Sin INVIMA" para completarlo
            if not clean_text(data.get("registro_invima")) and not permitir_sin_invima:
                raise CustomException("Un medicamento debe tener registro INVIMA.")

        refrigerado = data.get("refrigerado") is True
        temp_min, temp_max = decimas(data.get("temp_min"), "La temperatura mínima"), decimas(data.get("temp_max"), "La temperatura máxima")
        if refrigerado and (temp_min is None or temp_max is None or temp_min >= temp_max):
            raise CustomException("Un producto refrigerado necesita su rango de temperatura (mínima menor que máxima).")
        vence = date.fromisoformat(data["registro_invima_vence"]) if data.get("registro_invima_vence") else None
        servicio = tipo == "servicio"
        return {
            "nombre": nombre, "tipo": tipo, "categoria_id": categoria.id if categoria else None,
            "laboratorio_id": laboratorio.id if laboratorio else None, "marca": clean_text(data.get("marca")),
            "forma_farmaceutica": forma, "via": clean_text(data.get("via")), "liberacion": liberacion, "tipo_venta": tipo_venta,
            "poblacion_objetivo": poblacion, "refrigerado": refrigerado and not servicio,
            "uso_cronico": data.get("uso_cronico") is True and not servicio,
            "temp_min_c10": temp_min if refrigerado else None, "temp_max_c10": temp_max if refrigerado else None,
            "maneja_lote": False if servicio else data.get("maneja_lote") is not False,
            "fraccionable": False if servicio else data.get("fraccionable") is True,
            "unidad_minima": clean_text(data.get("unidad_minima")) or "unidad",
            "impuesto_id": impuesto.id if impuesto else None, "precio_incluye_impuesto": data.get("precio_incluye_impuesto") is not False,
            "registro_invima": clean_text(data.get("registro_invima")), "registro_invima_vence": vence,
            "info_cliente": clean_text(data.get("info_cliente")), "libro_grupo": clean_text(data.get("libro_grupo")),
            "rapido": data.get("rapido") is True,
            # Código único de medicamento (F4-01 tarea 4.1), copiado del maestro si viene de ahí. Formato expediente-consecutivo
            "cum": cum_limpio(data.get("cum")),
            "producto_maestro_id": como_uuid(data.get("producto_maestro_id")),
        }, principios

    def guardar_principios(self, producto, principios):
        self.db.query(ProductoPrincipioModel).filter(ProductoPrincipioModel.producto_id == producto.id).delete()
        for p in principios:
            principio = self.querys.principio(p["nombre"])
            self.db.add(ProductoPrincipioModel({"empresa_id": self.ctx["empresa_id"], "producto_id": producto.id,
                                                "principio_activo_id": principio.id, "concentracion_valor": p["valor"],
                                                "concentracion_unidad": p["unidad"]}))
        self.db.flush()

    def guardar_presentaciones(self, producto, filas: list, nuevo: bool):
        """ Presentaciones con su factor, códigos y precio. Las que ya no vienen se inactivan (nunca se borran) """
        servicio = producto.tipo == "servicio"
        if not filas:
            raise CustomException("Agrega al menos una presentación de venta.")
        if servicio and len(filas) > 1:
            raise CustomException("Un servicio tiene una sola presentación.")
        factores = []
        for posicion, fila in enumerate(filas, start=1):
            factor = entero_o_none(fila.get("factor"), f"El factor de la presentación {posicion}")
            if not factor or factor < 1:
                raise CustomException(f"El factor de la presentación {posicion} debe ser un entero de 1 o más.")
            factores.append(factor)
        if len(set(factores)) != len(factores):
            raise CustomException("Dos presentaciones no pueden tener el mismo factor de unidades.")
        if not any(f.get("es_venta") is not False for f in filas):
            raise CustomException("Al menos una presentación debe ser de venta.")
        if producto.fraccionable:
            if 1 not in factores:
                raise CustomException(f"Un producto fraccionable necesita la presentación de 1 {producto.unidad_minima} (factor 1).")
            if not any(f.get("cerrada") for f in filas):
                raise CustomException("Indica cuál es la presentación cerrada (la caja de referencia).")

        puede_precio = self.ctx["permisos"].get("catalogo.precios") == "directo"
        existentes = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(PresentacionModel.producto_id == producto.id).all()}
        vistas, cerrada, reporte = set(), None, None
        for fila in filas:
            presentacion_id = como_uuid(fila.get("id"))
            presentacion = existentes.get(presentacion_id) if presentacion_id else None
            if presentacion_id and not presentacion:
                raise CustomException("Una de las presentaciones no es de este producto.")
            nombre = clean_text(fila.get("nombre"))
            if not nombre:
                raise CustomException("Cada presentación necesita nombre (Caja x50, Blíster x10, Unidad…).")
            precio = entero_o_none(fila.get("precio"), f"El precio de {nombre}")
            maximo = entero_o_none(fila.get("precio_maximo"), f"El precio máximo regulado de {nombre}")
            if maximo is not None and maximo <= 0:
                raise CustomException(f"El precio máximo regulado de {nombre} debe ser mayor que cero.")
            valores = {"nombre": nombre, "factor_unidades": int(fila["factor"]), "es_venta": fila.get("es_venta") is not False,
                       "es_compra": fila.get("es_compra") is True, "activo": True}
            if presentacion:
                for key, value in valores.items():
                    setattr(presentacion, key, value)
            else:
                presentacion = PresentacionModel({**valores, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "producto_id": producto.id})
                self.db.add(presentacion)
                self.db.flush()
            # El precio máximo regulado (RN-PRM-09) también es un precio: necesita catalogo.precios
            if maximo != presentacion.precio_maximo:
                if not puede_precio:
                    raise CustomException("No tienes permiso para cambiar precios.", 403)
                if maximo is not None and not nuevo:
                    sobre = self.db.execute(text("SELECT max(precio) FROM precio_lista WHERE presentacion_id = :p"), {"p": presentacion.id}).scalar()
                    if sobre is not None and sobre > maximo:
                        raise CustomException(f"{nombre} tiene un precio de lista de ${sobre:,} por encima de ese máximo: bájalo primero."
                                              .replace(",", "."), 409, {"codigo": "precio_sobre_maximo"})
                self.querys.audit("catalogo.precio_maximo.cambiar", "presentacion", presentacion.id, antes={"precio_maximo": presentacion.precio_maximo},
                                  despues={"precio_maximo": maximo}, commit=False)
                presentacion.precio_maximo = maximo
            # El precio necesita catalogo.precios; quien solo edita el catálogo no lo cambia
            if precio != presentacion.precio_base:
                if not puede_precio:
                    if not nuevo or precio is not None:
                        raise CustomException("No tienes permiso para cambiar precios.", 403)
                else:
                    self.cambiar_precio(presentacion, precio)
            self.guardar_codigos(presentacion, fila.get("codigos") or [], fila.get("generar_interno") is True)
            vistas.add(presentacion.id)
            if fila.get("cerrada"):
                cerrada = presentacion
            if fila.get("cum_reporte"):
                reporte = presentacion
        for presentacion_id, presentacion in existentes.items():
            if presentacion_id not in vistas and presentacion.activo:
                presentacion.activo = False
                self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.presentacion_id == presentacion_id).update({"activo": False})
        producto.presentacion_cerrada_id = cerrada.id if (cerrada and producto.fraccionable) else None
        # Presentación comercial a la que corresponde el CUM: la del reporte SISMED (RN-SIS-02)
        producto.cum_presentacion_id = reporte.id if reporte else None
        if presentacion_sobre_maximo := next((p for p in self.querys.scoped(PresentacionModel).filter(
                PresentacionModel.producto_id == producto.id, PresentacionModel.activo.is_(True)).all()
                if p.precio_maximo is not None and p.precio_base is not None and p.precio_base > p.precio_maximo), None):
            raise CustomException(f"El precio de {presentacion_sobre_maximo.nombre} supera su precio máximo regulado "
                                  f"(${presentacion_sobre_maximo.precio_maximo:,}).".replace(",", "."), 409, {"codigo": "precio_sobre_maximo"})
        self.db.flush()

    def cambiar_precio(self, presentacion, precio, lista_id=None):
        """ Cada cambio de precio queda en historial_precio (solo inserción) y en la auditoría (F1-03 §5) """
        exigir_maximo(self.db, presentacion, precio)
        anterior = presentacion.precio_base
        presentacion.precio_base = precio
        if precio is not None:
            self.db.add(HistorialPrecioModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "presentacion_id": presentacion.id,
                                              "lista_precios_id": lista_id, "precio_anterior": anterior, "precio_nuevo": precio,
                                              "usuario_id": self.ctx["usuario_id"]}))
        self.querys.audit("catalogo.precio.cambiar", "presentacion", presentacion.id, antes={"precio": anterior},
                          despues={"precio": precio}, commit=False)

    def agregar_codigo(self, data: dict):
        """ "Código no encontrado" en la caja (F2-01 §2.4): asignar el código leído a una presentación que ya existe """
        presentacion = self.querys.get_own(PresentacionModel, data["presentacion_id"], "presentación")
        actuales = self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.presentacion_id == presentacion.id,
                                                                CodigoBarrasModel.activo.is_(True)).all()
        filas = [{"codigo": c.codigo, "principal": c.principal} for c in actuales]
        nuevo = cods.limpiar(data["codigo"])
        if nuevo in [f["codigo"] for f in filas]:
            raise CustomException(f"El código {nuevo} ya es de esta presentación.")
        self.guardar_codigos(presentacion, filas + [{"codigo": nuevo, "principal": not filas}], False)
        self.db.commit()
        producto = self.db.get(ProductoModel, presentacion.producto_id)
        return self.tools.output(200, f"El código {nuevo} quedó en {producto.nombre} · {presentacion.nombre}.",
                                 {"codigo": nuevo, "producto_id": producto.id, "presentacion_id": presentacion.id})

    def guardar_codigos(self, presentacion, filas: list, generar_interno: bool):
        """ RN-COD-01 a 04: validados, únicos en la empresa, varios por presentación con uno principal """
        actuales = {c.codigo: c for c in self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.presentacion_id == presentacion.id).all()}
        pedidos = []
        for fila in filas:
            codigo = cods.limpiar(fila.get("codigo") if isinstance(fila, dict) else fila)
            if codigo:
                pedidos.append((codigo, isinstance(fila, dict) and fila.get("principal") is True))
        if generar_interno:
            pedidos.append((cods.interno(self.querys.siguiente("codigo_interno")), not pedidos))
        if len({c for c, _ in pedidos}) != len(pedidos):
            raise CustomException(f"Hay un código repetido en {presentacion.nombre}.")
        if pedidos and not any(p for _, p in pedidos):
            pedidos[0] = (pedidos[0][0], True)
        for codigo, principal in pedidos:
            tipo, error = cods.clasificar(codigo)
            if error:
                raise CustomException(error)
            existente = actuales.get(codigo) or self.querys.codigo_existente(codigo)
            if existente and existente.presentacion_id != presentacion.id and existente.activo:
                otra = self.db.get(PresentacionModel, existente.presentacion_id)
                dueno = self.db.get(ProductoModel, otra.producto_id)
                raise CustomException(f"El código {codigo} ya es de «{dueno.nombre} · {otra.nombre}».")
            if existente:
                existente.presentacion_id, existente.activo, existente.principal, existente.tipo = presentacion.id, True, principal, tipo
            else:
                self.db.add(CodigoBarrasModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "presentacion_id": presentacion.id,
                                               "codigo": codigo, "tipo": tipo, "principal": principal}))
                self.querys.audit("catalogo.codigo.agregar", "presentacion", presentacion.id, despues={"codigo": codigo}, commit=False)
        quedan = {c for c, _ in pedidos}
        for codigo, fila in actuales.items():
            if codigo not in quedan and fila.activo:
                fila.activo = False
                self.querys.audit("catalogo.codigo.quitar", "presentacion", presentacion.id, antes={"codigo": codigo}, commit=False)
        self.db.flush()

    def minimos(self, producto, data):
        """ Mínimo y máximo se escriben en la presentación de compra y se guardan en unidades (F1-03 §2) """
        presentaciones = self.querys.presentaciones([producto.id]).get(producto.id, [])
        compra = self.presentacion_compra(presentaciones)
        factor = compra.factor_unidades if compra else 1
        minimo = entero_o_none(data.get("minimo"), "El mínimo")
        maximo = entero_o_none(data.get("maximo"), "El máximo")
        if minimo is not None and maximo is not None and maximo < minimo:
            raise CustomException("El máximo no puede ser menor que el mínimo.")
        producto.minimo_u = minimo * factor if minimo is not None else None
        producto.maximo_u = maximo * factor if maximo is not None else None

    # ---------- Estado ----------

    # Nunca se borra (RG-03): se inactiva y deja de venderse; su historia queda
    def change_status(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto", lock=True)
        producto.activo = data["activo"] is True
        producto.actualizado_en, producto.actualizado_por = now(), self.ctx["usuario_id"]
        self.querys.audit("catalogo.producto.activar" if producto.activo else "catalogo.producto.inactivar", "producto", producto.id,
                          motivo=clean_text(data.get("motivo")), commit=False)
        self.db.commit()
        return self.tools.output(200, "Producto activado." if producto.activo else "Producto inactivado.")

    # ---------- Códigos ----------

    # Escanear en caja o en el formulario: código → presentación propia, o datos del catálogo maestro (RN-PRO-02)
    def resolver_codigo(self, data: dict):
        texto = data["codigo"]
        gs1 = None
        if len(texto) > 16 or texto.startswith(("]d2", "(01)", "01")) and len(texto) > 14:
            try:
                gs1 = cods.analizar_gs1(texto)
                texto = gs1["ean13"]
            except ValueError:
                gs1 = None
        codigo = cods.limpiar(texto)
        fila = self.querys.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.codigo == codigo, CodigoBarrasModel.activo.is_(True)).first()
        if fila:
            presentacion = self.db.get(PresentacionModel, fila.presentacion_id)
            producto = self.db.get(ProductoModel, presentacion.producto_id)
            return self.tools.output(200, "Código encontrado.", {
                "origen": "propio", "codigo": codigo, "gs1": gs1, "producto_id": producto.id, "producto": producto.nombre,
                "producto_activo": producto.activo,
                "presentacion": {"id": presentacion.id, "nombre": presentacion.nombre, "factor": presentacion.factor_unidades,
                                 "precio": presentacion.precio_base}})
        maestro = self.db.query(ProductoMaestroModel).filter(ProductoMaestroModel.gtin.in_([codigo, codigo.zfill(14)])).first()
        if maestro:
            return self.tools.output(200, "Está en el catálogo maestro.", {"origen": "maestro", "codigo": codigo, "gs1": gs1,
                                                                           "maestro": self.maestro_dict(maestro)})
        return self.tools.output(200, "Código nuevo.", {"origen": None, "codigo": codigo, "gs1": gs1})

    def analizar_gs1(self, data: dict):
        try:
            resultado = cods.analizar_gs1(data["cadena"])
        except ValueError as error:
            raise CustomException(str(error))
        return self.tools.output(200, "Código GS1.", resultado)

    @staticmethod
    def maestro_dict(m):
        return {"id": m.id, "gtin": m.gtin, "nombre": m.nombre, "forma_farmaceutica": m.forma_farmaceutica, "via": m.via,
                "liberacion": m.liberacion, "laboratorio": m.laboratorio, "registro_invima": m.registro_invima, "cum": m.cum,
                "tipo_venta": m.tipo_venta, "principios": m.principios or [], "foto_url": m.foto_url, "verificado": m.verificado}

    # ---------- Equivalencias ----------

    def lista_equivalentes(self, producto):
        """ Automáticos por firma, más los agregados a mano, menos los excluidos a mano (F1-03 §6) """
        reglas = self.querys.reglas_manuales(producto.id)
        automaticos = {p.id: p for p in self.querys.equivalentes_automaticos(producto) if reglas.get(p.id) != "excluir"}
        agregados = [como_uuid(i) for i, tipo in reglas.items() if tipo == "agregar" and i not in automaticos]
        for p in self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_(agregados), ProductoModel.activo.is_(True)).all() if agregados else []:
            automaticos[p.id] = p
        return [{"producto": p, "origen": "manual" if reglas.get(p.id) == "agregar" else "automatico"} for p in automaticos.values()]

    def equivalentes(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        lista = self.lista_equivalentes(producto)
        resumen = {r["id"]: r for r in self.resumenes([x["producto"] for x in lista])}
        reglas = self.querys.reglas_manuales(producto.id)
        excluidos = [p for p in self.querys.equivalentes_automaticos(producto) if reglas.get(p.id) == "excluir"]
        return self.tools.output(200, "Equivalentes.", filtrar(self.ctx, {
            "equivalentes": [{**resumen[x["producto"].id], "origen": x["origen"]} for x in lista],
            "excluidos": [{"id": p.id, "nombre": p.nombre} for p in excluidos],
        }))

    def equivalencia_manual(self, data: dict):
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        otro = self.querys.get_own(ProductoModel, data["equivalente_id"], "producto equivalente")
        if producto.id == otro.id:
            raise CustomException("Un producto no es equivalente de sí mismo.")
        accion = data["accion"]
        regla = self.querys.scoped(EquivalenciaManualModel).filter(EquivalenciaManualModel.producto_id == producto.id,
                                                                   EquivalenciaManualModel.equivalente_id == otro.id).first()
        if accion == "quitar":
            if regla:
                self.db.delete(regla)
        elif regla:
            regla.tipo = accion
        else:
            self.db.add(EquivalenciaManualModel({"empresa_id": self.ctx["empresa_id"], "producto_id": producto.id,
                                                 "equivalente_id": otro.id, "tipo": accion, "creado_por": self.ctx["usuario_id"]}))
        self.querys.audit(f"catalogo.equivalencia.{accion}", "producto", producto.id, despues={"equivalente": otro.nombre}, commit=False)
        self.db.commit()
        return self.tools.output(200, {"agregar": "Equivalente agregado.", "excluir": "Equivalente excluido.",
                                       "quitar": "Regla manual quitada."}[accion])
