"""
Conector de correo (ADR-009: mensajería detrás de conectores).

- Con SMTP_HOST configurado, envía por SMTP: SMTP_SEGURIDAD=starttls (587, por defecto), ssl (465) o ninguna (solo un servidor de
  pruebas en el mismo equipo). Cualquier API transaccional ofrece también SMTP, así que no se amarra a un proveedor.
- Sin él (desarrollo y pruebas), deja cada correo en backend/correos_dev.jsonl (o BANDEJA_DEV) para poder abrir los enlaces.
Cada correo va en texto y en HTML con la misma plantilla: el enlace del texto sale como botón.
Nunca se envían claves por correo: solo enlaces de un solo uso (F1-02 §3).
"""
import html
import json
import os
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from Utils.tools import CustomException, now

BANDEJA_DEV = Path(os.getenv("BANDEJA_DEV") or Path(__file__).resolve().parent.parent / "correos_dev.jsonl")
ENLACE = re.compile(r"https?://\S+")
INTENTOS = 3


def modo():
    return "smtp" if os.getenv("SMTP_HOST") else "consola"


def muestra_enlaces() -> bool:
    """ Solo en desarrollo la API devuelve los enlaces que irían por correo. En producción nunca, aunque falte el SMTP """
    return modo() == "consola" and os.getenv("APP_ENV", "production") != "production"


def url_publica(ruta: str) -> str:
    return f"{os.getenv('PUBLIC_URL', 'http://localhost:5174').rstrip('/')}{ruta}"


def plantilla(asunto: str, texto: str) -> str:
    """ HTML con tablas y estilos en línea (lo que entienden Gmail y Outlook). Todo el texto se escapa: trae nombres escritos por personas """
    bloques = []
    for parrafo in (p.strip() for p in texto.split("\n\n")):
        if not parrafo:
            continue
        if ENLACE.fullmatch(parrafo):
            url = html.escape(parrafo, quote=True)
            bloques.append(f'<p style="margin:24px 0"><a href="{url}" style="background:#0E7C66;color:#ffffff;text-decoration:none;'
                           f'font-weight:600;padding:12px 22px;border-radius:10px;display:inline-block">Abrir enlace</a></p>'
                           f'<p style="margin:0 0 16px;font-size:12px;color:#56665F;word-break:break-all">Si el botón no abre, copia esta dirección: {url}</p>')
        else:
            bloques.append(f'<p style="margin:0 0 16px">{html.escape(parrafo).replace(chr(10), "<br>")}</p>')
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{html.escape(asunto)}</title></head>'
            '<body style="margin:0;background:#F4F7F6"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px">'
            '<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:14px">'
            '<tr><td style="background:#0F2A24;color:#E6F0ED;padding:18px 28px;border-radius:14px 14px 0 0;font:700 18px Arial,sans-serif">CloudFarma</td></tr>'
            f'<tr><td style="padding:28px;font:15px/1.5 Arial,sans-serif;color:#12201C">{"".join(bloques)}</td></tr></table></td></tr></table></body></html>')


def armar(destino: str, asunto: str, texto: str) -> EmailMessage:
    remitente = os.getenv("SMTP_REMITENTE") or os.getenv("SMTP_USUARIO", "")
    mensaje = EmailMessage()
    mensaje["From"] = remitente
    mensaje["To"] = destino
    # Un salto de línea en un nombre no puede agregar encabezados
    mensaje["Subject"] = " ".join(asunto.split())
    mensaje["Date"] = formatdate()
    mensaje["Message-ID"] = make_msgid(domain=remitente.rsplit("@", 1)[-1].strip("> ") or "cloudfarma")
    mensaje.set_content(texto)
    mensaje.add_alternative(plantilla(asunto, texto), subtype="html")
    return mensaje


def _enviar_smtp(mensaje: EmailMessage):
    host, seguridad = os.getenv("SMTP_HOST"), os.getenv("SMTP_SEGURIDAD", "starttls")
    puerto = int(os.getenv("SMTP_PUERTO") or (465 if seguridad == "ssl" else 587))
    contexto = ssl.create_default_context()
    conexion = smtplib.SMTP_SSL(host, puerto, timeout=10, context=contexto) if seguridad == "ssl" else smtplib.SMTP(host, puerto, timeout=10)
    with conexion as smtp:
        if seguridad == "starttls":
            smtp.starttls(context=contexto)
        if os.getenv("SMTP_USUARIO"):
            smtp.login(os.getenv("SMTP_USUARIO"), os.getenv("SMTP_CLAVE", ""))
        smtp.send_message(mensaje)


def enviar(destino: str, asunto: str, texto: str):
    if modo() == "consola":
        with BANDEJA_DEV.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps({"para": destino, "asunto": asunto, "texto": texto, "en": now().isoformat()},
                                     ensure_ascii=False) + "\n")
        print(f"[correo] {destino}: {asunto}")
        return
    mensaje = armar(destino, asunto, texto)
    for intento in range(1, INTENTOS + 1):
        try:
            _enviar_smtp(mensaje)
            return
        except (OSError, smtplib.SMTPException) as error:
            permanente = isinstance(error, (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, ssl.SSLError))
            if permanente or intento == INTENTOS:
                from Utils.errores import registrar
                registrar("servidor", "correo", type(error).__name__, "No se pudo enviar un correo")
                raise CustomException("No se pudo enviar el correo. Revisa la dirección o intenta más tarde.", 502)
            time.sleep(intento)


def enviar_aparte(destino: str, asunto: str, texto: str):
    """ Sin que la petición espere: comprobantes y recuperación de clave (esperar delataría qué correos existen) """
    if modo() == "consola":
        enviar(destino, asunto, texto)
        return

    def tarea():
        try:
            enviar(destino, asunto, texto)
        except CustomException:
            pass  # ya quedó en el registro de errores
    threading.Thread(target=tarea, daemon=True).start()
