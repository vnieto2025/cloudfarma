"""
Catálogo fijo de CloudFarma: permisos (F1-02 §4.1), plantillas de rol (F1-02 §4.2) y parámetros (F1-02 §8).
seed.py lo sincroniza con la base; al crear una empresa se copian las plantillas a sus roles.
"""
from datetime import date

# codigo: (modulo, tipo, supervisable, descripcion)
PERMISOS = {
    "tablero.ver": ("tablero", "modulo", False, "Ver el tablero"),
    "caja.vender": ("caja", "accion", False, "Vender en caja"),
    "caja.anular_linea": ("caja", "accion", True, "Quitar una línea ya agregada"),
    "caja.anular_venta": ("caja", "accion", True, "Anular una venta"),
    "caja.descuento_manual": ("caja", "accion", True, "Descuento manual (sobre el umbral)"),
    "caja.cambiar_precio": ("caja", "accion", True, "Cambiar precio en caja"),
    "caja.abrir_cajon": ("caja", "accion", True, "Abrir cajón sin venta"),
    "caja.devolucion": ("caja", "accion", True, "Devoluciones"),
    "caja.editar_base": ("caja", "accion", True, "Editar base del turno"),
    "caja.diferencia_arqueo": ("caja", "accion", True, "Cerrar turno con diferencia sobre el umbral"),
    "caja.turnos": ("caja", "modulo", False, "Turnos y arqueos de todas las cajas"),
    "caja.anular_cierre": ("caja", "accion", False, "Anular el cierre de un turno (con doble factor)"),
    "clientes.ver": ("clientes", "modulo", False, "Ver clientes"),
    "clientes.editar": ("clientes", "accion", False, "Crear y editar clientes"),
    "clientes.cupo": ("clientes", "accion", False, "Asignar el cupo de crédito de un cliente"),
    "clientes.importar": ("clientes", "accion", False, "Importar clientes desde Excel"),
    "creditos.ver": ("creditos", "modulo", False, "Ver créditos, abonos y saldos a favor"),
    "creditos.vender": ("creditos", "accion", False, "Vender a crédito"),
    "creditos.exceder_cupo": ("creditos", "accion", True, "Vender a crédito por encima del cupo"),
    "creditos.abonar": ("creditos", "accion", False, "Registrar abonos"),
    "creditos.anular_abono": ("creditos", "accion", True, "Anular un abono"),
    "catalogo.ver": ("catalogo", "modulo", False, "Ver productos"),
    "catalogo.editar": ("catalogo", "accion", False, "Crear y editar productos, presentaciones, códigos"),
    "catalogo.precios": ("catalogo", "accion", False, "Cambiar precios"),
    "catalogo.importar": ("catalogo", "accion", False, "Importaciones"),
    "inventario.ver": ("inventario", "modulo", False, "Ver existencias, lotes, kardex"),
    "inventario.ajustar": ("inventario", "accion", True, "Ajustes positivos y negativos"),
    "inventario.merma": ("inventario", "accion", True, "Registrar mermas"),
    "inventario.trasladar": ("inventario", "accion", False, "Traslados"),
    "inventario.contar": ("inventario", "accion", False, "Conteos"),
    "inventario.cerrar_conteo": ("inventario", "accion", True, "Cerrar conteo y aplicar diferencias"),
    "inventario.carga_inicial": ("inventario", "accion", False, "Carga inicial de inventario"),
    "ubicaciones.editar": ("inventario", "accion", False, "Crear y editar ubicaciones"),
    "compras.ver": ("compras", "modulo", False, "Ver compras y proveedores"),
    "compras.registrar": ("compras", "accion", False, "Registrar y confirmar compras"),
    "compras.devolver": ("compras", "accion", True, "Devolver mercancía al proveedor"),
    "proveedores.editar": ("compras", "accion", False, "Crear y editar proveedores"),
    "cartera.ver": ("cartera", "modulo", False, "Ver cartera por pagar y por cobrar, pagos y bancos"),
    "cartera.pagar": ("cartera", "accion", False, "Registrar pagos a proveedores"),
    "cartera.anular_pago": ("cartera", "accion", True, "Anular un pago a proveedor"),
    "bancos.editar": ("cartera", "accion", False, "Crear cuentas bancarias y registrar sus movimientos"),
    "promociones.ver": ("promociones", "modulo", False, "Ver promociones y sus resultados"),
    "promociones.editar": ("promociones", "accion", False, "Crear, editar y terminar promociones y la liquidación por vencimiento"),
    "promociones.bajo_costo": ("promociones", "accion", True, "Promoción que deja productos bajo el costo o el margen mínimo"),
    "gastos.ver": ("gastos", "modulo", False, "Ver gastos, caja menor y retiros de caja"),
    "gastos.registrar": ("gastos", "accion", False, "Registrar gastos (desde la caja, la caja menor o el banco)"),
    "gastos.anular": ("gastos", "accion", True, "Anular un gasto"),
    "gastos.configurar": ("gastos", "accion", False, "Categorías de gasto, fondo y reembolso de la caja menor"),
    # Controlados (11-10, F4-01 bloque 1): la lista muestra al paciente enmascarado; verlo completo pide ver.datos_sensibles
    "controlados.ver": ("controlados", "modulo", False, "Ver dispensaciones de controlados y el directorio de médicos"),
    "controlados.editar": ("controlados", "accion", False, "Médicos prescriptores y cierre del libro de controlados"),
    "controlados.exportar": ("controlados", "accion", False, "Exportar dispensaciones y libros de controlados"),
    # Temperatura y humedad (11-11, F4-01 bloque 3): módulo que se activa por empresa (temperatura_activa)
    "temperatura.ver": ("temperatura", "modulo", False, "Ver la planilla de temperatura y humedad"),
    "temperatura.registrar": ("temperatura", "accion", False, "Registrar y anular tomas de temperatura y humedad"),
    "temperatura.configurar": ("temperatura", "accion", False, "Áreas, rangos y horarios del registro de temperatura"),
    # SISMED (11-12, F4-01 bloque 4)
    "sismed.ver": ("sismed", "modulo", False, "Ver el reporte SISMED del periodo y sus validaciones"),
    "sismed.generar": ("sismed", "accion", False, "Generar los archivos SISMED y excluir documentos del reporte"),
    "ver.costos": ("visibilidad", "visibilidad", False, "Ver costos y márgenes"),
    "ver.utilidad": ("visibilidad", "visibilidad", False, "Ver utilidad en tablero y reportes"),
    "ver.otras_sedes": ("visibilidad", "visibilidad", False, "Ver existencias de otras sedes"),
    "ver.datos_sensibles": ("visibilidad", "visibilidad", False, "Ver fórmulas y datos de pacientes"),
    "config.empresa": ("configuracion", "accion", False, "Datos de la empresa, parámetros"),
    "config.usuarios": ("configuracion", "accion", False, "Usuarios, roles, sesiones"),
    "config.terminales": ("configuracion", "accion", False, "Emparejar y revocar terminales"),
    "auditoria.ver": ("auditoria", "modulo", False, "Ver auditoría"),
    "facturacion.ver": ("facturacion", "modulo", False, "Ver modo, documentos y numeraciones"),
    "facturacion.configurar": ("facturacion", "accion", False, "Proveedor de facturación electrónica"),
    "facturacion.numeraciones": ("facturacion", "accion", False, "Numeraciones y rangos"),
    "facturacion.reenviar": ("facturacion", "accion", False, "Reenviar documentos con problema"),
    "facturacion.cambiar_modo": ("facturacion", "accion", False, "Cambiar el modo de operación y declarar régimen"),
    "reportes.ver": ("reportes", "modulo", False, "Ver reportes"),
    "reportes.exportar": ("reportes", "accion", False, "Exportar"),
    "reportes.todos": ("reportes", "visibilidad", False, "Ver en los reportes las ventas, turnos y cierres de todos los usuarios"),
}

D, S = "directo", "con_supervisor"

# Fuera de config.*, lo que solo hace el administrador (F2-00 §9: el modo lo cambia el administrador)
SOLO_ADMINISTRADOR = ["auditoria.ver", "facturacion.configurar", "facturacion.cambiar_modo",
                      # RN-TUR-06: un cierre de turno solo lo anula el administrador
                      "caja.anular_cierre"]

CAJA_SUPERVISABLE = ["caja.anular_linea", "caja.anular_venta", "caja.devolucion", "caja.descuento_manual",
                     "caja.cambiar_precio", "caja.abrir_cajon", "caja.editar_base", "caja.diferencia_arqueo"]
INVENTARIO_SUPERVISABLE = ["inventario.ajustar", "inventario.merma", "inventario.cerrar_conteo"]
INVENTARIO_OPERAR = ["inventario.trasladar", "inventario.contar", "inventario.carga_inicial"]


def _todos(codigos, modo=D):
    return {codigo: modo for codigo in codigos}


# Plantillas de rol (F1-02 §4.2): permiso -> modo
PLANTILLAS = {
    "administrador": {"nombre": "Administrador", "permisos": _todos(PERMISOS)},
    "regente": {"nombre": "Regente", "permisos": _todos(
        [p for p in PERMISOS if not p.startswith("config.") and p not in SOLO_ADMINISTRADOR])},
    "cajero": {"nombre": "Cajero", "permisos": {
        "caja.vender": D, **_todos(CAJA_SUPERVISABLE, S), "clientes.ver": D, "clientes.editar": D,
        "creditos.ver": D, "creditos.vender": D, "creditos.exceder_cupo": S, "creditos.abonar": D, "creditos.anular_abono": S,
        "catalogo.ver": D, "inventario.ver": D, "ver.otras_sedes": D,
        # Gastos pagados con el efectivo de su turno (RN-GAS-01); anular uno pide supervisor
        "gastos.registrar": D, "gastos.anular": S,
    }},
    "bodega": {"nombre": "Bodega", "permisos": {
        "catalogo.ver": D, "catalogo.editar": D, "inventario.ver": D, **_todos(INVENTARIO_SUPERVISABLE, S),
        **_todos(INVENTARIO_OPERAR), "ubicaciones.editar": D, "ver.otras_sedes": D,
        "compras.ver": D, "compras.registrar": D, "proveedores.editar": D, "compras.devolver": S,
        "temperatura.ver": D, "temperatura.registrar": D,
    }},
    "contador": {"nombre": "Contador", "permisos": {
        "catalogo.ver": D, "inventario.ver": D, "ver.costos": D, "ver.utilidad": D, "ver.otras_sedes": D,
        "reportes.ver": D, "reportes.exportar": D, "reportes.todos": D, "compras.ver": D, "creditos.ver": D, "clientes.ver": D,
        "cartera.ver": D, "gastos.ver": D, "promociones.ver": D, "temperatura.ver": D, "sismed.ver": D,
    }},
}

INICIO_UVT = date(2026, 1, 1)

# Parámetros globales de CloudFarma (empresa_id NULL)
PARAMETROS_GLOBALES = {
    "uvt": ({"valor": 52374}, INICIO_UVT),
    "tope_pos_uvt": ({"valor": 5}, INICIO_UVT),
    # Tope de ingresos de los no obligados a facturar (F2-00 §10)
    "tope_no_obligado_uvt": ({"valor": 3500}, INICIO_UVT),
    "dias_prueba": ({"valor": 30}, INICIO_UVT),
}

# Parámetros de cada empresa al crearla (F1-02 §8)
PARAMETROS_EMPRESA = {
    "semaforo_vencimiento": {"rojo_dias": 30, "ambar_dias": 90},
    "alerta_vencimiento_dias": {"valor": 90},
    "descuento_manual_umbral_pct": {"valor": 10},
    "precio_cantidades_mixtas": {"modo": "optimizar"},
    "denominaciones": [100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50],
    "ubicaciones_activas": {"valor": True},
    "2fa_obligatorio_roles": ["administrador"],
    # Caja (F2-01): diferencia de arqueo que pide supervisor, ventas en espera por caja, canal del comprobante por defecto
    "arqueo_umbral_diferencia": {"valor": 5000},
    "ventas_espera_max": {"valor": 10},
    "comprobante_defecto": {"canal": "impreso"},
    # Fórmula médica (F2-01 §4): antigüedad máxima [POR VERIFICAR con el regente], foto (nunca/controlados/siempre), Rx obligatoria
    "formula_antiguedad_dias": {"valor": 30},
    "formula_foto": {"valor": "controlados"},
    "formula_rx_obligatoria": {"valor": True},
    # Devoluciones (F2-01 §7.1): plazo en días [POR VERIFICAR con la droguería]
    "devolucion_plazo_dias": {"valor": 30},
    # Números que cada caja reserva para vender sin conexión (F2-00 §8)
    "bloque_numeracion": {"valor": 50},
    # Compras (11-04): variación de costo que pide revisar el precio (RN-COM-04) y si el IVA de la compra va al costo
    # [POR VERIFICAR con el contador: depende de si la droguería descuenta el IVA]
    "compra_variacion_costo_pct": {"valor": 3},
    "compra_costo_con_iva": {"valor": False},
    "sugerencia_ventas_perdidas_dias": {"valor": 30},
    # Créditos (11-02): interés apagado; si se activa, la tasa se escribe en cada crédito y no se valida contra la usura
    # [POR VERIFICAR con el contador o el abogado]
    "credito_interes": {"activo": False},
    # Gastos (RN-GAS-02): desde qué valor el soporte es obligatorio [POR VERIFICAR con el contador]
    "gasto_soporte_obligatorio_desde": {"valor": 100000},
    # Promociones (12-promociones): margen mínimo sobre el costo que ninguna regla puede romper sin autorización (RN-PRM-02) y
    # días de un tratamiento típico de uso crónico para advertir al liquidar (RN-PRM-06) [POR VERIFICAR con el regente]
    "promocion_margen_minimo_pct": {"valor": 0},
    "tratamiento_cronico_dias": {"valor": 30},
    # Alertas inteligentes (13.2, F3-01 tarea 7.4): la semana contra el promedio de las 4 anteriores. Los valores son los ejemplos
    # del documento [POR VERIFICAR con las droguerías piloto]
    "alertas_inteligentes": {"mermas_pct": 30, "descuadres_turnos": 3, "dejo_de_venderse_pct": 20, "dejo_de_venderse_minimo": 5,
                             "descuentos_veces": 2, "ventas_perdidas_minimo": 5},
    # Libro de controlados (11-10, F4-01 bloque 2): cada cuántos meses se cierra, cada cuántos días se cuentan, si se reciben
    # devoluciones de clientes y el formato del libro en PDF y Excel. Todo [POR VERIFICAR P-03 con un asesor farmacéutico]
    "libro_cierre_meses": {"valor": 1},
    "controlados_conteo_dias": {"valor": 30},
    "controlados_devolucion_cliente": {"valor": False},
    "libro_plantilla": {"titulo": "Libro de registro de medicamentos de control especial",
                        "columnas": ["fecha", "producto", "concepto", "documento", "detalle", "lote", "entradas", "salidas", "saldo"],
                        "pie": "Firma del director técnico: ______________________"},
    # Temperatura y humedad (11-11, F4-01 bloque 3): apagado por defecto; minutos de gracia tras la hora de una toma antes de avisar
    # que falta [POR VERIFICAR con el regente]
    "temperatura_activa": {"valor": False},
    "temperatura_margen_minutos": {"valor": 60},
    # SISMED (11-12, F4-01 bloque 4): estructura, periodicidad y quién reporta están [POR VERIFICAR]. La plantilla permite ajustar
    # el formato sin tocar código: columnas de cada archivo, separador, decimales, encabezado, nombre y si las compras van con IVA
    "sismed_plantilla": {"periodicidad_meses": 1, "separador": ",", "decimales": 2, "encabezado": True,
                         "nombre": "SISMED_{tipo}_{nit}_{periodo}.csv", "compras_con_iva": True,
                         "columnas_ventas": ["nit", "periodo", "cum", "producto", "presentacion", "unidades", "valor_total",
                                             "precio_minimo", "precio_maximo"],
                         "columnas_compras": ["nit", "periodo", "cum", "producto", "presentacion", "nit_proveedor", "unidades",
                                              "valor_total", "precio_minimo", "precio_maximo"]},
}


# Datos de catálogo de cada empresa nueva (F1-01 §6)
CATEGORIAS_INICIALES = [("Éticos", "etico"), ("Populares", "popular"), ("Cuidado personal", "cuidado_personal"), ("Bebé", "bebe"),
                        ("Dispositivos médicos", "dispositivo"), ("Servicios", "servicio")]
# (nombre, tipo, porcentaje en puntos básicos, valor fijo, activo). Clasificación tributaria [POR VERIFICAR] (F1-01 §6);
# el impuesto a bolsas nace inactivo y sin valor: lo define la droguería con su contador
IMPUESTOS_INICIALES = [("Excluido", "iva", 0, None, True), ("Exento", "iva", 0, None, True), ("IVA 19 %", "iva", 1900, None, True),
                       ("IVA 5 %", "iva", 500, None, True), ("Impuesto a bolsas", "bolsa", None, 0, False)]
LISTA_INICIAL = "Público general"
# Tipos de cliente (RN-CLI-04): cada uno es una lista de precios; sin precio propio, la lista usa el precio base
TIPOS_CLIENTE = ["Adulto mayor", "Convenio empresa", "Mayorista"]
