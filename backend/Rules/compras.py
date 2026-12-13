from Rules.campo import campo
from Models.devolucion_proveedor_model import MOTIVOS_DEVOLUCION_PROVEEDOR


def val_proveedor(p):
    return [
        campo("uuid", "proveedor", p.get("proveedor_id"), False),
        campo("string", "NIT", p["nit"], limite={"min": 6, "max": 20}),
        campo("int", "dígito de verificación", p.get("dv"), False),
        campo("string", "nombre", p["nombre"], limite={"min": 2, "max": 120}),
        campo("string", "contacto", p.get("contacto"), False, limite={"min": 2, "max": 80}),
        campo("string", "teléfono", p.get("telefono"), False, limite={"min": 7, "max": 20}),
        campo("email", "correo", p.get("correo"), False),
        campo("int", "plazo en días", p.get("plazo_dias"), False),
        campo("int", "días del pronto pago", p.get("pronto_pago_dias"), False),
    ]


def val_devolver(p):
    reglas = [campo("uuid", "compra", p["compra_id"]), campo("opcion", "motivo", p["motivo"], opciones=list(MOTIVOS_DEVOLUCION_PROVEEDOR)),
              campo("string", "observación", p.get("observacion"), False, limite={"min": 1, "max": 200}),
              campo("list", "líneas", p.get("lineas"))]
    for i, l in enumerate(p.get("lineas") or [], start=1):
        l = l if isinstance(l, dict) else {}
        reglas += [campo("uuid", f"línea {i}", l.get("compra_linea_id")), campo("int", f"unidades de la línea {i}", l.get("unidades")),
                   campo("uuid", f"ubicación de la línea {i}", l.get("ubicacion_id"), False)]
    return reglas


RULES = {
    "/proveedor/list": lambda p: [campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}),
                                  campo("bool", "todos", p.get("todos"), False)],
    "/proveedor/save": val_proveedor,
    "/proveedor/change_status": lambda p: [campo("uuid", "proveedor", p["proveedor_id"]), campo("bool", "activo", p["activo"])],
    "/compra/list": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "proveedor", p.get("proveedor_id"), False),
                               campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}),
                               campo("opcion", "forma de pago", p.get("forma_pago"), False, opciones=["contado", "credito"])],
    "/compra/borrador": lambda p: [campo("uuid", "borrador", p["borrador_id"])],
    "/compra/guardar": lambda p: [campo("uuid", "borrador", p.get("borrador_id"), False), campo("uuid", "sede", p.get("sede_id"), False)],
    "/compra/descartar": lambda p: [campo("uuid", "borrador", p["borrador_id"])],
    "/compra/confirmar": lambda p: [campo("uuid", "borrador", p["borrador_id"])],
    "/compra/get": lambda p: [campo("uuid", "compra", p["compra_id"])],
    "/compra/etiquetas": lambda p: [campo("uuid", "compra", p["compra_id"])],
    "/compra/devolver": val_devolver,
    "/compra/importar_xml": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("string", "archivo", p["archivo"], limite={"min": 20, "max": 7_000_000}),
                                       campo("string", "nombre del archivo", p.get("nombre"), False, limite={"min": 1, "max": 200}),
                                       campo("bool", "crear proveedor", p.get("crear_proveedor"), False)],
    "/compra/relacionar": lambda p: [campo("uuid", "borrador", p["borrador_id"]), campo("string", "producto de la factura", p["clave"], limite={"min": 1, "max": 40}),
                                     campo("uuid", "presentación", p.get("presentacion_id"), not p.get("descartar")),
                                     campo("bool", "descartar", p.get("descartar"), False)],
    "/compra/sugerencia": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "proveedor", p.get("proveedor_id"), False)],
    "/compra/sugerencia_exportar": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "proveedor", p.get("proveedor_id"), False),
                                              campo("list", "productos", p.get("items"), False),
                                              campo("opcion", "formato", p.get("formato"), False, opciones=["xlsx", "pdf"])],
}
