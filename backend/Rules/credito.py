from Rules.campo import campo

FILTROS = ["todos", "al_dia", "vence_semana", "en_mora", "pagados"]


def val_list(p):
    return [campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}), campo("opcion", "filtro", p.get("filtro"), False, opciones=FILTROS),
            campo("uuid", "cliente", p.get("cliente_id"), False)]


RULES = {
    "/credito/list": val_list,
    "/credito/exportar": val_list,
    "/credito/get": lambda p: [campo("uuid", "crédito", p["credito_id"])],
    "/credito/de_cliente": lambda p: [campo("uuid", "cliente", p["cliente_id"])],
    "/credito/abonar": lambda p: [campo("uuid", "crédito", p["credito_id"]), campo("int", "valor", p["valor"]),
                                  campo("uuid", "método de pago", p["metodo_pago_id"]),
                                  campo("string", "referencia", p.get("referencia"), False, limite={"min": 1, "max": 60}),
                                  campo("bool", "desde la caja", p.get("desde_caja"), False)],
    "/credito/anular_abono": lambda p: [campo("uuid", "abono", p["abono_id"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200})],
    "/credito/abono_comprobante": lambda p: [campo("uuid", "abono", p["abono_id"])],
    "/comprobante/abono": lambda p: [campo("string", "comprobante", p["token"], limite={"min": 16, "max": 64})],
}
