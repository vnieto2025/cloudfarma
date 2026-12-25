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
from Utils import promociones as motor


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
                   porcentaje_bp: int = 0, incluido: bool = True, valor_fijo: int = None, adicional: int = 0, promocion: int = 0) -> dict:
    """ adicional: la parte del descuento al total que le tocó a la línea (repartir).
        promocion: lo que descuentan las promociones (Utils/promociones.aplicar); el descuento manual se calcula sobre lo que queda """
    unidades = cantidad * factor
    bruto = bruto_de(unidades, factor, precio, opciones, modo)
    promocion = max(0, min(int(promocion or 0), bruto))
    desc = promocion + descuento_de(bruto - promocion, descuento) + adicional
    impuesto, total = impuesto_de(bruto - desc, porcentaje_bp, incluido, valor_fijo, cantidad)
    return {"unidades": unidades, "precio_unitario": precio, "bruto": bruto, "descuento": desc, "impuesto_valor": impuesto, "total": total}


def descuento_total_de(neto: int, descuento: dict) -> int:
    """ Descuento al total de la venta (F3-01 tarea 5.7) sobre lo que queda tras los descuentos por línea """
    if not descuento or not descuento.get("valor"):
        return 0
    valor = int(descuento["valor"])
    if descuento.get("tipo") == "porcentaje":
        if not 0 <= valor <= 100:
            raise CustomException("El descuento en porcentaje va de 0 a 100.")
        return round(neto * valor / 100)
    if valor > neto:
        raise CustomException("El descuento no puede ser mayor que el total de la venta.")
    return valor


def repartir(valor: int, pesos: list) -> list:
    """ Reparte `valor` en proporción a `pesos` sin perder pesos (residuo mayor): la suma de las partes es exactamente `valor`.
        Así el documento electrónico lleva el descuento en cada línea y la devolución reembolsa lo proporcional """
    total = sum(pesos)
    if not valor or not total:
        return [0] * len(pesos)
    partes, restos = [], []
    for i, p in enumerate(pesos):
        cociente, resto = divmod(valor * p, total)
        partes.append(cociente)
        restos.append((-resto, i))
    for _, i in sorted(restos)[:valor - sum(partes)]:
        partes[i] += 1
    return partes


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

    def cotizar(self, lineas: list, sede_id, lista_precios_id=None, descuento_total: dict = None, offline: bool = False,
                momento: dict = None) -> dict:
        """ Recalcula cada línea con los datos del catálogo. Devuelve líneas, totales y qué autorizaciones hacen falta:
            descuento por encima del umbral o por debajo del costo (caja.descuento_manual) y precio manual (caja.cambiar_precio).
            Promociones (F3-01 bloque 6): se aplican antes del descuento manual, con los lotes de los que sale cada línea (la misma
            simulación FEFO que la caja). Con `offline` se respeta la promoción con la que la caja cobró (promocion_offline, ADR-032).
            El descuento al total se reparte entre las líneas (repartir) y cuenta para el umbral como si fuera de cada una """
        from Utils.tools import fecha_local
        hoy = fecha_local()
        momento = momento or motor.momento_de()
        vigentes = motor.promociones_vigentes(self.db, self.empresa_id, hoy)
        trabajo = {}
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
            # RN-PRM-09: ni la lista ni el precio manual superan el máximo regulado. Una venta sin conexión ya cobrada no se
            # rechaza: queda en las validaciones de SISMED
            if presentacion.precio_maximo is not None and precio > presentacion.precio_maximo and not offline:
                raise CustomException(f"«{producto.nombre} · {presentacion.nombre}» tiene precio máximo regulado de "
                                      f"${presentacion.precio_maximo:,}: no se puede cobrar ${precio:,}.".replace(",", "."), 409,
                                      {"codigo": "precio_sobre_maximo", "linea": i, "maximo": presentacion.precio_maximo})
            opciones = [] if manual not in (None, "") else [(p.factor_unidades, precio_de(p)) for p in presentaciones if precio_de(p) is not None]
            impuesto = self.db.get(ImpuestoModel, producto.impuesto_id) if producto.impuesto_id else None
            argumentos = (cantidad, presentacion.factor_unidades, precio, opciones, modo, entrada.get("descuento"),
                          impuesto.porcentaje_bp if impuesto else 0, producto.precio_incluye_impuesto, impuesto.valor_fijo if impuesto else None)
            calculo = calcular_linea(*argumentos)
            promo = self.promocion_de(entrada, producto, presentacion, cantidad, calculo, manual not in (None, ""), sede_id, vigentes,
                                      momento, hoy, trabajo, offline)
            if promo["descuento"]:
                calculo = calcular_linea(*argumentos, promocion=promo["descuento"])
            resultado.append({
                **calculo, "numero": i, "cantidad": cantidad, "producto": producto, "presentacion": presentacion,
                "producto_id": producto.id, "presentacion_id": presentacion.id,
                "descripcion": f"{producto.nombre} · {presentacion.nombre}",
                "impuesto_nombre": impuesto.nombre if impuesto else None, "lote_id": como_uuid(entrada.get("lote_id")),
                "ubicacion_id": como_uuid(entrada.get("ubicacion_id")), "argumentos": argumentos, "promocion": promo,
            })
        netos = [l["bruto"] - l["descuento"] for l in resultado]
        al_total = descuento_total_de(sum(netos), descuento_total)
        if al_total:
            for linea, parte in zip(resultado, repartir(al_total, netos)):
                linea.update(calcular_linea(*linea["argumentos"], adicional=parte, promocion=linea["promocion"]["descuento"]),
                             descuento_total=parte)
        for linea in resultado:
            promo = linea["promocion"]
            # El umbral es del descuento que da la persona; la promoción ya se aprobó al crearla (RN-PRM-02)
            if (linea["descuento"] - promo["descuento"]) * 100 > linea["bruto"] * umbral:
                requiere.add("caja.descuento_manual")
            if linea["descuento"]:
                costo = self.db.query(CostoPromedioModel.costo_unitario_milesimas).filter(
                    CostoPromedioModel.sede_id == sede_id, CostoPromedioModel.producto_id == linea["producto_id"]).scalar()
                # Nunca bajo el costo sin supervisor (F2-01 §2.5). La liquidación por vencimiento y la promoción autorizada
                # bajo el costo no cuentan: recuperar algo es mejor que la merma (RN-PRM-02)
                exento = sum(a["descuento"] for a in promo["aplicadas"] if a["tipo"] == "liquidacion" or a.get("autorizada_bajo_costo"))
                if costo and (linea["bruto"] - linea["descuento"] + exento) * 1000 < costo * linea["unidades"]:
                    requiere.add("caja.descuento_manual")
        return {"lista": lista, "lineas": resultado, "totales": {**totales(resultado), "descuento_total": al_total,
                                                                  "promociones": sum(l["promocion"]["descuento"] for l in resultado)},
                "requiere": sorted(requiere)}

    def promocion_de(self, entrada, producto, presentacion, cantidad, calculo, con_precio_manual, sede_id, vigentes, momento, hoy,
                     trabajo, offline) -> dict:
        """ Promoción de la línea (Utils/promociones.aplicar). Los lotes salen de la misma simulación FEFO de la caja, línea tras
            línea (las anteriores del mismo producto ya consumieron), para que la liquidación aplique solo a lo que vence (RN-LOT-04) """
        vacia = {"descuento": 0, "promocion_id": None, "nombre": None, "liquidacion": 0, "aplicadas": []}
        lotes = []
        if producto.tipo != "servicio":
            if producto.id not in trabajo:
                from Utils.inventario import ServicioInventario
                filas = motor.existencias_de_sede(self.db, sede_id, [producto.id], hoy).get(producto.id, [])
                trabajo[producto.id] = (ServicioInventario(self.db, self.ctx).factor_caja(producto), filas)
            factor_caja, filas = trabajo[producto.id]
            tomadas = motor.asignar_simulado(factor_caja, filas, calculo["unidades"], producto.presentacion_cerrada_id == presentacion.id,
                                             entrada.get("lote_id"))
            lotes = [{"unidades": u, "dias": motor.dias_para_vencer(f["vence_en"], hoy)} for f, u in tomadas]
        offline_promo = entrada.get("promocion_offline") if offline else None
        if isinstance(offline_promo, dict):
            # Sin conexión la caja cobró con las promociones que tenía: se respeta lo cobrado (ADR-032)
            descuento = max(0, min(int(offline_promo.get("descuento") or 0), calculo["bruto"]))
            ids = {p["id"]: p for p in vigentes}
            aplicadas = [{"id": str(a.get("id")), "nombre": str(a.get("nombre") or "")[:120], "tipo": a.get("tipo"),
                          "descuento": int(a.get("descuento") or 0),
                          "autorizada_bajo_costo": bool(ids.get(str(a.get("id")), {}).get("autorizada_bajo_costo"))}
                         for a in offline_promo.get("aplicadas") or [] if isinstance(a, dict)]
            principal = str(offline_promo["promocion_id"]) if offline_promo.get("promocion_id") else None
            return {"descuento": descuento, "promocion_id": principal if principal in ids else None, "nombre": offline_promo.get("nombre"),
                    "liquidacion": sum(a["descuento"] for a in aplicadas if a["tipo"] == "liquidacion"), "aplicadas": aplicadas}
        if con_precio_manual or not vigentes:
            return vacia
        linea = {"producto_id": str(producto.id), "presentacion_id": str(presentacion.id), "laboratorio_id": str(producto.laboratorio_id),
                 "categoria_id": str(producto.categoria_id), "poblacion": producto.poblacion_objetivo,
                 "controlado": producto.tipo_venta == "controlado", "sede_id": str(sede_id), "cantidad": cantidad,
                 "unidades": calculo["unidades"], "bruto": calculo["bruto"], "lotes": lotes}
        r = motor.aplicar(linea, vigentes, momento)
        autorizadas = {p["id"] for p in vigentes if p.get("autorizada_bajo_costo")}
        for a in r["aplicadas"]:
            a["autorizada_bajo_costo"] = a["id"] in autorizadas
        return r
