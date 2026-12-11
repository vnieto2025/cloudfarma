from Rules.campo import campo
from Models.devolucion_model import MOTIVOS_DEVOLUCION


def val_lineas(p):
    reglas = [campo("list", "líneas", p.get("lineas"))]
    for i, l in enumerate(p.get("lineas") or [], start=1):
        l = l if isinstance(l, dict) else {}
        reglas += [campo("uuid", f"línea {i}", l.get("venta_linea_id")), campo("int", f"unidades de la línea {i}", l.get("unidades")),
                   campo("bool", f"apto de la línea {i}", l.get("apto"), False)]
    return reglas


def val_comun(p):
    return [campo("uuid", "venta", p["venta_id"]), campo("opcion", "motivo", p["motivo"], opciones=list(MOTIVOS_DEVOLUCION)),
            campo("string", "observación", p.get("observacion"), False, limite={"min": 1, "max": 200})]


RULES = {
    "/devolucion/buscar": lambda p: [campo("string", "texto", p.get("texto"), False, limite={"min": 1, "max": 300}),
                                     campo("uuid", "venta", p.get("venta_id"), False)],
    "/devolucion/recientes": lambda p: [],
    "/devolucion/confirmar": lambda p: val_comun(p) + val_lineas(p) + [
        campo("opcion", "medio de reembolso", p.get("medio"), False, opciones=["mismos_medios", "efectivo", "saldo_favor", "abono_credito"]),
        campo("uuid", "crédito", p.get("credito_id"), False)],
    "/devolucion/anular": val_comun,
    "/devolucion/comprobante": lambda p: [campo("uuid", "devolución", p["devolucion_id"])],
}
