""" NIT colombiano: dígito de verificación (módulo 11 de la DIAN) """

PESOS = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]


def limpiar(nit) -> str:
    return "".join(c for c in str(nit or "") if c.isdigit())


def digito_verificacion(nit) -> int:
    digitos = limpiar(nit)
    suma = sum(int(d) * PESOS[i] for i, d in enumerate(reversed(digitos)))
    residuo = suma % 11
    return residuo if residuo < 2 else 11 - residuo


def valido(nit, dv) -> bool:
    digitos = limpiar(nit)
    return 6 <= len(digitos) <= 15 and str(dv).isdigit() and digito_verificacion(digitos) == int(dv)
