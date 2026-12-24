"""
Fórmula médica y controlados (F2-01 §4). Dato sensible (RG-18):
- datos del paciente y del recetario cifrados en la aplicación (Utils/cifrado) y búsqueda por huella HMAC del documento;
- foto cifrada en disco, en PRIVADO_DIR (nunca bajo /media), servida solo con ver.datos_sensibles y auditada;
- la foto se sube a una carpeta temporal y pasa a la definitiva al finalizar la venta; las temporales se borran a las 24 h.
"""
import hashlib
import hmac
import io
import json
import os
import secrets
import time
from datetime import timedelta, date, datetime
from pathlib import Path
from Utils.tools import CustomException, fecha_local
from Utils.cifrado import cifrar, descifrar, _fernet
from Utils.imagenes import abrir_imagen, MEDIA_DIR

PRIVADO_DIR = Path(os.getenv("PRIVADO_DIR") or MEDIA_DIR.parent / "privado")
TEMPORALES = PRIVADO_DIR / "temporal"
LADO_MAXIMO = 2000
HORAS_TEMPORAL = 24


def documento_limpio(documento):
    """ «1.020.334.556» y «1020334556» son el mismo documento """
    import re
    return re.sub(r"[\s.\-]", "", str(documento)).upper() if documento else documento


def huella(tipo_documento: str, documento: str) -> str:
    """ Permite buscar el historial de un paciente sin guardar su documento en claro """
    llave = (os.getenv("CLAVE_CIFRADO") or os.getenv("MY_SECRET_KEY") or "").encode()
    return hmac.new(llave, f"{tipo_documento}:{documento}".encode(), hashlib.sha256).hexdigest()


def cifrar_json(datos: dict) -> bytes:
    return cifrar(json.dumps(datos, ensure_ascii=False))


def descifrar_json(dato) -> dict:
    texto = descifrar(dato)
    return json.loads(texto) if texto else {}


# ---------- Foto ----------

def guardar_temporal(contenido: bytes, empresa_id) -> dict:
    """ La foto se normaliza a JPEG (sin metadatos: la ubicación del teléfono no se guarda) y se cifra """
    imagen = abrir_imagen(contenido).convert("RGB")
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    salida = io.BytesIO()
    imagen.save(salida, "JPEG", quality=82)
    token = f"{empresa_id}_{secrets.token_urlsafe(18)}"
    TEMPORALES.mkdir(parents=True, exist_ok=True)
    (TEMPORALES / f"{token}.bin").write_bytes(_fernet().encrypt(salida.getvalue()))
    return {"token": token, "tamano": len(salida.getvalue()), "ancho": imagen.width, "alto": imagen.height}


def confirmar_temporal(token: str, empresa_id) -> str:
    """ Pasa la foto temporal a la carpeta de la empresa. El token lleva la empresa: otra no puede usarlo """
    if not token or not str(token).startswith(f"{empresa_id}_") or "/" in token or "\\" in token or ".." in token:
        raise CustomException("La foto de la fórmula no es válida: tómela de nuevo.")
    origen = TEMPORALES / f"{token}.bin"
    if not origen.exists():
        raise CustomException("La foto de la fórmula ya no está disponible (pasaron más de 24 horas): tómela de nuevo.")
    relativa = f"formulas/{empresa_id}/{secrets.token_urlsafe(18)}.bin"
    destino = PRIVADO_DIR / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    origen.replace(destino)
    return relativa


def leer_foto(relativa: str) -> bytes:
    archivo = (PRIVADO_DIR / relativa).resolve()
    if not relativa or not archivo.is_relative_to(PRIVADO_DIR.resolve()) or not archivo.exists():
        raise CustomException("La foto de la fórmula no está disponible.", 404)
    return _fernet().decrypt(archivo.read_bytes())


def limpiar_temporales(horas: int = HORAS_TEMPORAL) -> int:
    """ Fotos de ventas que no se finalizaron (F2-01 §4.4): se borran a las 24 h """
    if not TEMPORALES.exists():
        return 0
    limite = time.time() - horas * 3600
    borradas = 0
    for archivo in TEMPORALES.glob("*.bin"):
        if archivo.stat().st_mtime < limite:
            archivo.unlink(missing_ok=True)
            borradas += 1
    return borradas


# ---------- Validación al cobrar ----------

def validar(formulas: list, lineas: list, parametros: dict) -> list:
    """ Revisa que cada línea con fórmula o controlada esté cubierta por una fórmula completa (F2-01 §4.3).
        lineas: las de la cotización (numero, producto, unidades). Devuelve [(formula, [(linea, formulada, recetario)])] """
    por_numero = {l["numero"]: l for l in lineas}
    cubiertas = {}
    resultado = []
    hoy = fecha_local()
    for i, f in enumerate(formulas or [], start=1):
        paciente = f.get("paciente") or {}
        if not str(paciente.get("documento") or "").strip() or not str(paciente.get("nombre") or "").strip():
            raise CustomException(f"Fórmula {i}: escriba el documento y el nombre del paciente.", 400, {"codigo": "formula_incompleta"})
        if not f.get("medico_id") and not (f.get("medico") or {}).get("registro_profesional"):
            raise CustomException(f"Fórmula {i}: elija el médico o regístrelo con su número de registro.", 400, {"codigo": "formula_incompleta"})
        try:
            fecha = f["fecha"] if isinstance(f.get("fecha"), date) else datetime.strptime(str(f.get("fecha") or ""), "%Y-%m-%d").date()
        except ValueError:
            raise CustomException(f"Fórmula {i}: escriba la fecha de expedición.", 400, {"codigo": "formula_incompleta"})
        f["fecha"] = fecha
        if fecha > hoy:
            raise CustomException(f"Fórmula {i}: la fecha de expedición no puede ser futura.", 400, {"codigo": "formula_incompleta"})
        if parametros["antiguedad_dias"] and fecha < hoy - timedelta(days=parametros["antiguedad_dias"]):
            raise CustomException(f"Fórmula {i}: tiene más de {parametros['antiguedad_dias']} días; no se puede dispensar con ella.", 400,
                                  {"codigo": "formula_vencida"})
        cubre = []
        for c in f.get("lineas") or []:
            linea = por_numero.get(int(c.get("linea") or 0))
            if not linea:
                raise CustomException(f"Fórmula {i}: una de las líneas no está en la venta.")
            producto = linea["producto"]
            if producto.tipo_venta not in ("formula", "controlado"):
                raise CustomException(f"Fórmula {i}: {producto.nombre} es de venta libre.")
            if linea["numero"] in cubiertas:
                raise CustomException(f"La línea de {producto.nombre} está en dos fórmulas.")
            formulada = int(c.get("formulada") or 0)
            if formulada < linea["unidades"]:
                raise CustomException(f"{producto.nombre}: la cantidad dispensada ({linea['unidades']}) no puede ser mayor que la formulada.", 400,
                                      {"codigo": "formula_incompleta", "linea": linea["numero"]})
            recetario = str(c.get("recetario") or "").strip() or None
            if producto.tipo_venta == "controlado":
                if not recetario:
                    raise CustomException("Complete el registro del medicamento controlado para cobrar.", 409,
                                          {"codigo": "falta_formula", "linea": linea["numero"]})
                if parametros["foto"] in ("controlados", "siempre") and not f.get("foto"):
                    raise CustomException(f"Fórmula {i}: la foto es obligatoria para los controlados.", 409,
                                          {"codigo": "falta_formula", "linea": linea["numero"]})
            cubiertas[linea["numero"]] = True
            cubre.append((linea, formulada, recetario))
        if not cubre:
            raise CustomException(f"Fórmula {i}: marque al menos una línea que cubre.", 400, {"codigo": "formula_incompleta"})
        if parametros["foto"] == "siempre" and not f.get("foto"):
            raise CustomException(f"Fórmula {i}: la foto es obligatoria.", 409, {"codigo": "falta_formula"})
        resultado.append((f, cubre))
    for linea in lineas:
        tipo = linea["producto"].tipo_venta
        if linea["numero"] in cubiertas:
            continue
        if tipo == "controlado":
            raise CustomException("Complete el registro del medicamento controlado para cobrar.", 409,
                                  {"codigo": "falta_formula", "linea": linea["numero"]})
        if tipo == "formula" and parametros["rx_obligatoria"]:
            raise CustomException(f"Falta la fórmula médica de {linea['producto'].nombre}.", 409,
                                  {"codigo": "falta_formula", "linea": linea["numero"]})
    return resultado


def parametros_de(db, empresa_id) -> dict:
    from Utils.parametros import parametro
    return {
        "antiguedad_dias": int((parametro(db, empresa_id, "formula_antiguedad_dias") or {}).get("valor", 30) or 0),
        "foto": (parametro(db, empresa_id, "formula_foto") or {}).get("valor", "controlados"),
        "rx_obligatoria": (parametro(db, empresa_id, "formula_rx_obligatoria") or {}).get("valor", True) is not False,
    }
