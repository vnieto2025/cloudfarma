from Rules.campo import campo
from Models.ubicacion_model import CONDICIONES


def uuid(nombre, valor, obligatorio=True):
    return campo("uuid", nombre, valor, obligatorio)


def val_sede(params):
    return [uuid("sede", params.get("sede_id"), False)]


def val_ubicacion(params):
    return [uuid("ubicación", params["ubicacion_id"])]


def val_ubicacion_save(params):
    return [
        uuid("ubicación", params.get("ubicacion_id"), False), uuid("sede", params.get("sede_id"), False),
        uuid("ubicación padre", params.get("padre_id"), False),
        campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 60}),
        campo("string", "descripción", params.get("descripcion"), False, limite={"min": 2, "max": 120}),
        campo("string", "código", params.get("codigo"), False, limite={"min": 2, "max": 30}),
        campo("opcion", "condición", params.get("condicion"), False, opciones=CONDICIONES),
        campo("int", "prioridad de venta", params.get("prioridad_venta"), False),
    ]


def val_ubicacion_status(params):
    return val_ubicacion(params) + [campo("bool", "activo", params["activo"])]


def val_producto(params):
    return [uuid("producto", params["producto_id"])]


def val_lotes(params):
    return val_sede(params) + [campo("opcion", "filtro", params.get("filtro"), False, opciones=["todos", "por_vencer", "vencidos", "cuarentena"]),
                               campo("string", "búsqueda", params.get("q"), False, limite={"min": 1, "max": 80})]


def val_carga(params):
    reglas = val_sede(params) + [campo("list", "líneas", params["lineas"])]
    for i, l in enumerate(params.get("lineas") or [], start=1):
        reglas += [
            uuid(f"producto de la línea {i}", l.get("producto_id")), uuid(f"ubicación de la línea {i}", l.get("ubicacion_id")),
            campo("string", f"lote de la línea {i}", l.get("lote"), False, limite={"min": 1, "max": 40}),
            campo("date", f"vencimiento de la línea {i}", l.get("vence_en"), False),
            uuid(f"presentación de la línea {i}", l.get("presentacion_id"), False),
            campo("int", f"cantidad de la línea {i}", l.get("cantidad"), False), campo("int", f"cajas de la línea {i}", l.get("cajas"), False),
            campo("int", f"sueltas de la línea {i}", l.get("sueltas"), False), campo("int", f"costo de la línea {i}", l.get("costo"), False),
        ]
    return reglas


def val_mover(params):
    return [uuid("lote", params["lote_id"]), uuid("ubicación de origen", params["origen_id"]), uuid("ubicación de destino", params["destino_id"]),
            campo("int", "unidades", params.get("unidades"), False), campo("string", "motivo", params.get("motivo"), False, limite={"min": 3, "max": 200})]


def val_simular(params):
    return val_producto(params) + val_sede(params) + [uuid("presentación", params.get("presentacion_id"), False),
                                                      campo("int", "cantidad", params.get("cantidad"), False), uuid("lote", params.get("lote_id"), False)]


RULES = {
    "/ubicacion/list": val_sede,
    "/ubicacion/contenido": val_ubicacion,
    "/ubicacion/save": val_ubicacion_save,
    "/ubicacion/change_status": val_ubicacion_status,
    "/inventario/existencias": val_producto,
    "/inventario/lotes": val_lotes,
    "/inventario/carga_inicial": val_carga,
    "/inventario/mover": val_mover,
    "/inventario/simular_salida": val_simular,
}
