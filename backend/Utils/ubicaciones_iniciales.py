"""
Ubicaciones con que nace cada sede (F1-01 §6): GENERAL (vendible, prioridad 10), BODEGA (vendible, prioridad 50),
CUARENTENA y DEVOLUCIONES (no vendibles). Los códigos llevan un prefijo de la sede: "CEN-GEN" para Sede Centro.
"""
import re
from sqlalchemy import text
from Utils.tools import normalize_text, nuevo_id

INICIALES = [("General", "GEN", "ambiente", True, 10), ("Bodega", "BOD", "ambiente", True, 50),
             ("Cuarentena", "CUA", "cuarentena", False, 900), ("Devoluciones", "DEV", "devoluciones", False, 900)]


def prefijo(db, empresa_id, nombre_sede: str) -> str:
    palabras = [p for p in re.split(r"[^a-z0-9]+", normalize_text(nombre_sede)) if p and p != "sede"]
    base = (palabras[0] if palabras else "sed")[:3].upper().ljust(3, "X")
    candidato, n = base, 1
    while db.execute(text("SELECT 1 FROM ubicacion WHERE empresa_id = :e AND codigo LIKE :c"),
                     {"e": empresa_id, "c": f"{candidato}-%"}).first():
        n += 1
        candidato = f"{base}{n}"
    return candidato


def crear_ubicaciones(db, empresa_id, sede_id, nombre_sede: str):
    pre = prefijo(db, empresa_id, nombre_sede)
    for nombre, codigo, condicion, vendible, prioridad in INICIALES:
        db.execute(text("INSERT INTO ubicacion (id, empresa_id, sede_id, nombre, codigo, condicion, vendible, prioridad_venta, activo) "
                        "VALUES (:i, :e, :s, :n, :c, :cond, :v, :p, true)"),
                   {"i": nuevo_id(), "e": empresa_id, "s": sede_id, "n": nombre, "c": f"{pre}-{codigo}", "cond": condicion,
                    "v": vendible, "p": prioridad})
