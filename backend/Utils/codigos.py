"""
Códigos de barras (F1-03 §3).

- RN-COD-01: EAN-13, EAN-8 y UPC-A se validan con su dígito de control; otros formatos se aceptan como "otro".
- RN-COD-03: códigos internos EAN-13 con prefijo de circulación restringida 29 + secuencia de la empresa + dígito.
  [POR VERIFICAR] que el rango no choque con códigos de peso variable si se usan básculas.
- RN-COD-05: GS1 DataMatrix: (01) GTIN, (10) lote, (17) vencimiento AAMMDD, (21) serie, con separador FNC1 (ASCII 29).
"""
import re
from datetime import date

PREFIJO_INTERNO = "29"
FNC1 = "\x1d"


def digito_control(cuerpo: str) -> int:
    """ Dígito GS1 (EAN-8, UPC-A, EAN-13, GTIN-14): pesos 3 y 1 alternados desde la derecha """
    suma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(cuerpo)))
    return (10 - suma % 10) % 10


def valido_gs1(codigo: str) -> bool:
    return codigo.isdigit() and len(codigo) in (8, 12, 13, 14) and digito_control(codigo[:-1]) == int(codigo[-1])


def limpiar(codigo) -> str:
    return re.sub(r"\s+", "", str(codigo or ""))


def clasificar(codigo: str):
    """ (tipo, error). Un EAN/UPC con dígito equivocado es un error: suele ser una digitación mala """
    codigo = limpiar(codigo)
    if not re.fullmatch(r"[0-9A-Za-z\-]{4,40}", codigo):
        return None, "El código solo puede tener letras, números y guiones (4 a 40)."
    if codigo.isdigit() and len(codigo) in (8, 12, 13):
        if not valido_gs1(codigo):
            return None, f"El dígito de control del código {codigo} no corresponde. Revisa que esté bien escrito."
        if len(codigo) == 13:
            return ("interno" if codigo.startswith(PREFIJO_INTERNO) else "ean13"), None
        return ("ean8" if len(codigo) == 8 else "upc"), None
    return "otro", None


def interno(secuencia: int) -> str:
    """ EAN-13 interno: 29 + 10 dígitos de secuencia + dígito de control """
    cuerpo = f"{PREFIJO_INTERNO}{secuencia:010d}"
    return cuerpo + str(digito_control(cuerpo))


# Identificadores de aplicación de longitud fija (sin separador) y variable (terminan en FNC1)
FIJOS = {"01": 14, "02": 14, "11": 6, "13": 6, "15": 6, "17": 6}
VARIABLES = {"10": 20, "21": 20, "240": 30}


def analizar_gs1(cadena: str) -> dict:
    """ Analiza lo que entrega un lector 2D (con o sin el prefijo ]d2 y con FNC1 como ASCII 29 o '<GS>').
        Devuelve gtin, lote, vence (fecha) y serie si vienen; ValueError si la cadena no es GS1 """
    texto = (cadena or "").replace("<GS>", FNC1).replace("\\x1d", FNC1)
    texto = re.sub(r"^\]d2|^\]C1|^\]Q3", "", texto)
    # Forma legible "(01)…(10)…": se pasa a la forma cruda
    if texto.startswith("("):
        texto = FNC1.join(f"{ai}{valor}" for ai, valor in re.findall(r"\((\d{2,4})\)([^(]*)", texto))
    resultado, i = {}, 0
    while i < len(texto):
        if texto[i] == FNC1:
            i += 1
            continue
        ai = next((a for a in (texto[i:i + 3], texto[i:i + 2]) if a in FIJOS or a in VARIABLES), None)
        if not ai:
            raise ValueError("El código no tiene el formato GS1.")
        i += len(ai)
        if ai in FIJOS:
            valor = texto[i:i + FIJOS[ai]]
            i += FIJOS[ai]
        else:
            fin = texto.find(FNC1, i)
            fin = len(texto) if fin == -1 else fin
            valor = texto[i:fin][:VARIABLES[ai]]
            i = fin
        resultado[ai] = valor
    if "01" not in resultado:
        raise ValueError("El código no trae GTIN (01).")
    gtin = resultado["01"]
    if not valido_gs1(gtin):
        raise ValueError("El GTIN del código no es válido.")
    salida = {"gtin": gtin, "ean13": gtin[1:] if gtin.startswith("0") else gtin,
              "lote": resultado.get("10"), "serie": resultado.get("21"), "vence": None}
    if resultado.get("17"):
        aa, mm, dd = int(resultado["17"][:2]), int(resultado["17"][2:4]), int(resultado["17"][4:6])
        # Día 00 = último día del mes (regla GS1)
        if dd == 0:
            siguiente = date(2000 + aa + (mm == 12), mm % 12 + 1, 1)
            salida["vence"] = date.fromordinal(siguiente.toordinal() - 1)
        else:
            salida["vence"] = date(2000 + aa, mm, dd)
    return salida
