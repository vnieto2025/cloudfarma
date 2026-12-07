"""
Clientes (11-01, F2-01 §5): tipos de documento, responsabilidades fiscales y qué datos exige cada documento de venta.
La misma regla está en la caja (frontend/src/utils/clientes.js) para marcar en rojo antes de cobrar.
"""
from Utils import nit as nits

# Tipos de documento de identificación más usados en caja [POR VERIFICAR la lista completa del anexo técnico, P-10]
TIPOS_DOCUMENTO = {
    "CC": "Cédula de ciudadanía", "CE": "Cédula de extranjería", "NIT": "NIT", "TI": "Tarjeta de identidad", "PA": "Pasaporte",
    "PEP": "Permiso especial de permanencia", "PPT": "Permiso por protección temporal", "NIE": "NIT de otro país",
}
# Responsabilidades fiscales frecuentes [POR VERIFICAR la lista exacta del anexo técnico, F2-01 §5.2]
RESPONSABILIDADES = {
    "R-99-PN": "No aplica (otros)", "O-13": "Gran contribuyente", "O-15": "Autorretenedor",
    "O-23": "Agente de retención IVA", "O-47": "Régimen simple de tributación",
}
CANALES_COMPROBANTE = ["impreso", "qr", "whatsapp", "correo"]

NOMBRES_CAMPO = {
    "tipo_persona": "tipo de persona", "tipo_documento": "tipo de documento", "documento": "número de documento",
    "dv": "dígito de verificación", "nombre": "nombre o razón social", "correo": "correo", "direccion": "dirección",
    "municipio": "municipio", "responsabilidad_fiscal": "responsabilidad fiscal",
}


def faltantes(cliente: dict, tipo_documento_venta: str) -> list:
    """ Campos que faltan para el documento que va a salir (F2-01 §5.2). Básico y tiquete POS no exigen nada más que
        identificar al cliente si se eligió uno; la factura electrónica exige los datos del adquirente """
    if tipo_documento_venta != "factura" or not cliente:
        return []
    campos = ["tipo_persona", "tipo_documento", "documento", "nombre", "correo", "direccion", "municipio", "responsabilidad_fiscal"]
    if cliente.get("tipo_documento") == "NIT":
        campos.insert(3, "dv")
    return [c for c in campos if cliente.get(c) in (None, "")]


def dv_valido(documento, dv) -> bool:
    return nits.valido(documento, dv)
