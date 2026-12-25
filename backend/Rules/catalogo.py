from Rules.campo import campo


def uuid(nombre, valor, obligatorio=True):
    return campo("uuid", nombre, valor, obligatorio)


def val_list(params):
    return [
        campo("string", "búsqueda", params.get("q"), False, limite={"min": 1, "max": 120}),
        campo("opcion", "filtro", params.get("filtro"), False,
              opciones=["etico", "popular", "controlados", "refrigerados", "sin_foto", "sin_invima", "incompletos"]),
        campo("opcion", "estado", params.get("estado"), False, opciones=["activos", "inactivos", "todos"]),
        uuid("categoría", params.get("categoria_id"), False),
        campo("int", "desde", params.get("desde"), False),
    ]


def val_producto(params):
    return [uuid("producto", params["producto_id"])]


def val_save(params):
    reglas = [
        uuid("producto", params.get("producto_id"), False),
        campo("string", "nombre", params["nombre"], limite={"min": 3, "max": 120}),
        uuid("categoría", params.get("categoria_id"), False),
        uuid("laboratorio", params.get("laboratorio_id"), False),
        campo("string", "laboratorio", params.get("laboratorio_nombre"), False, limite={"min": 2, "max": 80}),
        uuid("impuesto", params.get("impuesto_id"), False),
        campo("string", "registro INVIMA", params.get("registro_invima"), False, limite={"min": 3, "max": 40}),
        campo("string", "CUM", params.get("cum"), False, limite={"min": 3, "max": 20}),
        campo("date", "vencimiento del registro", params.get("registro_invima_vence"), False),
        campo("string", "información para el cliente", params.get("info_cliente"), False, limite={"min": 1, "max": 2000}),
        campo("list", "presentaciones", params["presentaciones"]),
        campo("list", "principios activos", params.get("principios"), False),
    ]
    for posicion, p in enumerate(params.get("presentaciones") or [], start=1):
        reglas += [
            campo("string", f"nombre de la presentación {posicion}", p.get("nombre"), limite={"min": 1, "max": 60}),
            campo("int", f"factor de la presentación {posicion}", p.get("factor")),
            campo("int", f"precio de la presentación {posicion}", p.get("precio"), False),
            campo("list", f"códigos de la presentación {posicion}", p.get("codigos"), False),
        ]
    return reglas


def val_status(params):
    return val_producto(params) + [campo("bool", "activo", params["activo"]),
                                   campo("string", "motivo", params.get("motivo"), False, limite={"min": 3, "max": 200})]


def val_codigo(params):
    return [campo("string", "código", params["codigo"], limite={"min": 4, "max": 120})]


def val_gs1(params):
    return [campo("string", "código GS1", params["cadena"], limite={"min": 16, "max": 120})]


def val_equivalencia(params):
    return val_producto(params) + [uuid("producto equivalente", params["equivalente_id"]),
                                   campo("opcion", "acción", params["accion"], opciones=["agregar", "excluir", "quitar"])]


def val_categoria(params):
    return [uuid("categoría", params.get("categoria_id"), False), uuid("categoría padre", params.get("padre_id"), False),
            campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 60})]


def val_laboratorio(params):
    return [campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 80})]


def val_impuesto(params):
    return [uuid("impuesto", params.get("impuesto_id"), False), campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 40}),
            campo("string", "tipo", params["tipo"], limite={"min": 2, "max": 20}),
            campo("int", "porcentaje", params.get("porcentaje_bp"), False), campo("int", "valor fijo", params.get("valor_fijo"), False)]


def val_lista(params):
    return [uuid("lista", params.get("lista_id"), False), campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 60})]


def val_maestro(params):
    return [campo("string", "código", params.get("codigo"), False, limite={"min": 4, "max": 20}),
            campo("string", "búsqueda", params.get("q"), False, limite={"min": 1, "max": 120})]


def val_precios(params):
    return val_producto(params) + [campo("list", "precios", params["precios"])]


def val_historial(params):
    return [uuid("presentación", params["presentacion_id"])]


def val_masivo(params):
    return [campo("string", "porcentaje", str(params["porcentaje"]), limite={"min": 1, "max": 8}),
            uuid("categoría", params.get("categoria_id"), False), uuid("laboratorio", params.get("laboratorio_id"), False),
            campo("int", "redondeo", params.get("redondeo"), False), campo("bool", "vista previa", params.get("vista_previa"), False)]


def val_foto(params):
    return val_producto(params) + [campo("string", "foto", params["archivo"], limite={"min": 20, "max": 8_000_000})]


def val_foto_id(params):
    return [uuid("foto", params["foto_id"])]


def val_documento(params):
    return val_producto(params) + [
        campo("string", "documento", params["archivo"], limite={"min": 20, "max": 8_000_000}),
        campo("string", "tipo", params["tipo"], limite={"min": 3, "max": 30}),
        campo("date", "vencimiento", params.get("vence_en"), False),
        campo("string", "nombre del archivo", params.get("nombre_archivo"), False, limite={"min": 1, "max": 120}),
    ]


def val_documento_id(params):
    return [uuid("documento", params["documento_id"])]


def val_logo(params):
    if params.get("quitar") is True:
        return []
    return [campo("string", "logo", params["archivo"], limite={"min": 20, "max": 8_000_000})]


def val_cargar(params):
    return [campo("string", "archivo", params["archivo"], limite={"min": 20, "max": 8_000_000}),
            campo("string", "nombre del archivo", params["nombre_archivo"], limite={"min": 1, "max": 120})]


def val_importacion(params):
    return [uuid("importación", params["importacion_id"]), campo("bool", "todo o nada", params.get("todo_o_nada"), False),
            campo("bool", "segundo plano", params.get("segundo_plano"), False)]


RULES = {
    "/importacion/cargar": val_cargar,
    "/importacion/validar": val_importacion,
    "/importacion/aplicar": val_importacion,
    "/catalogo/sincronizacion": lambda p: [campo("string", "desde", p.get("desde"), False, limite={"min": 10, "max": 40}),
                                           campo("string", "hasta", p.get("hasta"), False, limite={"min": 10, "max": 40}),
                                           uuid("cursor", p.get("despues_de"), False)],
    "/importacion/estado": lambda p: [uuid("importación", p["importacion_id"])],
    "/importacion_precios/cargar": val_cargar,
    "/importacion_precios/validar": val_importacion,
    "/importacion_precios/aplicar": val_importacion,
    "/importacion_precios/estado": lambda p: [uuid("importación", p["importacion_id"])],
    "/producto/list": val_list,
    "/producto/get": val_producto,
    "/producto/save": val_save,
    "/producto/change_status": val_status,
    "/producto/resolver_codigo": val_codigo,
    "/producto/agregar_codigo": lambda p: [campo("uuid", "presentación", p["presentacion_id"]),
                                           campo("string", "código", p["codigo"], limite={"min": 4, "max": 40})],
    "/producto/analizar_gs1": val_gs1,
    "/producto/equivalentes": val_producto,
    "/producto/equivalencia_manual": val_equivalencia,
    "/catalogo/guardar_categoria": val_categoria,
    "/catalogo/guardar_laboratorio": val_laboratorio,
    "/catalogo/guardar_impuesto": val_impuesto,
    "/catalogo/guardar_lista": val_lista,
    "/catalogo/maestro": val_maestro,
    "/catalogo/precios": val_precios,
    "/catalogo/historial_precios": val_historial,
    "/catalogo/cambio_masivo": val_masivo,
    "/catalogo/subir_foto": val_foto,
    "/catalogo/foto_principal": val_foto_id,
    "/catalogo/quitar_foto": val_foto_id,
    "/catalogo/subir_documento": val_documento,
    "/catalogo/quitar_documento": val_documento_id,
    "/empresa/logo": val_logo,
}
