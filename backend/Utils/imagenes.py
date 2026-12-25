"""
Fotos y archivos de la empresa (F1-03 §7). Por ahora en disco, bajo MEDIA_DIR (ADR-017: sin S3 todavía).

- Fotos JPG, PNG o WebP de hasta 5 MB; se regeneran en WebP (eso además borra datos ocultos, como el GPS)
  con una versión de 1000 px y miniaturas de 320 y 96 px.
- Documentos (registro INVIMA, ficha técnica…): PDF, JPG o PNG de hasta 5 MB, tal como llegan.
Los nombres son aleatorios (128 bits) y no cambian, así que se pueden guardar en caché.
"""
import base64
import binascii
import io
import os
import secrets
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from Utils.tools import CustomException

MEDIA_DIR = Path(os.getenv("MEDIA_DIR") or Path(__file__).resolve().parent.parent / "media")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

MAX_ARCHIVO = 5 * 1024 * 1024
FORMATOS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELES = 40_000_000
TAMANOS = {"url": 1000, "miniatura_320": 320, "miniatura_96": 96}
DOCUMENTOS = {b"%PDF": "pdf", b"\x89PNG": "png", b"\xff\xd8\xff": "jpg"}


def decodificar(archivo, nombre="El archivo") -> bytes:
    """ Los archivos llegan en base64 dentro del JSON, como en RestaurantERP """
    archivo = str(archivo or "")
    if "," in archivo[:100] and archivo.startswith("data:"):
        archivo = archivo.split(",", 1)[1]
    if len(archivo) > MAX_ARCHIVO * 4 / 3 + 4:
        raise CustomException(f"{nombre} pesa más de 5 MB.")
    try:
        contenido = base64.b64decode(archivo, validate=True)
    except (binascii.Error, ValueError):
        raise CustomException(f"{nombre} no se pudo leer.")
    if len(contenido) > MAX_ARCHIVO:
        raise CustomException(f"{nombre} pesa más de 5 MB.")
    return contenido


def abrir_imagen(contenido: bytes):
    try:
        imagen = Image.open(io.BytesIO(contenido), formats=tuple(FORMATOS))
        if imagen.format not in FORMATOS:
            raise CustomException("La foto debe ser JPG, PNG o WebP.")
        if imagen.width * imagen.height > MAX_PIXELES:
            raise CustomException("La foto es demasiado grande.")
        imagen = ImageOps.exif_transpose(imagen)
        return imagen.convert("RGBA" if imagen.mode in ("RGBA", "LA", "P") else "RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise CustomException("El archivo no es una imagen válida.")


def guardar_bytes(contenido: bytes, empresa_id, carpeta: str, extension: str) -> str:
    relativa = f"empresas/{empresa_id}/{carpeta}/{secrets.token_urlsafe(16)}.{extension}"
    destino = MEDIA_DIR / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return relativa


def guardar_foto(contenido: bytes, empresa_id, carpeta="productos") -> dict:
    """ Devuelve {url, miniatura_320, miniatura_96} con las rutas relativas """
    imagen = abrir_imagen(contenido)
    rutas = {}
    for campo, lado in TAMANOS.items():
        copia = imagen.copy()
        copia.thumbnail((lado, lado))
        salida = io.BytesIO()
        copia.save(salida, "WEBP", quality=80 if lado > 96 else 75, method=6)
        rutas[campo] = guardar_bytes(salida.getvalue(), empresa_id, carpeta, "webp")
    return rutas


def guardar_logo(contenido: bytes, empresa_id) -> str:
    imagen = abrir_imagen(contenido)
    if imagen.width < imagen.height * 1.2:
        raise CustomException("El logo debe ser horizontal, más ancho que alto. Tamaño sugerido: 600 × 200 px.")
    imagen.thumbnail((800, 300))
    salida = io.BytesIO()
    imagen.save(salida, "WEBP", lossless=True, method=6)
    return guardar_bytes(salida.getvalue(), empresa_id, "logo", "webp")


def guardar_documento(contenido: bytes, empresa_id) -> str:
    extension = next((ext for firma, ext in DOCUMENTOS.items() if contenido.startswith(firma)), None)
    if not extension:
        raise CustomException("El documento debe ser PDF, JPG o PNG.")
    return guardar_bytes(contenido, empresa_id, "documentos", extension)


def ruta_segura(relativa):
    if not relativa:
        return None
    archivo = (MEDIA_DIR / relativa).resolve()
    return archivo if archivo.is_relative_to(MEDIA_DIR.resolve()) else None
