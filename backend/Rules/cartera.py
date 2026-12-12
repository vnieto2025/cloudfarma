from Rules.campo import campo

FILTROS = ["todas", "pendientes", "en_mora", "proximas", "pagadas"]
TIPOS_CUENTA = ["ahorros", "corriente", "billetera", "otra"]


def val_por_pagar(p):
    return [campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60}), campo("opcion", "filtro", p.get("filtro"), False, opciones=FILTROS),
            campo("uuid", "proveedor", p.get("proveedor_id"), False)]


def val_pagar(p):
    soporte = p.get("soporte") if isinstance(p.get("soporte"), dict) else {}
    return [campo("uuid", "cuenta por pagar", p["cuenta_id"]), campo("uuid", "cuenta bancaria", p["cuenta_bancaria_id"]),
            campo("int", "valor", p["valor"]), campo("date", "fecha", p.get("fecha"), False),
            campo("string", "referencia", p.get("referencia"), False, limite={"min": 1, "max": 60}),
            campo("bool", "pronto pago", p.get("pronto_pago"), False),
            campo("string", "soporte", soporte.get("archivo"), limite={"min": 20, "max": 8_000_000})]


def val_guardar_cuenta(p):
    return [campo("uuid", "cuenta bancaria", p.get("cuenta_bancaria_id"), False), campo("string", "nombre", p["nombre"], limite={"min": 2, "max": 60}),
            campo("string", "banco", p.get("banco"), False, limite={"min": 2, "max": 60}), campo("opcion", "tipo", p["tipo"], opciones=TIPOS_CUENTA),
            campo("string", "número", p.get("numero_final"), False, limite={"min": 1, "max": 30}), campo("bool", "activa", p.get("activo"), False),
            campo("int", "saldo inicial", p.get("saldo_inicial"), False), campo("string", "motivo", p.get("motivo"), False, limite={"min": 1, "max": 200})]


RULES = {
    "/cartera/por_pagar": val_por_pagar,
    "/cartera/cuenta": lambda p: [campo("uuid", "cuenta por pagar", p["cuenta_id"])],
    "/cartera/pagar": val_pagar,
    "/cartera/anular_pago": lambda p: [campo("uuid", "pago", p["pago_id"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200})],
    "/cartera/soporte": lambda p: [campo("uuid", "pago", p["pago_id"])],
    "/cartera/por_cobrar": lambda p: [campo("string", "texto", p.get("q"), False, limite={"min": 1, "max": 60})],
    "/cartera/bancos": lambda p: [],
    "/cartera/movimientos": lambda p: [campo("uuid", "cuenta bancaria", p["cuenta_bancaria_id"])],
    "/cartera/guardar_cuenta": val_guardar_cuenta,
    "/cartera/movimiento": lambda p: [campo("uuid", "cuenta bancaria", p["cuenta_bancaria_id"]), campo("opcion", "tipo", p["tipo"], opciones=["ingreso", "egreso"]),
                                      campo("int", "valor", p["valor"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 200}),
                                      campo("date", "fecha", p.get("fecha"), False)],
    "/cartera/exportar": lambda p: [*val_por_pagar(p), campo("opcion", "pestaña", p.get("pestana"), False, opciones=["por_pagar", "por_cobrar", "bancos"]),
                                    campo("bool", "incluir pagadas", p.get("incluir_pagadas"), False)],
}
