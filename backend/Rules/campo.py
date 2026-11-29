# Arma una regla de validación para Validator.validacion_datos_entrada
def campo(tipo: str, nombre: str, valor, obligatorio: bool = True, **extra):
    regla = {
        "tipo": tipo,
        "campo": nombre,
        "valor": valor,
        "obligatorio": obligatorio,
    }
    regla.update(extra)
    return regla


