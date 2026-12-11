"""
Visibilidad de datos sensibles en las respuestas (F1-02 §4.3): no basta con ocultarlos en la interfaz,
la API no los envía a quien no tiene el permiso.
"""
CAMPOS = {
    "ver.costos": {"costo", "costo_promedio", "costo_unitario", "costo_total", "margen", "valor_costo", "costo_perdido", "costo_anterior",
                  "variacion_costo"},
    "ver.utilidad": {"utilidad", "utilidad_bruta", "margen_utilidad"},
}


def filtrar(ctx: dict, datos):
    """ Quita, en cualquier nivel de la respuesta, los campos que el usuario no puede ver """
    ocultos = set()
    for permiso, campos in CAMPOS.items():
        if not ctx.get("permisos", {}).get(permiso):
            ocultos |= campos
    if not ocultos:
        return datos

    def limpiar(valor):
        if isinstance(valor, dict):
            return {k: limpiar(v) for k, v in valor.items() if k not in ocultos}
        if isinstance(valor, list):
            return [limpiar(v) for v in valor]
        return valor

    return limpiar(datos)
