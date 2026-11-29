"""
Firma de equivalencia (F1-03 §6, ADR-007).

firma = hash(principios ordenados (nombre, valor, unidad) normalizados + forma + liberación).

- Normalización: minúsculas, sin tildes; unidades a una base exacta (g → mg, mcg → mg) con Decimal.
- "tableta" y "tableta recubierta" son DISTINTAS (no hay grupos de formas intercambiables todavía [DECISIÓN PENDIENTE]).
- Nunca son equivalentes: concentraciones distintas, formas distintas, liberación distinta, combinaciones distintas.
- Sin principios activos no hay firma (cuidado personal, dispositivos): solo equivalencias manuales.
"""
import hashlib
from decimal import Decimal
from Utils.tools import normalize_text

# Unidad base y factor exacto
CONVERSIONES = {
    "g": ("mg", Decimal(1000)),
    "mg": ("mg", Decimal(1)),
    "mcg": ("mg", Decimal("0.001")),
    "µg": ("mg", Decimal("0.001")),
    "ug": ("mg", Decimal("0.001")),
    "ui": ("ui", Decimal(1)),
    "ml": ("ml", Decimal(1)),
    "mg/ml": ("mg/ml", Decimal(1)),
    "mg/5ml": ("mg/ml", Decimal("0.2")),
    "mcg/ml": ("mg/ml", Decimal("0.001")),
    "ui/ml": ("ui/ml", Decimal(1)),
    "%": ("%", Decimal(1)),
}


def normalizar_concentracion(valor, unidad: str):
    unidad = normalize_text(unidad).replace(" ", "")
    base, factor = CONVERSIONES.get(unidad, (unidad, Decimal(1)))
    numero = (Decimal(str(valor)) * factor).normalize()
    return format(numero, "f"), base


def firma(principios: list, forma: str, liberacion: str = None):
    """ principios: [(nombre, valor, unidad)]. None si no hay principios """
    if not principios:
        return None
    partes = sorted((normalize_text(nombre),) + normalizar_concentracion(valor, unidad) for nombre, valor, unidad in principios)
    texto = "|".join(":".join(p) for p in partes) + f"#{normalize_text(forma)}#{normalize_text(liberacion or 'inmediata')}"
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
