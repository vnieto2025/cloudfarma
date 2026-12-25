from Rules.campo import campo
from Models.area_condicion_model import TIPOS_AREA

# La temperatura puede ser negativa y llegar con coma decimal: la valida la clase (Class/Temperatura.decimas)


def val_mes(p):
    return [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "área", p.get("area_id"), False),
            campo("string", "mes", p.get("mes"), False, limite={"min": 7, "max": 7})]


RULES = {
    "/temperatura/planilla": val_mes,
    "/temperatura/exportar": lambda p: val_mes(p) + [campo("opcion", "formato", p.get("formato"), False, opciones=["xlsx", "pdf"])],
    "/temperatura/areas": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
    "/temperatura/sugeridas": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
    "/temperatura/registrar": lambda p: [campo("uuid", "área", p["area_id"]), campo("hora", "hora de la toma", p["momento"]),
                                         campo("date", "fecha", p.get("fecha"), False),
                                         campo("string", "causa", p.get("novedad_causa"), False, limite={"min": 3, "max": 300}),
                                         campo("string", "acción", p.get("novedad_accion"), False, limite={"min": 3, "max": 300})],
    "/temperatura/anular": lambda p: [campo("uuid", "toma", p["toma_id"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200})],
    "/temperatura/guardar_area": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "área", p.get("area_id"), False),
                                            campo("string", "nombre", p["nombre"], limite={"min": 2, "max": 40}),
                                            campo("opcion", "tipo", p["tipo"], opciones=list(TIPOS_AREA)),
                                            campo("list", "horarios", p["horarios"]), campo("bool", "activo", p.get("activo"), False)],
}
