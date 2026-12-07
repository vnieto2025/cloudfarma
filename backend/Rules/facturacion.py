from Rules.campo import campo
from Models.config_facturacion_model import MODOS
from Models.numeracion_model import TIPOS_NUMERACION

ESTADOS_BANDEJA = ["problema", "pendiente", "enviado", "validado", "rechazado", "error_temporal", "contingencia", "emitido"]

RULES = {
    "/facturacion/conector": lambda p: [campo("string", "proveedor", p["conector"], limite={"min": 2, "max": 40})],
    "/facturacion/modo": lambda p: [campo("opcion", "modo", p["modo"], opciones=MODOS),
                                    campo("string", "motivo", p.get("motivo"), False, limite={"min": 1, "max": 300}),
                                    campo("string", "código de verificación", p.get("codigo"), False, limite={"min": 6, "max": 8}),
                                    campo("bool", "declaración", p.get("acepta_declaracion"), False)],
    "/facturacion/declaracion": lambda p: [campo("bool", "declaración", p.get("acepta"))],
    "/facturacion/numeracion_save": lambda p: [
        campo("uuid", "sede", p["sede_id"]), campo("uuid", "caja", p.get("caja_id"), False),
        campo("opcion", "tipo", p["tipo"], opciones=TIPOS_NUMERACION), campo("string", "prefijo", p["prefijo"], limite={"min": 1, "max": 10}),
        campo("int", "desde", p["desde"]), campo("int", "hasta", p.get("hasta"), False),
        campo("string", "resolución", p.get("resolucion_numero"), False, limite={"min": 3, "max": 40}),
        campo("date", "fecha de resolución", p.get("resolucion_fecha"), False), campo("date", "vigente desde", p.get("vigente_desde"), False),
        campo("date", "vigente hasta", p.get("vigente_hasta"), False)],
    "/facturacion/numeracion_estado": lambda p: [campo("uuid", "numeración", p["numeracion_id"]), campo("bool", "activo", p["activo"])],
    "/facturacion/documentos": lambda p: [campo("opcion", "estado", p.get("estado"), False, opciones=ESTADOS_BANDEJA)],
    "/facturacion/reenviar": lambda p: [campo("uuid", "documento", p["documento_id"])],
}
