from Rules.campo import campo


def val_periodo(p):
    return [campo("date", "periodo", p.get("desde"), False)]


RULES = {
    "/sismed/resumen": val_periodo,
    "/sismed/vista_previa": lambda p: val_periodo(p) + [campo("opcion", "tipo", p.get("tipo"), False, opciones=["ventas", "compras"])],
    "/sismed/documentos": lambda p: val_periodo(p) + [campo("opcion", "tipo", p.get("tipo"), False, opciones=["venta", "compra"]),
                                                      campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}),
                                                      campo("bool", "solo excluidos", p.get("solo_excluidos"), False)],
    "/sismed/generar": lambda p: val_periodo(p) + [campo("bool", "con observaciones", p.get("con_observaciones"), False)],
    "/sismed/excluir": lambda p: [campo("opcion", "tipo de documento", p["documento_tipo"], opciones=["venta", "compra"]),
                                  campo("uuid", "documento", p["documento_id"]),
                                  campo("opcion", "acción", p.get("accion"), False, opciones=["excluir", "incluir"]),
                                  campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200})],
    "/sismed/descargar": lambda p: [campo("uuid", "archivo", p["archivo_id"])],
}
