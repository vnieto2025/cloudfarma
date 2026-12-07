from Rules.campo import campo

RULES = {
    "/medico/buscar": lambda p: [campo("string", "texto", p.get("texto"), False, limite={"min": 1, "max": 60})],
    "/medico/save": lambda p: [campo("string", "nombre", p["nombre"], limite={"min": 3, "max": 120}),
                               campo("string", "registro profesional", p["registro_profesional"], limite={"min": 3, "max": 30}),
                               campo("string", "especialidad", p.get("especialidad"), False, limite={"min": 2, "max": 60})],
    "/formula/subir_foto": lambda p: [campo("string", "archivo", p["archivo"])],
    "/formula/de_venta": lambda p: [campo("uuid", "venta", p["venta_id"])],
    "/formula/foto": lambda p: [campo("uuid", "fórmula", p["formula_id"])],
}
