"""
Catálogo de reportes (11-13, boceto 23, F4-01 bloque 5). Cada reporte declara lo que el motor (Class/Reportes.py) necesita:

- grupo y nombre para la pantalla, y una descripción corta para el buscador;
- permisos: todos los de la lista son obligatorios (además de reportes.ver);
- filtros: fechas, sede, usuario, producto, y los propios (agrupar, orden, dias, limite) con sus opciones y el valor por defecto;
- columnas: clave, título, tipo (texto, entero, decimal, dinero, porcentaje, fecha, fecha_hora), si suma en el total y el permiso
  que exige ver la columna (sensible). Sin ver.costos no llegan columnas de costo ni de margen, tampoco en el Excel o el PDF.

Los reportes con filtro de usuario muestran solo lo propio a quien no tiene reportes.todos (el cajero no ve a otros cajeros).
Un reporte con «ruta» es un enlace a una pantalla que ya existe (kardex, cumplimiento): no pasa por el motor.
"""

GRUPOS = [
    ("ventas", "Ventas"), ("rentabilidad", "Rentabilidad"), ("inventario", "Inventario"), ("compras", "Compras"),
    ("caja", "Caja y dinero"), ("promociones", "Promociones"), ("cumplimiento", "Cumplimiento"),
]

COSTOS = "ver.costos"
UTILIDAD = "ver.utilidad"


def col(clave, titulo, tipo="texto", suma=False, sensible=None):
    return {"clave": clave, "titulo": titulo, "tipo": tipo, "suma": suma, "sensible": sensible}


AGRUPAR_PRODUCTO = {"opciones": [("producto", "Producto"), ("categoria", "Categoría"), ("laboratorio", "Laboratorio"), ("marca", "Marca")],
                    "defecto": "producto"}
DIAS = lambda defecto, prefijo: {"opciones": [(30, "30 días"), (60, "60 días"), (90, "90 días"), (180, "180 días")], "defecto": defecto,  # noqa: E731
                                  "prefijo": prefijo}

VENTAS = ["fechas", "sede", "usuario"]

REPORTES = {
    # ---------- Ventas ----------
    "ventas_periodo": {
        "grupo": "ventas", "nombre": "Ventas por día, semana y mes",
        "descripcion": "Vendido, devuelto y neto por periodo, con la variación frente al periodo anterior",
        "filtros": VENTAS, "agrupar": {"opciones": [("dia", "Día"), ("semana", "Semana"), ("mes", "Mes")], "defecto": "dia"},
        "columnas": [col("periodo", "Periodo"), col("ventas", "Ventas", "entero", True), col("vendido", "Vendido", "dinero", True),
                     col("devuelto", "Devuelto", "dinero", True), col("neto", "Neto", "dinero", True),
                     col("ticket", "Ticket promedio", "dinero"), col("variacion", "Variación", "porcentaje")],
    },
    "ventas_hora": {
        "grupo": "ventas", "nombre": "Ventas por hora", "descripcion": "Cuántas ventas y cuánto se vende en cada hora del día",
        "filtros": VENTAS,
        "columnas": [col("hora", "Hora"), col("ventas", "Ventas", "entero", True), col("vendido", "Vendido", "dinero", True),
                     col("ticket", "Ticket promedio", "dinero"), col("participacion", "Participación", "porcentaje")],
    },
    "ventas_producto": {
        "grupo": "ventas", "nombre": "Ventas por producto, categoría y laboratorio",
        "descripcion": "Unidades y valor vendido, ya restadas las devoluciones", "filtros": VENTAS + ["producto"],
        "agrupar": AGRUPAR_PRODUCTO,
        "columnas": [col("nombre", "Producto"), col("ventas", "Ventas", "entero", True), col("unidades", "Unidades", "entero", True),
                     col("descuentos", "Descuentos", "dinero", True), col("neto", "Vendido", "dinero", True),
                     col("participacion", "Participación", "porcentaje")],
    },
    "mas_vendidos": {
        "grupo": "ventas", "nombre": "Productos más vendidos", "descripcion": "Los primeros por valor o por unidades",
        "filtros": VENTAS, "orden": {"opciones": [("valor", "Por valor"), ("unidades", "Por unidades")], "defecto": "valor"},
        "limite": {"opciones": [(20, "20"), (50, "50"), (100, "100")], "defecto": 20},
        "columnas": [col("posicion", "#", "entero"), col("nombre", "Producto"), col("laboratorio", "Laboratorio"),
                     col("unidades", "Unidades", "entero", True), col("neto", "Vendido", "dinero", True),
                     col("participacion", "Participación", "porcentaje")],
    },
    "ventas_cajero": {
        "grupo": "ventas", "nombre": "Ventas por vendedor y cajero",
        "descripcion": "Ventas, devoluciones, anulaciones y descuentos de cada persona", "filtros": VENTAS,
        "agrupar": {"opciones": [("cajero", "Cajero"), ("vendedor", "Vendedor")], "defecto": "cajero"},
        "columnas": [col("nombre", "Usuario"), col("ventas", "Ventas", "entero", True), col("vendido", "Vendido", "dinero", True),
                     col("devuelto", "Devuelto", "dinero", True), col("neto", "Neto", "dinero", True), col("ticket", "Ticket promedio", "dinero"),
                     col("descuentos", "Descuentos", "dinero", True), col("anuladas", "Anuladas", "entero", True)],
    },
    "ventas_forma_pago": {
        "grupo": "ventas", "nombre": "Ventas por forma de pago", "descripcion": "Lo recibido por cada método y lo devuelto por el mismo método",
        "filtros": VENTAS,
        "columnas": [col("metodo", "Forma de pago"), col("pagos", "Pagos", "entero", True), col("recibido", "Recibido", "dinero", True),
                     col("devuelto", "Devuelto", "dinero", True), col("neto", "Neto", "dinero", True),
                     col("participacion", "Participación", "porcentaje")],
    },
    "devoluciones": {
        "grupo": "ventas", "nombre": "Devoluciones y anulaciones", "descripcion": "Cada devolución o anulación con su motivo y quién la hizo",
        "filtros": VENTAS,
        "columnas": [col("fecha", "Fecha", "fecha_hora"), col("tipo", "Tipo"), col("documento", "Documento"), col("motivo", "Motivo"),
                     col("medio", "Reembolso"), col("total", "Valor", "dinero", True), col("usuario", "Usuario"), col("sede", "Sede")],
    },
    "descuentos": {
        "grupo": "ventas", "nombre": "Descuentos otorgados", "descripcion": "Descuentos manuales y de promociones",
        "filtros": VENTAS + ["producto"],
        "agrupar": {"opciones": [("origen", "Origen"), ("cajero", "Cajero"), ("producto", "Producto")], "defecto": "origen"},
        "columnas": [col("nombre", "Origen"), col("lineas", "Líneas", "entero", True), col("bruto", "Valor antes del descuento", "dinero", True),
                     col("manual", "Manual", "dinero", True), col("promocion", "Promoción", "dinero", True),
                     col("descuento", "Descuento total", "dinero", True), col("porcentaje", "% del valor", "porcentaje")],
    },
    # ---------- Rentabilidad ----------
    "margen": {
        "grupo": "rentabilidad", "nombre": "Margen por producto, laboratorio y categoría",
        "descripcion": "Venta sin IVA, costo de los lotes que salieron y margen; ordena por mejor o peor margen",
        "permisos": [COSTOS], "filtros": VENTAS + ["producto"], "agrupar": AGRUPAR_PRODUCTO,
        "orden": {"opciones": [("utilidad", "Mayor utilidad"), ("mejor", "Mejor margen"), ("peor", "Peor margen")], "defecto": "utilidad"},
        "columnas": [col("nombre", "Producto"), col("unidades", "Unidades", "entero", True), col("neto", "Venta sin IVA", "dinero", True),
                     col("costo", "Costo", "dinero", True, COSTOS), col("utilidad", "Utilidad", "dinero", True, COSTOS),
                     col("margen", "Margen", "porcentaje", False, COSTOS), col("sin_costo", "Líneas sin costo", "entero", True)],
    },
    "resultados": {
        "grupo": "rentabilidad", "nombre": "Estado de resultados simple",
        "descripcion": "Ventas sin IVA, costo de ventas, utilidad bruta, gastos y resultado del periodo",
        "permisos": [COSTOS, UTILIDAD], "filtros": ["fechas", "sede"],
        "columnas": [col("concepto", "Concepto"), col("valor", "Valor", "dinero"), col("porcentaje", "% de las ventas", "porcentaje")],
    },
    # ---------- Inventario ----------
    "kardex": {"grupo": "inventario", "nombre": "Kardex por producto", "descripcion": "Entradas y salidas de un producto (desde su ficha)",
               "permisos": ["inventario.ver"], "ruta": {"name": "productos"}},
    "existencias": {
        "grupo": "inventario", "nombre": "Existencias y valor a costo", "descripcion": "Unidades por producto y sede, al costo promedio",
        "permisos": ["inventario.ver"], "filtros": ["sede", "producto"],
        "columnas": [col("producto", "Producto"), col("categoria", "Categoría"), col("laboratorio", "Laboratorio"), col("sede", "Sede"),
                     col("unidades", "Unidades", "entero", True), col("unidad", "Unidad"), col("estado", "Estado"),
                     col("costo_unitario", "Costo unitario", "dinero", False, COSTOS), col("valor_costo", "Valor a costo", "dinero", True, COSTOS)],
    },
    "rotacion": {
        "grupo": "inventario", "nombre": "Rotación", "descripcion": "Unidades vendidas, existencia y días de inventario",
        "permisos": ["inventario.ver"], "filtros": ["fechas", "sede", "producto"],
        "columnas": [col("producto", "Producto"), col("vendidas", "Vendidas", "entero", True), col("existencia", "Existencia", "entero", True),
                     col("promedio_diario", "Promedio diario", "decimal"), col("dias_inventario", "Días de inventario", "entero")],
    },
    "quietos": {
        "grupo": "inventario", "nombre": "Productos quietos", "descripcion": "Con existencia y sin ventas en los últimos días",
        "permisos": ["inventario.ver"], "filtros": ["sede"], "dias": DIAS(60, "Sin ventas en los últimos "),
        "columnas": [col("producto", "Producto"), col("existencia", "Existencia", "entero", True), col("ultima_venta", "Última venta", "fecha"),
                     col("dias_sin_venta", "Días sin venta", "entero"), col("valor_costo", "Valor a costo", "dinero", True, COSTOS)],
    },
    "vencimientos": {
        "grupo": "inventario", "nombre": "Próximos a vencer y vencidos", "descripcion": "Lotes con existencia que vencen en los próximos días",
        "permisos": ["inventario.ver"], "filtros": ["sede", "producto"], "dias": DIAS(90, "Vencen en los próximos "),
        "columnas": [col("producto", "Producto"), col("lote", "Lote"), col("vence_en", "Vence", "fecha"), col("dias", "Días", "entero"),
                     col("estado", "Estado"), col("sede", "Sede"), col("unidades", "Unidades", "entero", True),
                     col("valor_costo", "Valor a costo", "dinero", True, COSTOS)],
    },
    "mermas": {
        "grupo": "inventario", "nombre": "Mermas y bajas", "descripcion": "Mermas y ajustes negativos con su motivo",
        "permisos": ["inventario.ver"], "filtros": ["fechas", "sede", "producto"],
        "columnas": [col("fecha", "Fecha", "fecha_hora"), col("tipo", "Tipo"), col("producto", "Producto"), col("lote", "Lote"),
                     col("unidades", "Unidades", "entero", True), col("motivo", "Motivo"), col("usuario", "Usuario"), col("sede", "Sede"),
                     col("costo_total", "Costo", "dinero", True, COSTOS)],
    },
    "diferencias_conteo": {
        "grupo": "inventario", "nombre": "Diferencias de conteo", "descripcion": "Lo contado frente al sistema en los conteos cerrados",
        "permisos": ["inventario.ver"], "filtros": ["fechas", "sede", "producto"],
        "columnas": [col("fecha", "Cierre", "fecha_hora"), col("ubicacion", "Ubicación"), col("producto", "Producto"), col("lote", "Lote"),
                     col("sistema", "Sistema", "entero", True), col("contadas", "Contadas", "entero", True),
                     col("diferencia", "Diferencia", "entero", True), col("valor_diferencia", "Valor", "dinero", True, COSTOS),
                     col("usuario", "Cerró")],
    },
    # ---------- Compras ----------
    "compras_proveedor": {
        "grupo": "compras", "nombre": "Compras por proveedor", "descripcion": "Facturas, IVA, total y devoluciones de cada proveedor",
        "permisos": ["compras.ver"], "filtros": ["fechas", "sede"],
        "columnas": [col("proveedor", "Proveedor"), col("nit", "NIT"), col("facturas", "Facturas", "entero", True),
                     col("subtotal", "Subtotal", "dinero", True), col("iva", "IVA", "dinero", True), col("total", "Total", "dinero", True),
                     col("devoluciones", "Devoluciones", "dinero", True), col("neto", "Neto", "dinero", True),
                     col("participacion", "Participación", "porcentaje")],
    },
    "sugerencia": {"grupo": "compras", "nombre": "Sugerencia de compra", "descripcion": "Pedido sugerido por proveedor (en Compras)",
                   "permisos": ["compras.ver"], "ruta": {"name": "compras", "query": {"sugerido": "1"}}},
    "ventas_perdidas": {
        "grupo": "compras", "nombre": "Ventas perdidas",
        "descripcion": "Lo que se pidió y no había, con la equivalencia ofrecida y cuánto se recuperó", "filtros": VENTAS + ["producto"],
        "columnas": [col("producto", "Producto pedido"), col("registros", "Veces", "entero", True), col("unidades", "Unidades", "entero", True),
                     col("equivalente", "Vendido el equivalente", "entero", True), col("parcial", "Venta parcial", "entero", True),
                     col("nada", "Sin venta", "entero", True), col("recuperado", "Recuperado", "porcentaje"),
                     col("equivalente_frecuente", "Equivalente más ofrecido"), col("existencia", "Existencia hoy", "entero"),
                     col("ultima", "Última vez", "fecha_hora")],
    },
    "evolucion_costos": {
        "grupo": "compras", "nombre": "Evolución de costos", "descripcion": "Costo de cada compra frente al de la compra anterior",
        "permisos": ["compras.ver", COSTOS], "filtros": ["fechas", "sede", "producto"],
        "columnas": [col("fecha", "Factura", "fecha"), col("producto", "Producto"), col("proveedor", "Proveedor"),
                     col("presentacion", "Presentación"), col("cantidad", "Cantidad", "entero", True),
                     col("costo", "Costo", "dinero", False, COSTOS), col("costo_unitario", "Costo por unidad", "dinero", False, COSTOS),
                     col("costo_anterior", "Costo anterior por unidad", "dinero", False, COSTOS),
                     col("variacion_costo", "Variación", "porcentaje", False, COSTOS)],
    },
    "cartera": {"grupo": "compras", "nombre": "Cartera y cuentas por pagar", "descripcion": "Lo que se debe a cada proveedor (en Cartera)",
                "permisos": ["cartera.ver"], "ruta": {"name": "cartera"}},
    # ---------- Caja y dinero ----------
    "cierres": {
        "grupo": "caja", "nombre": "Cierres y descuadres", "descripcion": "Esperado, contado y diferencia de cada turno cerrado",
        "filtros": VENTAS, "agrupar": {"opciones": [("turno", "Turno"), ("cajero", "Cajero")], "defecto": "turno"},
        "columnas": [col("cerrado", "Cierre", "fecha_hora"), col("caja", "Caja"), col("cajero", "Cajero"), col("turnos", "Turnos", "entero", True),
                     col("esperado", "Esperado", "dinero", True), col("contado", "Contado", "dinero", True),
                     col("faltante", "Faltante", "dinero", True), col("sobrante", "Sobrante", "dinero", True),
                     col("diferencia", "Diferencia", "dinero", True), col("estado", "Estado")],
    },
    "ingresos_retiros": {
        "grupo": "caja", "nombre": "Ingresos y retiros de efectivo", "descripcion": "Dinero que entró o salió de la caja fuera de las ventas",
        "filtros": VENTAS,
        "columnas": [col("fecha", "Fecha", "fecha_hora"), col("tipo", "Tipo"), col("caja", "Caja"), col("valor", "Valor", "dinero"),
                     col("motivo", "Motivo"), col("usuario", "Usuario")],
    },
    "gastos_categoria": {
        "grupo": "caja", "nombre": "Gastos por categoría", "descripcion": "Gastos no anulados, por de dónde se pagaron",
        "permisos": ["gastos.ver"], "filtros": ["fechas", "sede"],
        "columnas": [col("categoria", "Categoría"), col("gastos", "Gastos", "entero", True), col("caja", "Caja", "dinero", True),
                     col("caja_menor", "Caja menor", "dinero", True), col("banco", "Banco", "dinero", True),
                     col("total", "Total", "dinero", True), col("participacion", "Participación", "porcentaje")],
    },
    # ---------- Promociones ----------
    "promociones": {
        "grupo": "promociones", "nombre": "Efectividad por promoción", "descripcion": "Ventas, unidades y descuento de cada promoción",
        "permisos": ["promociones.ver"], "filtros": VENTAS,
        "columnas": [col("promocion", "Promoción"), col("tipo", "Tipo"), col("estado", "Estado"), col("ventas", "Ventas", "entero", True),
                     col("unidades", "Unidades", "entero", True), col("neto", "Vendido", "dinero", True),
                     col("descuento", "Descuento otorgado", "dinero", True), col("porcentaje", "% de descuento", "porcentaje")],
    },
    # ---------- Piloto (F4-04): los cinco diferenciadores y la velocidad de la caja, semana por semana ----------
    "medicion_piloto": {
        "grupo": "ventas", "nombre": "Medición del piloto",
        "descripcion": "Velocidad de la caja, ventas perdidas, liquidación, venta fraccionada, alertas y SISMED por semana",
        "permisos": ["reportes.todos"], "filtros": ["fechas", "sede"],
        "columnas": [col("semana", "Semana"), col("ventas", "Ventas", "entero", True), col("segundos", "Segundos por venta", "entero"),
                     col("perdidas", "Ventas perdidas", "entero", True), col("recuperadas", "Recuperadas", "entero", True),
                     col("recuperado", "Recuperado", "porcentaje"), col("liquidadas", "Unidades liquidadas", "entero", True),
                     col("liquidado", "Vendido en liquidación", "dinero", True), col("vencidas", "Unidades vencidas dadas de baja", "entero", True),
                     col("fraccionadas", "Líneas fraccionadas", "entero", True), col("fraccion", "% fraccionado", "porcentaje"),
                     col("alertas", "Alertas", "entero", True), col("atendidas", "Alertas atendidas", "entero", True),
                     col("sismed", "Archivos SISMED", "entero", True)],
    },
    # ---------- Cumplimiento (cada uno en su pantalla, con su permiso) ----------
    "temperatura": {"grupo": "cumplimiento", "nombre": "Planilla de temperatura", "descripcion": "Tomas del mes por área",
                    "permisos": ["temperatura.ver"], "ruta": {"name": "temperatura"}},
    "libro_controlados": {"grupo": "cumplimiento", "nombre": "Libro de controlados", "descripcion": "Libro oficial y saldos por grupo",
                          "permisos": ["controlados.ver"], "ruta": {"name": "controlados", "query": {"t": "libro"}}},
    "sismed": {"grupo": "cumplimiento", "nombre": "Archivos SISMED", "descripcion": "Ventas y compras de medicamentos del periodo",
               "permisos": ["sismed.ver"], "ruta": {"name": "sismed"}},
    "auditoria": {"grupo": "cumplimiento", "nombre": "Auditoría de usuarios", "descripcion": "Quién hizo qué y cuándo",
                  "permisos": ["auditoria.ver"], "ruta": {"name": "auditoria"}},
}
