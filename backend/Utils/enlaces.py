"""
Enlaces de un solo uso que llegan por correo (F1-02 §3): definir la clave (usuario nuevo, 24 h) y recuperarla (30 min).
"""
from datetime import timedelta
from Models.enlace_acceso_model import EnlaceAccesoModel
from Models.empresa_model import EmpresaModel
from Utils import correo
from Utils.seguridad import nuevo_secreto, sha256, token_compuesto
from Utils.tools import now, nuevo_id

VIGENCIA = {"definir_clave": timedelta(hours=24), "recuperar": timedelta(minutes=30), "rescate_2fa": timedelta(minutes=30)}


def crear_enlace(db, usuario, tipo: str) -> str:
    """ Crea el enlace (sin commit) y devuelve la URL que se envía. Los anteriores del mismo tipo dejan de servir """
    for anterior in db.query(EnlaceAccesoModel).filter(EnlaceAccesoModel.usuario_id == usuario.id,
                                                       EnlaceAccesoModel.tipo == tipo,
                                                       EnlaceAccesoModel.usado_en.is_(None)).all():
        anterior.usado_en = now()
    secreto = nuevo_secreto()
    enlace = EnlaceAccesoModel({"id": nuevo_id(), "empresa_id": usuario.empresa_id, "usuario_id": usuario.id,
                                "tipo": tipo, "token_hash": sha256(secreto), "vence_en": now() + VIGENCIA[tipo]})
    db.add(enlace)
    db.flush()
    return correo.url_publica(f"/{'rescate' if tipo == 'rescate_2fa' else 'clave'}?t={token_compuesto(usuario.empresa_id, enlace.id, secreto)}")


def enviar_enlace(db, usuario, tipo: str) -> str:
    url = crear_enlace(db, usuario, tipo)
    empresa = db.get(EmpresaModel, usuario.empresa_id)
    if tipo == "definir_clave":
        asunto = f"Te dieron acceso a {empresa.nombre_comercial} en CloudFarma"
        texto = (f"Hola {usuario.nombre}:\n\nPara entrar a {empresa.nombre_comercial} en CloudFarma, define tu clave con este "
                 f"enlace (sirve una sola vez y vence en 24 horas):\n\n{url}\n\nSi no esperabas este correo, ignóralo.")
    elif tipo == "rescate_2fa":
        asunto = "Confirma que perdiste tu segundo factor de CloudFarma"
        texto = (f"Hola {usuario.nombre}:\n\nPediste a soporte quitar la verificación en dos pasos de tu cuenta en {empresa.nombre_comercial}. "
                 f"Confírmalo con tu clave en este enlace (sirve una sola vez y vence en 30 minutos):\n\n{url}\n\n"
                 "Si no lo pediste, no abras el enlace y cambia tu clave: alguien intenta entrar a tu cuenta.")
    else:
        asunto = "Recupera tu clave de CloudFarma"
        texto = (f"Hola {usuario.nombre}:\n\nPediste cambiar tu clave de {empresa.nombre_comercial}. Usa este enlace "
                 f"(sirve una sola vez y vence en 30 minutos):\n\n{url}\n\nSi no fuiste tú, ignóralo: tu clave no cambia.")
    # Recuperar la clave responde igual exista o no el correo: no puede tardar ni fallar distinto
    (correo.enviar_aparte if tipo == "recuperar" else correo.enviar)(str(usuario.correo), asunto, texto)
    return url
