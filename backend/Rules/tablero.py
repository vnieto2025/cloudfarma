from Rules.campo import campo

RULES = {
    "/tablero/resumen": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("bool", "recalcular", p.get("recalcular"), False)],
    "/tablero/alerta_estado": lambda p: [campo("uuid", "alerta", p["alerta_id"]), campo("opcion", "estado", p["estado"], opciones=["vista", "resuelta"])],
    "/tablero/inicio": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("bool", "farmacia", p.get("farmacia"), False)],
}
