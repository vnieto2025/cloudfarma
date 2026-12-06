"""
Precios de la venta (09-caja §9.8, F2-01 §2.5). Todo en pesos enteros.

El cálculo de una línea es una función pura (`calcular_linea`) para que la caja (PWA) use exactamente la misma regla:
las pruebas comparan ambas con los mismos casos. `ServicioPrecios.cotizar` carga del catálogo lo que la función necesita.

Cantidades mixtas (parámetro `precio_cantidades_mixtas`):
- `optimizar`: las unidades se reparten de la presentación mayor a la menor y cada parte va a su precio
  (15 tabletas con blíster x10 = 1 blíster + 5 unidades). Si así sale más caro que cobrar la línea tal cual, se cobra tal cual.
- `unidad`: cantidad × precio de la presentación de la línea.
Nunca se cobra una cantidad suelta al precio de la presentación mayor ("caja y media a precio de caja").
"""
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.precio_lista_model import PrecioListaModel
from Models.lista_precios_model import ListaPreciosModel
from Models.impuesto_model import ImpuestoModel
from Models.costo_promedio_model import CostoPromedioModel
from Utils.parametros import parametro
from Utils.tools import CustomException, como_uuid


def bruto_de(unidades: int, factor: int, precio: int, opciones: list, modo: str) -> int:
    """ opciones: [(factor, precio)] de las presentaciones de venta con precio. Devuelve el valor bruto de la línea """
    directo = (unidades // factor) * precio
    if modo != "optimizar":
        return directo
    resto, total = unidades, 0
    for f, p in sorted(opciones, key=lambda x: -x[0]):
        if f <= resto:
            k = resto // f
            total += k * p
            resto -= k * f
    if resto:
        return directo
    return min(directo, total)


def impuesto_de(valor: int, porcentaje_bp: int, incluido: bool, valor_fijo: int = None, cantidad: int = 0):
    """ (impuesto, total). Con el precio con impuesto incluido, el impuesto se extrae; si no, se suma """
    if valor_fijo:
        impuesto = valor_fijo * cantidad
        return impuesto, valor + impuesto
    if not porcentaje_bp:
        return 0, valor
    if incluido:
        base = round(valor * 10000 / (10000 + porcentaje_bp))
        return valor - base, valor
    impuesto = round(valor * porcentaje_bp / 10000)
    return impuesto, valor + impuesto


def descuento_de(bruto: int, descuento: dict) -> int:
    if not descuento or not descuento.get("valor"):
        return 0
    valor = int(descuento["valor"])
    if descuento.get("tipo") == "porcentaje":
        if not 0 <= valor <= 100:
            raise CustomException("El descuento en porcentaje va de 0 a 100.")
        return round(bruto * valor / 100)
    if valor > bruto:
        raise CustomException("El descuento no puede ser mayor que el valor de la línea.")
    return valor


def calcular_linea(cantidad: int, factor: int, precio: int, opciones: list, modo: str, descuento: dict = None,
                   porcentaje_bp: int = 0, incluido: bool = True, valor_fijo: int = None) -> dict:
    unidades = cantidad * factor
    bruto = bruto_de(unidades, factor, precio, opciones, modo)
    desc = descuento_de(bruto, descuento)
    impuesto, total = impuesto_de(bruto - desc, porcentaje_bp, incluido, valor_fijo, cantidad)
    return {"unidades": unidades, "precio_unitario": precio, "bruto": bruto, "descuento": desc, "impuesto_valor": impuesto, "total": total}


def totales(lineas: list) -> dict:
    return {
        "subtotal": sum(l["bruto"] for l in lineas),
        "descuentos": sum(l["descuento"] for l in lineas),
        "impuestos": sum(l["impuesto_valor"] for l in lineas),
        "total": sum(l["total"] for l in lineas),
        "productos": sum(l["cantidad"] for l in lineas),
    }


class ServicioPrecios:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]

    def lista(self, lista_precios_id=None):
        query = self.db.query(ListaPreciosModel).filter(ListaPreciosModel.empresa_id == self.empresa_id, ListaPreciosModel.activo.is_(True))
        lista = query.filter(ListaPreciosModel.id == como_uuid(lista_precios_id)).first() if lista_precios_id else query.filter(
            ListaPreciosModel.defecto.is_(True)).first()
        if not lista:
            raise CustomException("La lista de precios no existe o está inactiva.")
        return lista

    def cotizar(self, lineas: list, sede_id, lista_precios_id=None) -> dict:
        """ Recalcula cada línea con los datos del catálogo. Devuelve líneas, totales y qué autorizaciones hacen falta:
            descuento por encima del umbral o por debajo del costo (caja.descuento_manual) y precio manual (caja.cambiar_precio) """
        lista = self.lista(lista_precios_id)
        modo = (parametro(self.db, self.empresa_id, "precio_cantidades_mixtas") or {}).get("modo", "optimizar")
        umbral = int((parametro(self.db, self.empresa_id, "descuento_manual_umbral_pct") or {}).get("valor", 0))
        resultado, requiere = [], set()
        for i, entrada in enumerate(lineas, start=1):
            presentacion = self.db.query(PresentacionModel).filter(PresentacionModel.id == como_uuid(entrada.get("presentacion_id")),
                                                                   PresentacionModel.empresa_id == self.empresa_id).first()
            if not presentacion or not presentacion.activo or not presentacion.es_venta:
                raise CustomException(f"La presentación de la línea {i} no existe o no se vende.")
            producto = self.db.get(ProductoModel, presentacion.producto_id)
            if not producto.activo:
                raise CustomException(f"«{producto.nombre}» está inactivo: no se puede vender.")
            cantidad = int(entrada.get("cantidad") or 0)
            if cantidad <= 0:
                raise CustomException(f"La cantidad de la línea {i} debe ser mayor que cero.")
            presentaciones = self.db.query(PresentacionModel).filter(PresentacionModel.producto_id == producto.id, PresentacionModel.activo.is_(True),
                                                                     PresentacionModel.es_venta.is_(True)).all()
            especiales = {} if lista.defecto else {p.presentacion_id: p.precio for p in self.db.query(PrecioListaModel).filter(
                PrecioListaModel.lista_precios_id == lista.id, PrecioListaModel.presentacion_id.in_([p.id for p in presentaciones]))}

            def precio_de(p):
                return especiales.get(p.id, p.precio_base)

            precio = precio_de(presentacion)
            manual = entrada.get("precio_manual")
            if manual not in (None, ""):
                manual = int(manual)
                if manual != precio:
                    requiere.add("caja.cambiar_precio")
                precio = manual
            if precio is None:
                raise CustomException(f"«{producto.nombre} · {presentacion.nombre}» no tiene precio: defínelo en Productos.")
            opciones = [] if manual not in (None, "") else [(p.factor_unidades, precio_de(p)) for p in presentaciones if precio_de(p) is not None]
            impuesto = self.db.get(ImpuestoModel, producto.impuesto_id) if producto.impuesto_id else None
            calculo = calcular_linea(cantidad, presentacion.factor_unidades, precio, opciones, modo, entrada.get("descuento"),
                                     impuesto.porcentaje_bp if impuesto else 0, producto.precio_incluye_impuesto,
                                     impuesto.valor_fijo if impuesto else None)
            if calculo["descuento"]:
                if calculo["descuento"] * 100 > calculo["bruto"] * umbral:
                    requiere.add("caja.descuento_manual")
                costo = self.db.query(CostoPromedioModel.costo_unitario_milesimas).filter(
                    CostoPromedioModel.sede_id == sede_id, CostoPromedioModel.producto_id == producto.id).scalar()
                # Nunca bajo el costo sin supervisor (F2-01 §2.5)
                if costo and (calculo["bruto"] - calculo["descuento"]) * 1000 < costo * calculo["unidades"]:
                    requiere.add("caja.descuento_manual")
            resultado.append({
                **calculo, "numero": i, "cantidad": cantidad, "producto": producto, "presentacion": presentacion,
                "producto_id": producto.id, "presentacion_id": presentacion.id,
                "descripcion": f"{producto.nombre} · {presentacion.nombre}",
                "impuesto_nombre": impuesto.nombre if impuesto else None, "lote_id": como_uuid(entrada.get("lote_id")),
                "ubicacion_id": como_uuid(entrada.get("ubicacion_id")),
            })
        return {"lista": lista, "lineas": resultado, "totales": totales(resultado), "requiere": sorted(requiere)}
