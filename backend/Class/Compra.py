import copy
import math
import uuid
from datetime import date, timedelta
from sqlalchemy import or_, func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, fecha_local
from Utils.parametros import parametro
from Utils.inventario import ServicioInventario, formato
from Utils.autorizacion import consumir
from Utils.visibilidad import filtrar
from Utils import idempotencia
from Querys.compras import ComprasQuerys
from Models.proveedor_model import ProveedorModel
from Models.compra_borrador_model import CompraBorradorModel
from Models.compra_model import CompraModel
from Models.compra_linea_model import CompraLineaModel
from Models.devolucion_proveedor_model import DevolucionProveedorModel, DevolucionProveedorLineaModel, MOTIVOS_DEVOLUCION_PROVEEDOR
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.impuesto_model import ImpuestoModel
from Models.laboratorio_model import LaboratorioModel
from Models.lote_model import LoteModel, SIN_LOTE
from Models.ubicacion_model import UbicacionModel
from Models.existencia_model import ExistenciaModel
from Models.usuario_model import UsuarioModel
from Models.sede_model import SedeModel
from Models.empresa_model import EmpresaModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.producto_proveedor_model import ProductoProveedorModel
from Models.venta_perdida_model import VentaPerdidaModel
from Utils import factura_xml
from Utils import nit as nits
from Utils.imagenes import decodificar
from Utils.archivos import generar_xlsx, respuesta_archivo
from Class.Ubicacion import Ubicacion

CAMPOS_ENCABEZADO = ["proveedor_id", "factura_numero", "fecha_factura", "forma_pago", "plazo_dias", "retenciones", "observacion"]
CAMPOS_LINEA = ["clave", "producto_id", "presentacion_id", "cantidad", "costo", "lote", "vence_en", "ubicacion_id", "precio_venta"]
MAX_LINEAS = 300


def entero(valor):
    """ Entero o None (los campos vacíos del borrador) """
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise CustomException(f"«{valor}» no es un número entero.")


def fecha(valor):
    if valor in (None, ""):
        return None
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise CustomException(f"La fecha «{valor}» no es válida.")


def pct(valor: float) -> str:
    """ 4,6 (coma decimal, sin ceros de más) """
    return f"{valor:g}".replace(".", ",")


def _cantidad_cero(texto) -> bool:
    try:
        return float(texto) <= 0
    except (TypeError, ValueError):
        return False


def plural(n: int, singular: str, plural_: str = None) -> str:
    return f"{n} {singular if n == 1 else (plural_ or singular + 's')}"


class Compra:
    """ Compras (11-04, boceto 14). La factura se digita en un borrador (se puede guardar y seguir después, o terminarla otra
        persona); al confirmar nace la compra, de solo inserción, en una transacción con idempotencia: lotes, movimientos de
        entrada, costo promedio y, si se pidió, el precio de venta nuevo. Se corrige con devolución al proveedor (RN-COM-03) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = ComprasQuerys(db, ctx)
        self.servicio = ServicioInventario(db, ctx)

    # ---------- Parámetros ----------

    def umbral_variacion(self) -> float:
        return float((parametro(self.db, self.ctx["empresa_id"], "compra_variacion_costo_pct") or {}).get("valor", 3))

    def costo_con_iva(self) -> bool:
        return bool((parametro(self.db, self.ctx["empresa_id"], "compra_costo_con_iva") or {}).get("valor", False))

    def rojo_dias(self) -> int:
        return int((parametro(self.db, self.ctx["empresa_id"], "semaforo_vencimiento") or {}).get("rojo_dias", 30))

    # ---------- Lista ----------

    def list(self, data: dict):
        sede = Ubicacion(self.db, self.ctx).sede(data)
        borradores = self.querys.scoped(CompraBorradorModel).filter(CompraBorradorModel.sede_id == sede.id,
                                                                    CompraBorradorModel.estado == "abierto").order_by(
            CompraBorradorModel.actualizado_en.desc()).all()
        query = self.querys.scoped(CompraModel).filter(CompraModel.sede_id == sede.id)
        texto = clean_text(data.get("q"))
        if texto:
            query = query.join(ProveedorModel, ProveedorModel.id == CompraModel.proveedor_id).filter(
                or_(CompraModel.factura_numero.ilike(f"%{texto}%"), ProveedorModel.nombre.ilike(f"%{texto}%")))
        if data.get("forma_pago") in ("contado", "credito"):
            query = query.filter(CompraModel.forma_pago == data["forma_pago"])
        if data.get("proveedor_id"):
            query = query.filter(CompraModel.proveedor_id == como_uuid(data["proveedor_id"]))
        compras = query.order_by(CompraModel.creado_en.desc()).limit(200).all()
        proveedores = {p.id: p for p in self.querys.scoped(ProveedorModel).filter(
            ProveedorModel.id.in_({c.proveedor_id for c in compras} | {como_uuid((b.datos or {}).get("proveedor_id")) for b in borradores}
                                  or {None})).all()}
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(
            UsuarioModel.id.in_({c.usuario_id for c in compras} | {b.usuario_id for b in borradores} or {None})).all()}
        lineas = self.contar_lineas([c.id for c in compras])
        devuelto = self.querys.devuelto_por_compra([c.id for c in compras])
        hoy = fecha_local()
        return self.tools.output(200, "Compras.", {
            "sede": {"id": sede.id, "nombre": sede.nombre},
            "borradores": [{
                "id": b.id, "proveedor": (proveedores.get(como_uuid((b.datos or {}).get("proveedor_id"))) or ProveedorModel({"nombre": None})).nombre,
                "factura_numero": (b.datos or {}).get("factura_numero"), "lineas": len((b.datos or {}).get("lineas") or []),
                "origen": b.origen, "usuario": usuarios.get(b.usuario_id), "actualizado_en": b.actualizado_en} for b in borradores],
            "compras": [{
                "id": c.id, "recibida_en": c.creado_en, "proveedor": proveedores[c.proveedor_id].nombre, "proveedor_id": c.proveedor_id,
                "factura_numero": c.factura_numero, "fecha_factura": c.fecha_factura, "origen": c.origen, "forma_pago": c.forma_pago,
                "vence_en": c.vence_en, "vencida": c.forma_pago == "credito" and c.vence_en and c.vence_en < hoy,
                "total": c.total, "devuelto": devuelto.get(c.id, 0), "lineas": lineas.get(c.id, 0),
                "usuario": usuarios.get(c.usuario_id)} for c in compras],
        })

    def contar_lineas(self, compra_ids) -> dict:
        from sqlalchemy import func
        if not compra_ids:
            return {}
        return dict(self.querys.scoped(CompraLineaModel).with_entities(CompraLineaModel.compra_id, func.count(CompraLineaModel.id)).filter(
            CompraLineaModel.compra_id.in_(compra_ids)).group_by(CompraLineaModel.compra_id).all())

    # ---------- Borrador ----------

    def borrador(self, data: dict):
        b = self.querys.get_own(CompraBorradorModel, data["borrador_id"], "borrador")
        return self.tools.output(200, "Compra en registro.", filtrar(self.ctx, self.armar(b)))

    def guardar(self, data: dict):
        """ Crea o actualiza el borrador con lo que se lleva digitado; devuelve el borrador completo con valores y avisos """
        datos = self.limpiar(data.get("datos") or {})
        if data.get("borrador_id"):
            b = self.querys.get_own(CompraBorradorModel, data["borrador_id"], "borrador", lock=True)
            if b.estado != "abierto":
                raise CustomException("Esa compra ya se confirmó o se descartó." if b.estado == "confirmado" else "Esa compra se descartó.", 409)
            b.datos = self.completar(self.conservar(datos, b.datos or {}), b.sede_id)
            b.actualizado_por = self.ctx["usuario_id"]
            b.actualizado_en = now()
        else:
            sede = Ubicacion(self.db, self.ctx).sede(data)
            b = CompraBorradorModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id,
                                     "usuario_id": self.ctx["usuario_id"], "origen": "manual", "estado": "abierto",
                                     "datos": self.completar(datos, sede.id), "actualizado_por": self.ctx["usuario_id"]})
            self.db.add(b)
        self.db.flush()
        respuesta = self.armar(b)
        self.db.commit()
        return self.tools.output(200, "Compra guardada.", filtrar(self.ctx, respuesta))

    @staticmethod
    def conservar(datos: dict, anteriores: dict) -> dict:
        """ Lo que solo pone el servidor (lo que vino del XML) no se pierde cuando la pantalla guarda lo digitado """
        for k in ("cufe", "total_xml", "archivo", "sin_relacionar", "omitidas"):
            if k in anteriores:
                datos[k] = anteriores[k]
        xml = {l["clave"]: l["xml"] for l in anteriores.get("lineas") or [] if l.get("xml")}
        for l in datos["lineas"]:
            if l["clave"] in xml:
                l["xml"] = xml[l["clave"]]
        return datos

    def limpiar(self, datos: dict) -> dict:
        limpio = {k: datos.get(k) for k in CAMPOS_ENCABEZADO if datos.get(k) not in (None, "")}
        if limpio.get("factura_numero"):
            limpio["factura_numero"] = clean_text(str(limpio["factura_numero"])).upper()[:40]
        if limpio.get("observacion"):
            limpio["observacion"] = clean_text(str(limpio["observacion"]))[:300]
        if limpio.get("forma_pago") and limpio["forma_pago"] not in ("contado", "credito"):
            raise CustomException("La forma de pago no es válida.")
        for k in ("plazo_dias", "retenciones"):
            if k in limpio:
                limpio[k] = entero(limpio[k])
                if limpio[k] < 0:
                    raise CustomException("Los valores no pueden ser negativos.")
        if limpio.get("fecha_factura"):
            limpio["fecha_factura"] = str(fecha(limpio["fecha_factura"]))
        lineas = []
        for linea in (datos.get("lineas") or [])[:MAX_LINEAS]:
            if not isinstance(linea, dict) or not como_uuid(linea.get("producto_id")):
                continue
            nueva = {k: linea.get(k) for k in CAMPOS_LINEA if linea.get(k) not in (None, "")}
            nueva["clave"] = str(nueva.get("clave") or uuid.uuid4().hex)[:40]
            for k in ("cantidad", "costo", "precio_venta"):
                if k in nueva:
                    nueva[k] = entero(nueva[k])
                    if nueva[k] < 0:
                        raise CustomException("Las cantidades y los valores no pueden ser negativos.")
            if nueva.get("lote"):
                nueva["lote"] = clean_text(str(nueva["lote"])).upper()[:40]
            if nueva.get("vence_en"):
                nueva["vence_en"] = str(fecha(nueva["vence_en"]))
            lineas.append(nueva)
        limpio["lineas"] = lineas
        return limpio

    def completar(self, datos: dict, sede_id) -> dict:
        """ Lo que el sistema llena solo: presentación de compra, ubicación predeterminada y el plazo del proveedor """
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(
            ProductoModel.id.in_({como_uuid(l["producto_id"]) for l in datos["lineas"]} or {None})).all()}
        presentaciones = self.querys.presentaciones(list(productos))
        for linea in datos["lineas"]:
            producto = productos.get(como_uuid(linea["producto_id"]))
            if not producto:
                raise CustomException("Uno de los productos no existe.", 404)
            if producto.tipo == "servicio":
                raise CustomException(f"«{producto.nombre}» es un servicio: no se compra para inventario.")
            propias = presentaciones.get(producto.id, [])
            if not linea.get("presentacion_id") or como_uuid(linea["presentacion_id"]) not in {p.id for p in propias}:
                compra = self.querys_presentacion_compra(propias)
                linea["presentacion_id"] = str(compra.id) if compra else None
            if not linea.get("ubicacion_id") and producto.ubicacion_defecto_id:
                defecto = self.db.get(UbicacionModel, producto.ubicacion_defecto_id)
                if defecto and defecto.sede_id == sede_id and defecto.activo:
                    linea["ubicacion_id"] = str(defecto.id)
        if datos.get("proveedor_id") and "plazo_dias" not in datos and datos.get("forma_pago") == "credito":
            proveedor = self.db.get(ProveedorModel, como_uuid(datos["proveedor_id"]))
            if proveedor:
                datos["plazo_dias"] = proveedor.plazo_dias
        return datos

    @staticmethod
    def querys_presentacion_compra(presentaciones):
        compra = [p for p in presentaciones if p.es_compra]
        if compra:
            return max(compra, key=lambda p: p.factor_unidades)
        return max(presentaciones, key=lambda p: p.factor_unidades) if presentaciones else None

    def descartar(self, data: dict):
        b = self.querys.get_own(CompraBorradorModel, data["borrador_id"], "borrador", lock=True)
        if b.estado != "abierto":
            raise CustomException("Esa compra ya no está en registro.", 409)
        b.estado = "descartado"
        b.actualizado_por = self.ctx["usuario_id"]
        b.actualizado_en = now()
        self.querys.audit("compras.borrador.descartar", "compra_borrador", b.id,
                          despues={"factura": (b.datos or {}).get("factura_numero"), "lineas": len((b.datos or {}).get("lineas") or [])}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Compra descartada.", {"id": b.id})

    # ---------- Valores y avisos ----------

    def armar(self, b) -> dict:
        """ El borrador con todo lo que la pantalla muestra: datos de cada producto, valores, margen, variación de costo y avisos.
            Los avisos que bloquean impiden confirmar; los demás solo informan """
        datos = b.datos or {}
        hoy = fecha_local()
        ver_costos = bool(self.ctx["permisos"].get("ver.costos"))
        con_iva = self.costo_con_iva()
        umbral = self.umbral_variacion()
        rojo = self.rojo_dias()
        sede = self.db.get(SedeModel, b.sede_id)
        lineas_datos = datos.get("lineas") or []
        producto_ids = list({como_uuid(l["producto_id"]) for l in lineas_datos})
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_(producto_ids or [None])).all()}
        presentaciones = self.querys.presentaciones(producto_ids)
        impuestos = {i.id: i for i in self.querys.scoped(ImpuestoModel).all()}
        laboratorios = {l.id: l.nombre for l in self.querys.scoped(LaboratorioModel).filter(
            LaboratorioModel.id.in_({p.laboratorio_id for p in productos.values()} or {None})).all()}
        ubicaciones = {u.id: u for u in self.querys.scoped(UbicacionModel).filter(
            UbicacionModel.id.in_({como_uuid(l.get("ubicacion_id")) for l in lineas_datos} or {None})).all()}
        anteriores, referencia = self.referencias_costo(producto_ids, b.sede_id)
        proveedor = self.db.get(ProveedorModel, como_uuid(datos.get("proveedor_id"))) if datos.get("proveedor_id") else None

        lineas, avisos = [], []
        sin_lote, sin_ubicacion, sin_valores = [], [], []
        subtotal = impuestos_total = 0
        for l in lineas_datos:
            producto = productos.get(como_uuid(l["producto_id"]))
            if not producto:
                continue
            propias = presentaciones.get(producto.id, [])
            presentacion = next((p for p in propias if p.id == como_uuid(l.get("presentacion_id"))), None)
            factor = presentacion.factor_unidades if presentacion else 1
            impuesto = impuestos.get(producto.impuesto_id)
            bp = (impuesto.porcentaje_bp or 0) if impuesto and impuesto.tipo == "iva" else 0
            cantidad, costo = l.get("cantidad"), l.get("costo")
            linea_subtotal = cantidad * costo if cantidad is not None and costo is not None else None
            linea_iva = round(linea_subtotal * bp / 10000) if linea_subtotal is not None else None
            if linea_subtotal is not None:
                subtotal += linea_subtotal
                impuestos_total += linea_iva
            faltan = []
            if not cantidad:
                faltan.append("cantidad")
            if costo is None:
                faltan.append("costo")
            if producto.maneja_lote and not l.get("lote"):
                faltan.append("lote")
            if producto.maneja_lote and not l.get("vence_en"):
                faltan.append("vence")
            if not l.get("ubicacion_id"):
                faltan.append("ubicacion")
            if "lote" in faltan or "vence" in faltan:
                sin_lote.append(producto.nombre)
            if "ubicacion" in faltan:
                sin_ubicacion.append(producto.nombre)
            if "cantidad" in faltan or "costo" in faltan:
                sin_valores.append(producto.nombre)

            ubicacion = ubicaciones.get(como_uuid(l.get("ubicacion_id")))
            problemas = []
            if l.get("ubicacion_id") and (not ubicacion or ubicacion.sede_id != b.sede_id):
                problemas.append("La ubicación no es de esta sede.")
            elif ubicacion:
                try:
                    self.servicio.validar_destino(producto, ubicacion)
                except CustomException as e:
                    problemas.append(e.message if hasattr(e, "message") else str(e))
            vence = fecha(l.get("vence_en")) if producto.maneja_lote else None
            linea_avisos = []
            if vence and vence < hoy:
                problemas.append(f"El lote {l.get('lote') or ''} de «{producto.nombre}» ya venció: no se recibe para la venta.")
            elif vence and (vence - hoy).days <= rojo:
                linea_avisos.append(f"Vence en {plural((vence - hoy).days, 'día')}")
            if producto.maneja_lote and l.get("lote") and vence and self.servicio.mismo_numero_otra_fecha(producto, l["lote"], vence):
                linea_avisos.append(f"El lote {l['lote']} ya existe con otra fecha de vencimiento")

            # Costo por unidad mínima tal como entraría al inventario, y la variación frente a la última compra (RN-COM-04)
            costo_unitario = None
            if costo is not None:
                por_presentacion = costo + (round(costo * bp / 10000) if con_iva else 0)
                costo_unitario = round(por_presentacion * 1000 / factor)
            anterior = anteriores.get(producto.id)
            variacion = round((costo_unitario - anterior) * 100 / anterior, 1) if costo_unitario is not None and anterior else None
            precio_actual = presentacion.precio_base if presentacion and presentacion.es_venta else None
            vendible = bool(presentacion and presentacion.es_venta)
            precio = l.get("precio_venta") if (vendible and l.get("precio_venta") is not None) else precio_actual
            margen = None
            if precio and costo is not None:
                base = precio * 10000 / (10000 + bp) if (producto.precio_incluye_impuesto and bp) else precio
                margen = round((base - costo) * 100 / base, 1) if base else None
            if ver_costos and variacion is not None and abs(variacion) >= umbral:
                avisos.append({"nivel": "aviso", "tipo": "costo", "clave": l["clave"], "accion": "Revisar precio",
                               "texto": f"{producto.nombre} {'subió' if variacion > 0 else 'bajó'} {pct(abs(variacion))} % de costo"})
            if producto.refrigerado:
                avisos.append({"nivel": "info", "tipo": "frio", "clave": l["clave"], "accion": "Refrigerado",
                               "texto": f"{producto.nombre}: verificar cadena de frío"})
            for p in problemas:
                avisos.append({"nivel": "bloquea", "tipo": "ubicacion", "clave": l["clave"], "accion": "Corregir", "texto": p})
            xml = l.get("xml") or {}
            if xml and round(xml.get("iva_pct") or 0) != round(bp / 100):
                avisos.append({"nivel": "aviso", "tipo": "iva", "clave": l["clave"], "accion": "Revisar",
                               "texto": f"{producto.nombre}: la factura trae IVA {pct(xml.get('iva_pct') or 0)} % y el producto tiene {pct(bp / 100)} %"})

            lineas.append({
                "clave": l["clave"], "producto_id": producto.id, "producto": producto.nombre, "laboratorio": laboratorios.get(producto.laboratorio_id),
                "maneja_lote": producto.maneja_lote, "refrigerado": producto.refrigerado, "tipo_venta": producto.tipo_venta,
                "unidad_minima": producto.unidad_minima,
                "presentaciones": [{"id": p.id, "nombre": p.nombre, "factor": p.factor_unidades, "es_compra": p.es_compra, "es_venta": p.es_venta}
                                   for p in propias],
                "presentacion_id": presentacion.id if presentacion else None, "presentacion": presentacion.nombre if presentacion else None,
                "factor": factor, "cantidad": cantidad, "unidades": cantidad * factor if cantidad else None,
                "lote": l.get("lote"), "vence_en": l.get("vence_en"), "ubicacion_id": l.get("ubicacion_id"),
                "ubicacion": ubicacion.nombre if ubicacion else None, "costo_factura": costo, "impuesto_pct": bp / 100,
                "subtotal": linea_subtotal, "impuesto_valor": linea_iva,
                "costo_anterior": round(anterior * factor / 1000) if anterior else None, "variacion_costo": variacion,
                "costo_referencia": referencia.get(producto.id),
                "precio_actual": precio_actual, "precio_venta": precio, "precio_cambia": vendible and precio is not None and precio != precio_actual,
                "margen": margen, "faltan": faltan, "problemas": problemas, "avisos": linea_avisos,
                "en_factura": xml.get("descripcion"),
            })
        if sin_lote:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "lote", "accion": "Completar",
                              "texto": f"{plural(len(sin_lote), 'producto')} sin lote ni vencimiento"})
        if sin_ubicacion:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "ubicacion", "accion": "Completar",
                              "texto": f"{plural(len(sin_ubicacion), 'producto')} sin ubicación"})
        if sin_valores:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "valores", "accion": "Completar",
                              "texto": f"{plural(len(sin_valores), 'producto')} sin cantidad o costo"})
        encabezado = []
        if not proveedor:
            encabezado.append("el proveedor")
        if not datos.get("factura_numero"):
            encabezado.append("el número de factura")
        if not datos.get("fecha_factura"):
            encabezado.append("la fecha de la factura")
        if encabezado:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "encabezado", "accion": "Completar", "texto": "Falta " + ", ".join(encabezado)})
        if proveedor and not proveedor.activo:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "encabezado", "accion": "Cambiar", "texto": f"El proveedor {proveedor.nombre} está inactivo"})
        if proveedor and datos.get("factura_numero") and self.querys.factura_repetida(proveedor.id, datos["factura_numero"]):
            avisos.insert(0, {"nivel": "bloquea", "tipo": "repetida", "accion": "Revisar",
                              "texto": f"La factura {datos['factura_numero']} de {proveedor.nombre} ya se registró"})
        fecha_factura = fecha(datos.get("fecha_factura"))
        if fecha_factura and fecha_factura > hoy:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "encabezado", "accion": "Corregir", "texto": "La fecha de la factura es futura"})
        sin_relacionar = datos.get("sin_relacionar") or []
        if not lineas and not sin_relacionar:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "lineas", "accion": "Agregar", "texto": "Agrega los productos de la factura"})
        if sin_relacionar:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "relacionar", "accion": "Relacionar",
                              "texto": f"{plural(len(sin_relacionar), 'producto')} de la factura sin relacionar con el catálogo"})
        if datos.get("cufe") and self.querys.scoped(CompraModel).filter(CompraModel.cufe == datos["cufe"]).first():
            avisos.insert(0, {"nivel": "bloquea", "tipo": "repetida", "accion": "Revisar", "texto": "Esa factura electrónica (CUFE) ya se registró"})

        forma_pago = datos.get("forma_pago") or "contado"
        plazo = datos.get("plazo_dias") if datos.get("plazo_dias") is not None else (proveedor.plazo_dias if proveedor else 0)
        vence_en = fecha_factura + timedelta(days=plazo) if forma_pago == "credito" and fecha_factura else None
        retenciones = datos.get("retenciones") or 0
        total = subtotal + impuestos_total
        if retenciones > total:
            avisos.insert(0, {"nivel": "bloquea", "tipo": "valores", "accion": "Corregir", "texto": "Las retenciones superan el total de la factura"})
        # Con el XML se compara el total calculado con el de la factura (tolerancia: un peso por línea, por redondeo)
        total_xml = datos.get("total_xml")
        if total_xml and not sin_relacionar and abs(total - total_xml) > max(len(lineas), 1):
            avisos.append({"nivel": "aviso", "tipo": "total", "accion": "Revisar",
                           "texto": f"El total calculado ({total:,} pesos) no coincide con el de la factura ({total_xml:,} pesos)".replace(",", ".")})
        usuario = self.db.get(UsuarioModel, b.usuario_id)
        return {
            "id": b.id, "estado": b.estado, "origen": b.origen, "sede": {"id": sede.id, "nombre": sede.nombre},
            "usuario": usuario.nombre if usuario else None, "actualizado_en": b.actualizado_en,
            "proveedor": {"id": proveedor.id, "nombre": proveedor.nombre, "nit": f"{proveedor.nit}-{proveedor.dv}", "plazo_dias": proveedor.plazo_dias}
            if proveedor else None,
            "factura_numero": datos.get("factura_numero"), "fecha_factura": datos.get("fecha_factura"), "forma_pago": forma_pago,
            "plazo_dias": plazo, "vence_en": vence_en, "retenciones": retenciones, "observacion": datos.get("observacion"),
            "lineas": lineas, "costo_con_iva": con_iva, "cufe": datos.get("cufe"), "archivo": datos.get("archivo"), "total_xml": total_xml,
            "sin_relacionar": [{k: x.get(k) for k in ("clave", "descripcion", "codigo", "cantidad", "cantidad_texto", "costo", "valor", "iva_pct",
                                                      "lote", "vence_en")} for x in sin_relacionar],
            "omitidas": [{"descripcion": x.get("descripcion"), "valor": x.get("valor")} for x in datos.get("omitidas") or []],
            "totales": {"subtotal": subtotal, "impuestos": impuestos_total, "retenciones": retenciones, "total": total, "a_pagar": total - retenciones,
                        "unidades": sum(l["unidades"] or 0 for l in lineas)},
            "avisos": avisos, "puede_confirmar": not any(a["nivel"] == "bloquea" for a in avisos),
        }

    def referencias_costo(self, producto_ids, sede_id):
        """ Costo con el que se compara (RN-COM-04): el de la última compra; si el producto nunca se ha comprado (solo tiene
            carga inicial), el costo promedio de la sede """
        anteriores = self.querys.ultimo_costo(producto_ids)
        referencia = {pid: "ultima_compra" for pid in anteriores}
        for pid in producto_ids:
            if pid not in anteriores:
                promedio = self.servicio.costo(pid, sede_id)
                if promedio:
                    anteriores[pid] = promedio
                    referencia[pid] = "promedio"
        return anteriores, referencia

    # ---------- Confirmar ----------

    def confirmar(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/compra/confirmar", data)
        if guardada:
            return guardada
        b = self.querys.get_own(CompraBorradorModel, data["borrador_id"], "borrador", lock=True)
        if b.estado != "abierto":
            raise CustomException("Esa compra ya se confirmó." if b.estado == "confirmado" else "Esa compra se descartó.", 409)
        resumen = self.armar(b)
        bloqueos = [a["texto"] for a in resumen["avisos"] if a["nivel"] == "bloquea"]
        if bloqueos:
            raise CustomException(f"No se puede confirmar todavía: {bloqueos[0]}.", 409, {"codigo": "compra_incompleta", "avisos": bloqueos})
        cambios_precio = [l for l in resumen["lineas"] if l["precio_cambia"]]
        if cambios_precio and not self.ctx["permisos"].get("catalogo.precios"):
            raise CustomException("No tienes permiso para cambiar precios: deja el precio de venta como está o pídeselo a quien pueda.", 403)

        datos = b.datos
        proveedor = self.db.get(ProveedorModel, como_uuid(datos["proveedor_id"]))
        compra = CompraModel({
            "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": b.sede_id, "proveedor_id": proveedor.id, "borrador_id": b.id,
            "usuario_id": self.ctx["usuario_id"], "factura_numero": resumen["factura_numero"], "fecha_factura": fecha(resumen["fecha_factura"]),
            "origen": b.origen, "cufe": datos.get("cufe"), "forma_pago": resumen["forma_pago"],
            "plazo_dias": resumen["plazo_dias"] if resumen["forma_pago"] == "credito" else 0, "vence_en": resumen["vence_en"],
            "subtotal": resumen["totales"]["subtotal"], "impuestos": resumen["totales"]["impuestos"],
            "retenciones": resumen["totales"]["retenciones"], "total": resumen["totales"]["total"], "costo_con_iva": resumen["costo_con_iva"],
            "observacion": datos.get("observacion")})
        self.db.add(compra)
        self.db.flush()

        anteriores, _ = self.referencias_costo([l["producto_id"] for l in resumen["lineas"]], b.sede_id)
        motivo = f"Compra {proveedor.nombre} · factura {compra.factura_numero}"
        from Class.Producto import Producto
        catalogo = Producto(self.db, self.ctx)
        for numero, l in enumerate(resumen["lineas"], start=1):
            producto = self.servicio.producto(l["producto_id"])
            lote = self.servicio.lote(producto, l["lote"], fecha(l["vence_en"]))
            ubicacion = self.servicio.ubicacion(como_uuid(l["ubicacion_id"]))
            bp = round(l["impuesto_pct"] * 100)
            por_presentacion = l["costo_factura"] + (round(l["costo_factura"] * bp / 10000) if compra.costo_con_iva else 0)
            costo_unitario = round(por_presentacion * 1000 / l["factor"])
            movimiento = self.servicio.registrar_entrada(producto, lote, ubicacion, l["unidades"], "compra", "compra", compra.id,
                                                         motivo=motivo, costo_milesimas=costo_unitario)
            presentacion = self.db.get(PresentacionModel, l["presentacion_id"])
            precio_nuevo = l["precio_venta"] if l["precio_cambia"] else None
            if precio_nuevo is not None:
                catalogo.cambiar_precio(presentacion, precio_nuevo)
            self.db.add(CompraLineaModel({
                "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "compra_id": compra.id, "numero": numero, "producto_id": producto.id,
                "presentacion_id": presentacion.id, "cantidad": l["cantidad"], "factor": l["factor"], "unidades": l["unidades"],
                "costo": l["costo_factura"], "impuesto_bp": bp, "subtotal": l["subtotal"], "impuesto_valor": l["impuesto_valor"],
                "costo_unitario_milesimas": costo_unitario, "costo_anterior_milesimas": anteriores.get(producto.id),
                "precio_venta": precio_nuevo, "lote_id": lote.id, "ubicacion_id": ubicacion.id, "movimiento_id": movimiento.id}))
        self.db.flush()
        # Lo que vino del XML queda recordado con la presentación con que se recibió (si se corrigió, se corrige la memoria)
        for l in datos.get("lineas") or []:
            if (l.get("xml") or {}).get("llave") and l.get("presentacion_id"):
                self.recordar(proveedor.id, l["xml"]["llave"], l["xml"].get("descripcion"), como_uuid(l["presentacion_id"]))
        # RN-CAR-01: la compra a crédito queda en la cartera por pagar
        from Utils.cartera import ServicioCartera
        ServicioCartera(self.db, self.ctx).crear_cuenta(compra, proveedor)
        b.estado = "confirmado"
        b.compra_id = compra.id
        b.actualizado_por = self.ctx["usuario_id"]
        b.actualizado_en = now()
        self.querys.audit("compras.compra.confirmar", "compra", compra.id, despues={
            "proveedor": proveedor.nombre, "factura": compra.factura_numero, "total": compra.total, "forma_pago": compra.forma_pago,
            "lineas": len(resumen["lineas"]), "unidades": resumen["totales"]["unidades"],
            "precios_cambiados": len([l for l in resumen["lineas"] if l["precio_cambia"]])}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, f"Recepción confirmada: {plural(len(resumen['lineas']), 'producto')} entraron al inventario.",
                                         {"compra_id": compra.id})
        self.db.commit()
        return respuesta

    # ---------- Factura electrónica (XML) ----------

    def importar_xml(self, data: dict):
        """ 11-04, flujo 2: la factura electrónica del proveedor llena el borrador. Lo que se reconoce (código de barras o lo que
            ya se relacionó antes con ese proveedor) entra como línea; lo demás queda «sin relacionar» y bloquea hasta resolverlo """
        sede = Ubicacion(self.db, self.ctx).sede(data)
        factura = factura_xml.leer(decodificar(data.get("archivo"), "La factura"))
        empresa = self.db.get(EmpresaModel, self.ctx["empresa_id"])
        if factura["cliente_nit"] and factura["cliente_nit"] not in (nits.limpiar(empresa.nit), nits.limpiar(empresa.nit)[:-1]):
            raise CustomException(f"Esa factura es para el NIT {factura['cliente_nit']}, no para esta empresa.", 409, {"codigo": "otro_cliente"})
        if factura["cufe"]:
            if self.querys.scoped(CompraModel).filter(CompraModel.cufe == factura["cufe"]).first():
                raise CustomException("Esa factura electrónica ya se registró.", 409, {"codigo": "repetida"})
            abierto = self.querys.scoped(CompraBorradorModel).filter(CompraBorradorModel.estado == "abierto",
                                                                     CompraBorradorModel.datos["cufe"].astext == factura["cufe"]).first()
            if abierto:
                raise CustomException("Esa factura ya está en registro.", 409, {"codigo": "en_registro", "borrador_id": str(abierto.id)})

        datos_proveedor = factura["proveedor"]
        proveedor = self.querys.scoped(ProveedorModel).filter(ProveedorModel.nit == datos_proveedor["nit"]).first()
        if not proveedor:
            puede = bool(self.ctx["permisos"].get("proveedores.editar"))
            if not (data.get("crear_proveedor") and puede):
                raise CustomException(f"{datos_proveedor['nombre']} (NIT {datos_proveedor['nit']}) no está entre los proveedores.", 409,
                                      {"codigo": "proveedor_nuevo", "puede_crear": puede,
                                       "proveedor": {**datos_proveedor, "dv": nits.digito_verificacion(datos_proveedor["nit"])}})
            plazo = (factura["vence"] - factura["fecha"]).days if factura["forma_pago"] == "credito" and factura["vence"] and factura["fecha"] else 0
            proveedor = ProveedorModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nit": datos_proveedor["nit"],
                                        "dv": nits.digito_verificacion(datos_proveedor["nit"]), "nombre": clean_text(datos_proveedor["nombre"])[:120],
                                        "plazo_dias": max(0, min(plazo, 365))})
            self.db.add(proveedor)
            self.db.flush()
            self.querys.audit("compras.proveedor.crear", "proveedor", proveedor.id,
                              despues={"nit": proveedor.nit, "nombre": proveedor.nombre, "desde": "xml"}, commit=False)
        elif not proveedor.activo:
            raise CustomException(f"El proveedor {proveedor.nombre} está inactivo: actívalo antes de importar su factura.", 409)
        numero = clean_text(str(factura["numero"] or "")).upper()[:40]
        if numero and self.querys.factura_repetida(proveedor.id, numero):
            raise CustomException(f"La factura {numero} de {proveedor.nombre} ya se registró.", 409, {"codigo": "repetida"})

        lineas, sin_relacionar, omitidas = self.relacionar_lineas(proveedor.id, factura["lineas"])
        datos = {"proveedor_id": str(proveedor.id), "factura_numero": numero or None,
                 "fecha_factura": str(factura["fecha"]) if factura["fecha"] else None, "forma_pago": factura["forma_pago"],
                 "retenciones": factura["retenciones"], "cufe": factura["cufe"], "total_xml": factura["total"],
                 "archivo": clean_text(str(data.get("nombre") or ""))[:120] or None,
                 "lineas": lineas, "sin_relacionar": sin_relacionar, "omitidas": omitidas}
        if factura["forma_pago"] == "credito":
            datos["plazo_dias"] = (factura["vence"] - factura["fecha"]).days if factura["vence"] and factura["fecha"] else proveedor.plazo_dias
        datos = {k: v for k, v in datos.items() if v is not None}
        b = CompraBorradorModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id, "usuario_id": self.ctx["usuario_id"],
                                 "origen": "xml", "estado": "abierto", "datos": self.completar(datos, sede.id),
                                 "actualizado_por": self.ctx["usuario_id"]})
        self.db.add(b)
        self.db.flush()
        self.querys.audit("compras.xml.importar", "compra_borrador", b.id, despues={
            "proveedor": proveedor.nombre, "factura": numero, "lineas": len(factura["lineas"]), "reconocidas": len(lineas),
            "sin_relacionar": len(sin_relacionar)}, commit=False)
        respuesta = self.armar(b)
        self.db.commit()
        mensaje = f"Factura importada: {plural(len(lineas), 'producto')} reconocido{'s' if len(lineas) != 1 else ''}"
        if sin_relacionar:
            mensaje += f", {len(sin_relacionar)} por relacionar"
        return self.tools.output(201, mensaje + ".", filtrar(self.ctx, respuesta))

    @staticmethod
    def llave(linea: dict) -> str:
        """ Cómo se recuerda el producto del proveedor: su código, o la descripción normalizada si la factura no trae código """
        if linea.get("codigo_proveedor"):
            return str(linea["codigo_proveedor"]).strip()[:80]
        return "desc:" + factura_xml.normalizar(linea.get("descripcion"))[:200]

    def relacionar_lineas(self, proveedor_id, lineas_xml: list):
        llaves = {self.llave(l) for l in lineas_xml}
        memoria = {m.codigo: m for m in self.querys.scoped(ProductoProveedorModel).filter(
            ProductoProveedorModel.proveedor_id == proveedor_id, ProductoProveedorModel.codigo.in_(llaves or {None})).all()}
        codigos = set()
        for l in lineas_xml:
            for _, codigo in l["codigos"]:
                codigos.add(codigo)
                if len(codigo) == 14 and codigo.startswith("0"):
                    codigos.add(codigo[1:])  # GTIN-14 con cero adelante = el EAN-13 del empaque
        barras = {c.codigo: c.presentacion_id for c in self.querys.scoped(CodigoBarrasModel).filter(
            CodigoBarrasModel.codigo.in_(codigos or {None}), CodigoBarrasModel.activo.is_(True)).all()}
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(
            PresentacionModel.id.in_({m.presentacion_id for m in memoria.values()} | set(barras.values()) or {None}),
            PresentacionModel.activo.is_(True)).all()}
        lineas, sin_relacionar, omitidas = [], [], []
        for l in lineas_xml:
            if l["cantidad_texto"] and (l["cantidad"] is None and _cantidad_cero(l["cantidad_texto"])):
                omitidas.append({"descripcion": l["descripcion"], "valor": l["valor"]})
                continue
            llave = self.llave(l)
            info = {"llave": llave, "descripcion": l["descripcion"], "codigo": l["codigo_proveedor"] or next((c for _, c in l["codigos"]), None),
                    "iva_pct": l["iva_pct"], "valor": l["valor"], "cantidad_texto": l["cantidad_texto"]}
            presentacion = None
            if llave in memoria:
                presentacion = presentaciones.get(memoria[llave].presentacion_id)
            if not presentacion:
                for _, codigo in l["codigos"]:
                    pid = barras.get(codigo) or (barras.get(codigo[1:]) if len(codigo) == 14 and codigo.startswith("0") else None)
                    if pid and pid in presentaciones:
                        presentacion = presentaciones[pid]
                        break
            clave = uuid.uuid4().hex
            if presentacion:
                linea = {"clave": clave, "producto_id": str(presentacion.producto_id), "presentacion_id": str(presentacion.id), "xml": info}
                for k in ("cantidad", "costo", "vence_en"):
                    if l.get(k) is not None:
                        linea[k] = l[k]
                if l.get("lote"):
                    linea["lote"] = clean_text(l["lote"]).upper()[:40]
                lineas.append(linea)
            else:
                sin_relacionar.append({"clave": clave, **info, "cantidad": l["cantidad"], "costo": l["costo"],
                                       "lote": clean_text(l["lote"]).upper()[:40] if l.get("lote") else None, "vence_en": l.get("vence_en")})
        return lineas, sin_relacionar, omitidas

    def recordar(self, proveedor_id, llave: str, descripcion, presentacion_id):
        presentacion = self.db.get(PresentacionModel, presentacion_id)
        if not presentacion:
            return
        memoria = self.querys.scoped(ProductoProveedorModel).filter(ProductoProveedorModel.proveedor_id == proveedor_id,
                                                                    ProductoProveedorModel.codigo == llave).first()
        if memoria:
            if memoria.presentacion_id != presentacion.id:
                memoria.producto_id = presentacion.producto_id
                memoria.presentacion_id = presentacion.id
                memoria.usuario_id = self.ctx["usuario_id"]
                memoria.actualizado_en = now()
        else:
            self.db.add(ProductoProveedorModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "proveedor_id": proveedor_id,
                                                "codigo": llave, "descripcion": (descripcion or "")[:200] or None,
                                                "producto_id": presentacion.producto_id, "presentacion_id": presentacion.id,
                                                "usuario_id": self.ctx["usuario_id"]}))
        self.db.flush()

    def relacionar(self, data: dict):
        """ Relaciona un producto de la factura con una presentación del catálogo (queda recordado para la próxima factura de ese
            proveedor) o lo deja por fuera de la recepción """
        b = self.querys.get_own(CompraBorradorModel, data["borrador_id"], "borrador", lock=True)
        if b.estado != "abierto":
            raise CustomException("Esa compra ya no está en registro.", 409)
        datos = copy.deepcopy(b.datos or {})
        pendientes = datos.get("sin_relacionar") or []
        item = next((x for x in pendientes if x.get("clave") == data.get("clave")), None)
        if not item:
            raise CustomException("Ese producto de la factura ya se relacionó.", 404)
        pendientes.remove(item)
        if data.get("descartar"):
            datos.setdefault("omitidas", []).append({"descripcion": item.get("descripcion"), "valor": item.get("valor")})
            mensaje = "Producto dejado por fuera de la recepción."
        else:
            presentacion = self.querys.get_own(PresentacionModel, data.get("presentacion_id"), "presentación")
            if not presentacion.activo:
                raise CustomException("Esa presentación está inactiva.")
            if not datos.get("proveedor_id"):
                raise CustomException("Elige el proveedor antes de relacionar los productos.")
            self.recordar(como_uuid(datos["proveedor_id"]), item["llave"], item.get("descripcion"), presentacion.id)
            linea = {"clave": item["clave"], "producto_id": str(presentacion.producto_id), "presentacion_id": str(presentacion.id),
                     "xml": {k: item.get(k) for k in ("llave", "descripcion", "codigo", "iva_pct", "valor", "cantidad_texto")}}
            for k in ("cantidad", "costo", "lote", "vence_en"):
                if item.get(k) is not None:
                    linea[k] = item[k]
            datos.setdefault("lineas", []).append(linea)
            mensaje = "Producto relacionado: la próxima factura de este proveedor lo reconoce sola."
        datos["sin_relacionar"] = pendientes
        b.datos = self.completar(datos, b.sede_id)
        b.actualizado_por = self.ctx["usuario_id"]
        b.actualizado_en = now()
        self.db.flush()
        respuesta = self.armar(b)
        self.db.commit()
        return self.tools.output(200, mensaje, filtrar(self.ctx, respuesta))

    # ---------- Pedido sugerido ----------

    def dias_perdidas(self) -> int:
        return int((parametro(self.db, self.ctx["empresa_id"], "sugerencia_ventas_perdidas_dias") or {}).get("valor", 30))

    def calcular_sugerencia(self, data: dict) -> dict:
        """ 11-04, flujo 3: lo que está en el mínimo o por debajo (existencia vendible, sin vencidos) y lo que se agotó y se dejó de
            vender. Cantidad = hasta el máximo (o el mínimo) + lo que se dejó de vender, redondeada hacia arriba a la presentación
            de compra. El proveedor habitual es el de la última compra del producto """
        sede = Ubicacion(self.db, self.ctx).sede(data)
        hoy = fecha_local()
        dias = self.dias_perdidas()
        existencias = dict(self.db.query(ExistenciaModel.producto_id, func.coalesce(func.sum(ExistenciaModel.unidades), 0)).join(
            UbicacionModel, UbicacionModel.id == ExistenciaModel.ubicacion_id).join(LoteModel, LoteModel.id == ExistenciaModel.lote_id).filter(
            ExistenciaModel.empresa_id == self.ctx["empresa_id"], ExistenciaModel.sede_id == sede.id, UbicacionModel.vendible.is_(True),
            or_(LoteModel.vence_en.is_(None), LoteModel.vence_en >= hoy)).group_by(ExistenciaModel.producto_id).all())
        perdidas = dict(self.querys.scoped(VentaPerdidaModel).with_entities(VentaPerdidaModel.producto_id, func.sum(VentaPerdidaModel.unidades)).filter(
            VentaPerdidaModel.sede_id == sede.id, VentaPerdidaModel.resultado.in_(["nada", "parcial"]),
            VentaPerdidaModel.creado_en >= now() - timedelta(days=dias)).group_by(VentaPerdidaModel.producto_id).all())
        productos = self.querys.scoped(ProductoModel).filter(ProductoModel.activo.is_(True), ProductoModel.tipo != "servicio", or_(
            ProductoModel.minimo_u.isnot(None), ProductoModel.id.in_(list(perdidas) or [None]))).all()
        candidatos = []
        for p in productos:
            existencia = int(existencias.get(p.id, 0))
            perdido = int(perdidas.get(p.id, 0))
            bajo = p.minimo_u is not None and existencia <= p.minimo_u
            if not (bajo or (existencia <= 0 and perdido)):
                continue
            objetivo = p.maximo_u or p.minimo_u or 0
            necesidad = max(objetivo - existencia, 0) + perdido
            if necesidad > 0:
                candidatos.append((p, existencia, perdido, necesidad))
        ids = [c[0].id for c in candidatos]
        presentaciones = self.querys.presentaciones(ids)
        laboratorios = {l.id: l.nombre for l in self.querys.scoped(LaboratorioModel).filter(
            LaboratorioModel.id.in_({c[0].laboratorio_id for c in candidatos} or {None})).all()}
        habitual = {}
        if ids:
            for producto_id, proveedor_id, costo in self.querys.scoped(CompraLineaModel).join(
                    CompraModel, CompraModel.id == CompraLineaModel.compra_id).with_entities(
                    CompraLineaModel.producto_id, CompraModel.proveedor_id, CompraLineaModel.costo_unitario_milesimas).filter(
                    CompraLineaModel.producto_id.in_(ids)).order_by(CompraModel.creado_en.desc()).all():
                habitual.setdefault(producto_id, (proveedor_id, costo))
        proveedores = {p.id: p.nombre for p in self.querys.scoped(ProveedorModel).filter(
            ProveedorModel.id.in_({h[0] for h in habitual.values()} or {None})).all()}
        filtro = como_uuid(data.get("proveedor_id"))
        items = []
        for p, existencia, perdido, necesidad in candidatos:
            proveedor_id, costo = habitual.get(p.id, (None, None))
            if filtro and proveedor_id != filtro:
                continue
            presentacion = self.querys_presentacion_compra(presentaciones.get(p.id, []))
            factor = presentacion.factor_unidades if presentacion else 1
            cantidad = math.ceil(necesidad / factor)
            items.append({
                "producto_id": p.id, "producto": p.nombre, "laboratorio": laboratorios.get(p.laboratorio_id), "unidad_minima": p.unidad_minima,
                "presentacion_id": presentacion.id if presentacion else None, "presentacion": presentacion.nombre if presentacion else p.unidad_minima,
                "factor": factor, "existencia": existencia, "minimo": p.minimo_u, "maximo": p.maximo_u, "ventas_perdidas": perdido,
                "necesidad": necesidad, "cantidad": cantidad, "unidades": cantidad * factor,
                "proveedor_id": proveedor_id, "proveedor": proveedores.get(proveedor_id),
                "costo": round(costo * factor / 1000) if costo else None,
                "motivo": "agotado con ventas perdidas" if existencia <= 0 and perdido else ("agotado" if existencia <= 0 else "en el mínimo o por debajo"),
            })
        items.sort(key=lambda i: ((i["proveedor"] or "~").lower(), i["producto"].lower()))
        return {"sede": {"id": sede.id, "nombre": sede.nombre}, "dias_ventas_perdidas": dias, "items": items,
                "proveedores": sorted([{"id": k, "nombre": v} for k, v in proveedores.items()], key=lambda x: x["nombre"].lower())}

    def sugerencia(self, data: dict):
        return self.tools.output(200, "Pedido sugerido.", filtrar(self.ctx, self.calcular_sugerencia(data)))

    def sugerencia_exportar(self, data: dict):
        """ El pedido para mandarle al proveedor: sin costos. Si la pantalla cambió cantidades, se exportan las de la pantalla """
        resultado = self.calcular_sugerencia(data)
        cambios = {}
        for x in data.get("items") or []:
            if isinstance(x, dict) and como_uuid(x.get("producto_id")):
                cambios[como_uuid(x["producto_id"])] = max(0, entero(x.get("cantidad")) or 0)
        titulos = ["Producto", "Laboratorio", "Presentación", "Cantidad", "Unidades", "Existencia", "Mínimo", "Ventas perdidas", "Proveedor habitual"]
        filas = []
        for i in resultado["items"]:
            cantidad = cambios.get(i["producto_id"], i["cantidad"]) if cambios else i["cantidad"]
            if cambios and i["producto_id"] not in cambios:
                continue
            if not cantidad:
                continue
            filas.append([i["producto"], i["laboratorio"], i["presentacion"], cantidad, cantidad * i["factor"], i["existencia"], i["minimo"],
                          i["ventas_perdidas"], i["proveedor"]])
        formato = "pdf" if data.get("formato") == "pdf" else "xlsx"
        self.querys.audit("compras.sugerencia.exportar", "sede", resultado["sede"]["id"], despues={"productos": len(filas), "formato": formato},
                          commit=True)
        nombre = f"pedido-sugerido-{fecha_local().isoformat()}"
        if formato == "pdf":
            from Utils.pdf import generar_pdf
            proveedor = next((p["nombre"] for p in resultado["proveedores"] if str(p["id"]) == str(data.get("proveedor_id"))), None)
            subtitulo = f"{resultado['sede']['nombre']} · {fecha_local().isoformat()}" + (f" · Proveedor: {proveedor}" if proveedor else "")
            return respuesta_archivo(nombre, "pdf", generar_pdf("Pedido sugerido", subtitulo, titulos, filas,
                                                                anchos=[30, 14, 13, 8, 8, 8, 7, 9, 16], numericas={3, 4, 5, 6, 7}))
        return respuesta_archivo(nombre, "xlsx", generar_xlsx("Pedido", titulos, filas))

    # ---------- Compra confirmada ----------

    def get(self, data: dict):
        compra = self.querys.get_own(CompraModel, data["compra_id"], "compra")
        return self.tools.output(200, "Compra.", filtrar(self.ctx, self.detalle(compra)))

    def detalle(self, compra) -> dict:
        lineas = self.querys.scoped(CompraLineaModel).filter(CompraLineaModel.compra_id == compra.id).order_by(CompraLineaModel.numero).all()
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_({l.producto_id for l in lineas} or {None})).all()}
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(
            PresentacionModel.id.in_({l.presentacion_id for l in lineas} or {None})).all()}
        lotes = {l.id: l for l in self.querys.scoped(LoteModel).filter(LoteModel.id.in_({l.lote_id for l in lineas} or {None})).all()}
        ubicaciones = {u.id: u for u in self.querys.scoped(UbicacionModel).filter(UbicacionModel.sede_id == compra.sede_id).all()}
        devuelto = self.querys.devuelto_por_linea(compra.id)
        existencias = {}
        for e in self.querys.scoped(ExistenciaModel).filter(ExistenciaModel.lote_id.in_({l.lote_id for l in lineas} or {None}),
                                                            ExistenciaModel.sede_id == compra.sede_id, ExistenciaModel.unidades > 0).all():
            u = ubicaciones.get(e.ubicacion_id)
            existencias.setdefault(e.lote_id, []).append({"ubicacion_id": e.ubicacion_id, "ubicacion": u.nombre if u else None,
                                                          "vendible": bool(u and u.vendible), "unidades": e.unidades})
        proveedor = self.db.get(ProveedorModel, compra.proveedor_id)
        usuario = self.db.get(UsuarioModel, compra.usuario_id)
        devoluciones = self.querys.scoped(DevolucionProveedorModel).filter(DevolucionProveedorModel.compra_id == compra.id).order_by(
            DevolucionProveedorModel.creado_en).all()
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({d.usuario_id for d in devoluciones} or {None})).all()}
        resultado = []
        for l in lineas:
            producto, presentacion, lote = productos[l.producto_id], presentaciones[l.presentacion_id], lotes[l.lote_id]
            ya_u, ya_v = devuelto.get(l.id, (0, 0))
            resultado.append({
                "id": l.id, "numero": l.numero, "producto_id": l.producto_id, "producto": producto.nombre, "presentacion": presentacion.nombre,
                "factor": l.factor, "cantidad": l.cantidad, "unidades": l.unidades, "llega_en": formato(l.unidades, l.factor) if l.factor > 1 else f"{l.unidades} u",
                "lote_id": l.lote_id, "lote": None if lote.numero == SIN_LOTE else lote.numero, "vence_en": lote.vence_en,
                "ubicacion_id": l.ubicacion_id, "ubicacion": ubicaciones[l.ubicacion_id].nombre if l.ubicacion_id in ubicaciones else None,
                "costo_factura": l.costo, "impuesto_pct": l.impuesto_bp / 100, "subtotal": l.subtotal, "impuesto_valor": l.impuesto_valor,
                "costo_anterior": round(l.costo_anterior_milesimas * l.factor / 1000) if l.costo_anterior_milesimas else None,
                "variacion_costo": round((l.costo_unitario_milesimas - l.costo_anterior_milesimas) * 100 / l.costo_anterior_milesimas, 1)
                if l.costo_anterior_milesimas else None,
                "precio_venta": l.precio_venta, "devuelto": ya_u, "disponible_devolver": l.unidades - ya_u, "valor_devuelto": ya_v,
                "existencias": existencias.get(l.lote_id, []),
            })
        return {
            "id": compra.id, "recibida_en": compra.creado_en, "usuario": usuario.nombre if usuario else None,
            "proveedor": {"id": proveedor.id, "nombre": proveedor.nombre, "nit": f"{proveedor.nit}-{proveedor.dv}"},
            "factura_numero": compra.factura_numero, "fecha_factura": compra.fecha_factura, "origen": compra.origen,
            "forma_pago": compra.forma_pago, "plazo_dias": compra.plazo_dias, "vence_en": compra.vence_en, "observacion": compra.observacion,
            "totales": {"subtotal": compra.subtotal, "impuestos": compra.impuestos, "retenciones": compra.retenciones, "total": compra.total,
                        "a_pagar": compra.total - compra.retenciones, "devuelto": sum(d.total for d in devoluciones)},
            "lineas": resultado,
            "devoluciones": [{"id": d.id, "fecha": d.creado_en, "motivo": MOTIVOS_DEVOLUCION_PROVEEDOR[d.motivo], "observacion": d.observacion,
                              "total": d.total, "usuario": usuarios.get(d.usuario_id)} for d in devoluciones],
            "motivos_devolucion": MOTIVOS_DEVOLUCION_PROVEEDOR,
        }

    def etiquetas(self, data: dict):
        """ Etiquetas de góndola de lo recibido: una por presentación de venta de cada producto, con su código principal y precio """
        compra = self.querys.get_own(CompraModel, data["compra_id"], "compra")
        producto_ids = []
        for l in self.querys.scoped(CompraLineaModel).filter(CompraLineaModel.compra_id == compra.id).order_by(CompraLineaModel.numero).all():
            if l.producto_id not in producto_ids:
                producto_ids.append(l.producto_id)
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_(producto_ids or [None])).all()}
        presentaciones = self.querys.presentaciones(producto_ids)
        codigos = self.querys.codigos([p.id for lista in presentaciones.values() for p in lista])
        etiquetas = []
        for pid in producto_ids:
            for p in presentaciones.get(pid, []):
                if not p.es_venta:
                    continue
                cods = codigos.get(p.id) or []
                etiquetas.append({"nombre": productos[pid].nombre, "presentacion": p.nombre, "precio": p.precio_base,
                                  "codigo": cods[0].codigo if cods else None})
        return self.tools.output(200, "Etiquetas de lo recibido.", etiquetas)

    # ---------- Devolución al proveedor ----------

    def devolver(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/compra/devolver", data)
        if guardada:
            return guardada
        compra = self.querys.get_own(CompraModel, data["compra_id"], "compra")
        if str(compra.sede_id) not in {str(s["id"]) for s in self.ctx.get("sedes") or []}:
            raise CustomException("La compra es de otra sede: la devolución se hace desde la sede que la recibió.", 409)
        autorizacion_id = consumir(self.db, self.ctx, "compras.devolver", "compra", compra.id)
        motivo = data["motivo"]
        observacion = clean_text(data.get("observacion"))
        if motivo == "otro" and not observacion:
            raise CustomException("Escribe el motivo de la devolución.")
        lineas = {l.id: l for l in self.querys.scoped(CompraLineaModel).filter(CompraLineaModel.compra_id == compra.id).all()}
        devuelto = self.querys.devuelto_por_linea(compra.id)
        pedidas, usadas = [], {}
        for p in data.get("lineas") or []:
            unidades = int(p.get("unidades") or 0)
            if unidades <= 0:
                continue
            linea = lineas.get(como_uuid(p.get("compra_linea_id")))
            if not linea:
                raise CustomException("Una de las líneas no es de esta compra.")
            ya_u, ya_v = devuelto.get(linea.id, (0, 0))
            ya_u += usadas.get(linea.id, 0)
            restantes = linea.unidades - ya_u
            if unidades > restantes:
                raise CustomException(f"De la línea {linea.numero} solo quedan {restantes} unidades por devolver.", 409)
            usadas[linea.id] = usadas.get(linea.id, 0) + unidades
            total_linea = linea.subtotal + linea.impuesto_valor
            valor = total_linea - ya_v if unidades == restantes else round(total_linea * unidades / linea.unidades)
            ubicacion = self.servicio.ubicacion(como_uuid(p.get("ubicacion_id")) or linea.ubicacion_id)
            if ubicacion.sede_id != compra.sede_id:
                raise CustomException("La ubicación es de otra sede.")
            pedidas.append((linea, unidades, valor, ubicacion))
        if not pedidas:
            raise CustomException("Elige al menos un producto y la cantidad que vuelve al proveedor.")
        texto = MOTIVOS_DEVOLUCION_PROVEEDOR[motivo] + (f": {observacion}" if observacion else "")
        devolucion = DevolucionProveedorModel({
            "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "compra_id": compra.id, "proveedor_id": compra.proveedor_id,
            "sede_id": compra.sede_id, "usuario_id": self.ctx["usuario_id"], "motivo": motivo, "observacion": observacion,
            "total": sum(v for _, _, v, _ in pedidas), "autorizacion_id": autorizacion_id})
        self.db.add(devolucion)
        self.db.flush()
        for linea, unidades, valor, ubicacion in pedidas:
            producto = self.servicio.producto(linea.producto_id)
            lote = self.db.get(LoteModel, linea.lote_id)
            movimiento = self.servicio.salida_de(producto, lote, ubicacion, unidades, "devolucion_proveedor", "devolucion_proveedor",
                                                 devolucion.id, motivo=f"Devolución al proveedor · {texto}")
            self.db.add(DevolucionProveedorLineaModel({
                "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "devolucion_id": devolucion.id, "compra_linea_id": linea.id,
                "lote_id": lote.id, "ubicacion_id": ubicacion.id, "unidades": unidades, "valor": valor, "movimiento_id": movimiento.id}))
        self.db.flush()
        self.querys.audit("compras.devolucion_proveedor.crear", "compra", compra.id, motivo=texto, autorizacion_id=autorizacion_id, despues={
            "total": devolucion.total, "lineas": [{"linea": l.numero, "unidades": u} for l, u, _, _ in pedidas]}, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Devolución al proveedor registrada.",
                                         {"devolucion_id": devolucion.id, "total": devolucion.total})
        self.db.commit()
        return respuesta
