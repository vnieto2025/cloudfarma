from Rules.campo import campo

FILTROS = ["todos", "caja_menor", "caja", "banco", "movimientos_caja", "sin_soporte"]


def val_filtros(p):
    return [campo("uuid", "sede", p.get("sede_id"), False), campo("opcion", "filtro", p.get("filtro"), False, opciones=FILTROS),
            campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}),
            campo("date", "desde", p.get("desde"), False), campo("date", "hasta", p.get("hasta"), False)]


def val_registrar(p):
    soporte = p.get("soporte") if isinstance(p.get("soporte"), dict) else {}
    return [campo("uuid", "sede", p.get("sede_id"), False), campo("uuid", "categoría", p["categoria_id"]),
            campo("string", "concepto", p["concepto"], limite={"min": 3, "max": 120}),
            campo("string", "beneficiario", p.get("beneficiario"), False, limite={"min": 1, "max": 120}),
            campo("int", "valor", p["valor"]), campo("opcion", "origen", p["origen"], opciones=["caja", "caja_menor", "banco"]),
            campo("uuid", "cuenta bancaria", p.get("cuenta_bancaria_id"), p.get("origen") == "banco"),
            campo("string", "método", p.get("metodo"), False, limite={"min": 2, "max": 40}),
            campo("string", "referencia", p.get("referencia"), False, limite={"min": 1, "max": 60}),
            campo("date", "fecha", p.get("fecha"), False),
            campo("string", "soporte", soporte.get("archivo"), False, limite={"min": 20, "max": 8_000_000})]


RULES = {
    "/gasto/contexto": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
    "/gasto/registrar": val_registrar,
    "/gasto/anular": lambda p: [campo("uuid", "gasto", p["gasto_id"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200})],
    "/gasto/soporte": lambda p: [campo("uuid", "gasto", p["gasto_id"])],
    "/gasto/list": val_filtros,
    "/gasto/resumen": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
    "/gasto/exportar": val_filtros,
    "/gasto/categorias": lambda p: [],
    "/gasto/guardar_categoria": lambda p: [campo("uuid", "categoría", p.get("categoria_id"), False),
                                           campo("string", "nombre", p["nombre"], limite={"min": 2, "max": 40}),
                                           campo("bool", "activa", p.get("activo"), False)],
    "/gasto/guardar_caja_menor": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("int", "fondo", p["fondo"]),
                                            campo("uuid", "responsable", p.get("responsable_id"), False), campo("bool", "activa", p.get("activo"), False)],
    "/gasto/reembolsar": lambda p: [campo("uuid", "sede", p.get("sede_id"), False), campo("opcion", "origen", p["origen"], opciones=["caja", "banco"]),
                                    campo("uuid", "cuenta bancaria", p.get("cuenta_bancaria_id"), p.get("origen") == "banco")],
}
