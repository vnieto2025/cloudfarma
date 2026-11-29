"""
Conector de correo (ADR-009: mensajería detrás de conectores).

- Con SMTP_HOST configurado, envía por SMTP (TLS).
- Sin él (desarrollo y pruebas), deja cada correo en backend/correos_dev.jsonl para poder abrir los enlaces.
Nunca se envían claves por correo: solo enlaces de un solo uso (F1-02 §3).
"""
import json
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from Utils.tools import now

BANDEJA_DEV = Path(__file__).resolve().parent.parent / "correos_dev.jsonl"


def modo():
    return "smtp" if os.getenv("SMTP_HOST") else "consola"


def url_publica(ruta: str) -> str:
    return f"{os.getenv('PUBLIC_URL', 'http://localhost:5173').rstrip('/')}{ruta}"


def enviar(destino: str, asunto: str, texto: str):
    if modo() == "consola":
        with BANDEJA_DEV.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps({"para": destino, "asunto": asunto, "texto": texto, "en": now().isoformat()},
                                     ensure_ascii=False) + "\n")
        print(f"[correo] {destino}: {asunto}")
        return
    mensaje = EmailMessage()
    mensaje["From"] = os.getenv("SMTP_REMITENTE", os.getenv("SMTP_USUARIO", ""))
    mensaje["To"] = destino
    mensaje["Subject"] = asunto
    mensaje.set_content(texto)
    with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PUERTO", "587")), timeout=20) as smtp:
        smtp.starttls()
        if os.getenv("SMTP_USUARIO"):
            smtp.login(os.getenv("SMTP_USUARIO"), os.getenv("SMTP_CLAVE", ""))
        smtp.send_message(mensaje)
