from Rules.campo import campo


def val_filtros(p):
    return [campo("uuid", "sede", p.get("sede_id"), False), campo("string", "grupo", p.get("grupo"), False, limite={"min": 2, "max": 40}),
            campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}),
            campo("uuid", "producto", p.get("producto_id"), False), campo("uuid", "médico", p.get("medico_id"), False),
            campo("date", "desde", p.get("desde"), False), campo("date", "hasta", p.get("hasta"), False)]


def val_exportar(p):
    return val_filtros(p) + [campo("opcion", "formato", p.get("formato"), False, opciones=["xlsx", "pdf"]),
                             campo("bool", "completo", p.get("completo"), False),
                             campo("string", "motivo", p.get("motivo"), False, limite={"min": 5, "max": 200})]


def val_libro(p):
    return [campo("uuid", "sede", p.get("sede_id"), False), campo("string", "grupo", p.get("grupo"), False, limite={"min": 2, "max": 40}),
            campo("date", "periodo", p.get("desde"), False), campo("uuid", "producto", p.get("producto_id"), False)]


RULES = {
    "/controlado/resumen": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
    "/controlado/list": val_filtros,
    "/controlado/exportar": val_exportar,
    "/controlado/grupos": lambda p: [],
    "/controlado/medicos": lambda p: [campo("opcion", "estado", p.get("estado"), False, opciones=["activos", "inactivos", "todos"]),
                                      campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60})],
    "/controlado/guardar_medico": lambda p: [campo("uuid", "médico", p.get("medico_id"), False),
                                             campo("string", "nombre", p["nombre"], limite={"min": 3, "max": 120}),
                                             campo("string", "registro profesional", p["registro_profesional"], limite={"min": 3, "max": 30}),
                                             campo("string", "especialidad", p.get("especialidad"), False, limite={"min": 2, "max": 60}),
                                             campo("bool", "activo", p.get("activo"), False)],
    "/controlado/libro": lambda p: val_libro(p) + [campo("bool", "detalle", p.get("detalle"), False)],
    "/controlado/periodos": val_libro,
    "/controlado/saldos": val_libro,
    "/controlado/cerrar_libro": lambda p: val_libro(p) + [campo("date", "periodo", p["desde"]),
                                                           campo("string", "nota", p.get("nota"), False, limite={"min": 3, "max": 300})],
    "/controlado/exportar_libro": lambda p: val_libro(p) + [campo("opcion", "formato", p.get("formato"), False, opciones=["xlsx", "pdf"])],
}
