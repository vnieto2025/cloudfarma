from Rules.campo import campo


def val_importacion(p):
    return [campo("uuid", "migración", p["importacion_id"]), campo("bool", "con errores", p.get("con_errores"), False),
            campo("bool", "en segundo plano", p.get("segundo_plano"), False)]


RULES = {
    "/migracion/revisar": lambda p: [campo("string", "archivo", p["archivo"], limite={"min": 20, "max": 8_000_000}),
                                     campo("string", "nombre del archivo", p.get("nombre_archivo"), False, limite={"min": 1, "max": 200}),
                                     campo("uuid", "sede", p.get("sede_id"), False), campo("bool", "en segundo plano", p.get("segundo_plano"), False)],
    "/migracion/aplicar": val_importacion,
    "/migracion/estado": val_importacion,
    "/migracion/errores": val_importacion,
    "/puesta_en_marcha/marcar": lambda p: [campo("string", "paso", p["clave"], limite={"min": 3, "max": 40}),
                                           campo("bool", "no aplica", p["no_aplica"])],
}
