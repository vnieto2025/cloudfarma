"""
Personas que entran a la consola de soporte (F4-01 tarea 7.6). Solo se crean aquí, en el servidor: la API no puede.

Uso:
    python soporte.py crear --correo ana@ejemplo.com --nombre "Ana Ruiz"
    python soporte.py inactivar --correo ana@ejemplo.com
    python soporte.py list
La clave se escribe al pedirla (o en SOPORTE_CLAVE, solo para pruebas). «crear» con un correo que ya existe cambia su clave y su código.
"""
import argparse
import getpass
import os
import segno
from sqlalchemy.orm import sessionmaker
import Models  # noqa: F401
from Config.db import admin_engine
from Models.soporte_model import SoporteSesionModel, SoporteUsuarioModel
from Utils import totp
from Utils.cifrado import cifrar
from Utils.seguridad import hash_clave, problema_clave
from Utils.tools import now, nuevo_id


def crear(db, correo: str, nombre: str, clave: str) -> str:
    problema = problema_clave(clave)
    if problema:
        raise SystemExit(problema)
    secreto = totp.nuevo_secreto()
    persona = db.query(SoporteUsuarioModel).filter(SoporteUsuarioModel.correo == correo.lower()).first()
    if not persona:
        persona = SoporteUsuarioModel({"id": nuevo_id(), "correo": correo.lower()})
        db.add(persona)
    else:
        cerrar_sesiones(db, persona)
    persona.nombre, persona.hash_clave, persona.totp_secreto = nombre, hash_clave(clave), cifrar(secreto)
    persona.ultimo_paso, persona.intentos_fallidos, persona.bloqueado_hasta, persona.activo = None, 0, None, True
    db.commit()
    return secreto


def cerrar_sesiones(db, persona):
    db.query(SoporteSesionModel).filter(SoporteSesionModel.soporte_usuario_id == persona.id, SoporteSesionModel.fin.is_(None)).update({"fin": now()})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("accion", choices=["crear", "inactivar", "list"])
    p.add_argument("--correo")
    p.add_argument("--nombre")
    a = p.parse_args()
    if a.accion != "list" and not a.correo or a.accion == "crear" and not a.nombre:
        p.error("Falta --correo o --nombre.")
    db = sessionmaker(bind=admin_engine)()
    try:
        if a.accion == "list":
            for u in db.query(SoporteUsuarioModel).order_by(SoporteUsuarioModel.nombre):
                print(f"{'activo  ' if u.activo else 'inactivo'}  {u.nombre} <{u.correo}>")
        elif a.accion == "inactivar":
            u = db.query(SoporteUsuarioModel).filter(SoporteUsuarioModel.correo == a.correo.lower()).first()
            if not u:
                raise SystemExit("No existe.")
            u.activo = False
            cerrar_sesiones(db, u)
            db.commit()
            print("Inactivada. Sus sesiones se cerraron.")
        else:
            secreto = crear(db, a.correo, a.nombre, os.getenv("SOPORTE_CLAVE") or getpass.getpass("Clave (mínimo 10 caracteres): "))
            uri = totp.uri(secreto, a.correo, "CloudFarma soporte")
            print("Escanea este código con la aplicación de autenticación. No se vuelve a mostrar.\n")
            try:
                segno.make(uri).terminal(compact=True)
            except UnicodeEncodeError:
                pass  # consola de Windows sin los símbolos del QR: queda la clave para escribirla a mano
            print(f"\nClave manual: {secreto}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
