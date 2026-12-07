from Rules.campo import campo
from Utils.clientes import TIPOS_DOCUMENTO, RESPONSABILIDADES, CANALES_COMPROBANTE
from Models.cliente_model import TIPOS_PERSONA


def val_save(p):
    return [
        campo("uuid", "cliente", p.get("cliente_id"), False),
        campo("opcion", "tipo de persona", p.get("tipo_persona"), False, opciones=TIPOS_PERSONA),
        campo("opcion", "tipo de documento", p["tipo_documento"], opciones=list(TIPOS_DOCUMENTO)),
        campo("string", "número de documento", p["documento"], limite={"min": 3, "max": 24}),
        campo("int", "dígito de verificación", p.get("dv"), False),
        campo("string", "nombre", p["nombre"], limite={"min": 2, "max": 120}),
        campo("email", "correo", p.get("correo"), False),
        campo("string", "teléfono", p.get("telefono"), False, limite={"min": 7, "max": 20}),
        campo("string", "dirección", p.get("direccion"), False, limite={"min": 3, "max": 120}),
        campo("string", "municipio", p.get("municipio"), False, limite={"min": 2, "max": 80}),
        campo("opcion", "responsabilidad fiscal", p.get("responsabilidad_fiscal"), False, opciones=list(RESPONSABILIDADES)),
        campo("uuid", "lista de precios", p.get("lista_precios_id"), False),
        campo("opcion", "comprobante preferido", p.get("comprobante_preferido"), False, opciones=CANALES_COMPROBANTE),
        campo("bool", "autoriza enviar comprobantes", p.get("autoriza_comprobante"), False),
        campo("bool", "autoriza promociones", p.get("autoriza_promociones"), False),
    ]


RULES = {
    "/cliente/opciones": lambda p: [],
    "/cliente/buscar": lambda p: [campo("string", "documento", p.get("documento"), False, limite={"min": 3, "max": 24}),
                                  campo("opcion", "tipo de documento", p.get("tipo_documento"), False, opciones=list(TIPOS_DOCUMENTO)),
                                  campo("string", "texto", p.get("texto"), False, limite={"min": 1, "max": 60})],
    "/cliente/get": lambda p: [campo("uuid", "cliente", p["cliente_id"])],
    "/cliente/save": val_save,
}
