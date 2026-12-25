from Rules.campo import campo


def val_filtros(p):
    return [campo("string", "reporte", p["clave"], limite={"min": 2, "max": 40}),
            campo("date", "desde", p.get("desde"), False), campo("date", "hasta", p.get("hasta"), False),
            campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "usuario", p.get("usuario_id"), False),
            campo("uuid", "producto", p.get("producto_id"), False),
            campo("string", "agrupar", p.get("agrupar"), False, limite={"min": 2, "max": 20}),
            campo("string", "orden", p.get("orden"), False, limite={"min": 2, "max": 20}),
            campo("int", "días", p.get("dias"), False), campo("int", "límite", p.get("limite"), False)]


RULES = {
    "/reportes/ejecutar": val_filtros,
    "/reportes/exportar": lambda p: val_filtros(p) + [campo("opcion", "formato", p.get("formato"), False, opciones=["xlsx", "pdf"])],
    "/reportes/favorito": lambda p: [campo("string", "reporte", p["clave"], limite={"min": 2, "max": 40}),
                                     campo("bool", "favorito", p["favorito"])],
}
