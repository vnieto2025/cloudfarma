from Rules.campo import campo

ESTADOS = ["todas", "activa", "programada", "vencida", "pausada", "terminada"]


def val_promocion(p):
    alcance = p.get("alcance") if isinstance(p.get("alcance"), dict) else {}
    reglas = [campo("uuid", "promoción", p.get("promocion_id"), False), campo("string", "nombre", p["nombre"], limite={"min": 3, "max": 80}),
              campo("opcion", "tipo", p["tipo"], opciones=["descuento", "precio", "liquidacion"]),
              campo("int", "porcentaje", p.get("porcentaje"), False), campo("int", "precio", p.get("precio"), False),
              campo("uuid", "presentación", p.get("presentacion_id"), False), campo("list", "escalones", p.get("escalones"), False),
              campo("list", "sedes", p.get("sedes"), False), campo("date", "desde", p.get("desde"), False), campo("date", "hasta", p.get("hasta"), False),
              campo("list", "días", p.get("dias"), False),
              campo("string", "hora inicial", p.get("hora_desde"), False, limite={"min": 5, "max": 5}),
              campo("string", "hora final", p.get("hora_hasta"), False, limite={"min": 5, "max": 5}),
              campo("bool", "acumulable", p.get("acumulable"), False), campo("int", "prioridad", p.get("prioridad"), False),
              campo("bool", "incluye controlados", p.get("incluye_controlados"), False)]
    for clave, nombre in (("productos", "productos"), ("laboratorios", "laboratorios"), ("categorias", "categorías"), ("poblaciones", "poblaciones")):
        reglas.append(campo("list", nombre, alcance.get(clave), False))
        if clave != "poblaciones":
            for i, valor in enumerate(alcance.get(clave) or [], start=1):
                reglas.append(campo("uuid", f"{nombre} ({i})", valor))
    for i, s in enumerate(p.get("sedes") or [], start=1):
        reglas.append(campo("uuid", f"sede {i}", s))
    for i, e in enumerate(p.get("escalones") or [], start=1):
        reglas += [campo("int", f"días del escalón {i}", e.get("dias") if isinstance(e, dict) else "x"),
                   campo("int", f"porcentaje del escalón {i}", e.get("porcentaje") if isinstance(e, dict) else "x")]
    for i, d in enumerate(p.get("dias") or [], start=1):
        reglas.append(campo("int", f"día {i}", d))
    return reglas


RULES = {
    "/promocion/contexto": lambda p: [],
    "/promocion/list": lambda p: [campo("opcion", "estado", p.get("estado"), False, opciones=ESTADOS),
                                  campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60})],
    "/promocion/detalle": lambda p: [campo("uuid", "promoción", p["promocion_id"])],
    "/promocion/revisar": val_promocion,
    "/promocion/guardar": val_promocion,
    "/promocion/estado": lambda p: [campo("uuid", "promoción", p["promocion_id"]),
                                    campo("opcion", "acción", p["accion"], opciones=["pausar", "activar", "terminar"]),
                                    campo("string", "motivo", p.get("motivo"), False, limite={"min": 3, "max": 200})],
    "/promocion/liquidacion": lambda p: [campo("uuid", "sede", p.get("sede_id"), False)],
}
