"""
Las pruebas corren contra una base propia (DB_NAME_TEST) que se borra y se recrea en cada corrida,
con las migraciones, el rol cf_app y las dos droguerías de ejemplo de seed.py.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
load_dotenv(BASE / ".env")
os.environ["DB_NAME"] = os.environ.get("DB_NAME_TEST", "cloudfarma_test")
os.environ["APP_ENV"] = "development"
os.environ["PUBLIC_URL"] = "http://localhost:5174"
# Las pruebas ingresan muchas veces desde la misma IP: el límite por IP se prueba aparte
os.environ["LIMITE_PUBLICO"] = "100000"
# La facturación se procesa a mano en las pruebas (sin hilos que compitan)
os.environ["FACTURACION_INMEDIATA"] = "0"
os.environ["FACTURACION_TRABAJADOR"] = "0"

import psycopg  # noqa: E402
import pytest  # noqa: E402

with psycopg.connect(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
                     user=os.environ["DB_USER"], password=os.environ["DB_PASS"], dbname="postgres", autocommit=True) as c:
    c.execute(f'DROP DATABASE IF EXISTS "{os.environ["DB_NAME"]}" WITH (FORCE)')
    c.execute(f'CREATE DATABASE "{os.environ["DB_NAME"]}" ENCODING \'UTF8\' TEMPLATE template0')

from seed import preparar, DEMO_CLAVE  # noqa: E402
preparar(con_demo=True)

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402
from Config.db import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

HEADERS = {"accept": "application/json"}


@pytest.fixture
def client():
    return TestClient(app)


def post(client, path, body=None, token=None, **kwargs):
    headers = dict(HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post(path, json=body or {}, headers=headers, **kwargs)


# Secretos TOTP que las pruebas configuran, por correo
SECRETOS = {}


def codigo_totp(correo):
    """ Código vigente. Se olvida el último paso usado: las pruebas ingresan varias veces en el mismo medio minuto """
    from Config.db import admin_engine
    from Utils import totp
    with admin_engine.begin() as conexion:
        conexion.execute(text("UPDATE usuario SET mfa_ultimo_paso = NULL WHERE correo = :c"), {"c": correo})
    return totp.codigo(SECRETOS[correo], totp.paso_actual())


def segundo_paso(client, correo, data):
    """ Completa el 2FA: lo configura la primera vez (administradores) o escribe el código """
    if data.get("paso") == "configurar_2fa":
        preparado = post(client, "/auth/2fa/preparar_ingreso", {"reto": data["reto"]}).json()["data"]
        SECRETOS[correo] = preparado["secreto"]
        r = post(client, "/auth/2fa/activar_ingreso", {"reto": data["reto"], "codigo": codigo_totp(correo)})
        assert r.status_code == 200, r.text
        return r.json()["data"]
    if data.get("paso") == "2fa":
        r = post(client, "/auth/2fa", {"reto": data["reto"], "codigo": codigo_totp(correo)})
        assert r.status_code == 200, r.text
        return r.json()["data"]
    return data


def ingresar(client, correo, clave=DEMO_CLAVE, empresa_id=None):
    r = post(client, "/auth/ingresar", {"correo": correo, "clave": clave, **({"empresa_id": empresa_id} if empresa_id else {})})
    assert r.status_code == 200, r.text
    return segundo_paso(client, correo, r.json()["data"])


def token_de(client, correo, **kwargs):
    return ingresar(client, correo, **kwargs)["token"]


@pytest.fixture
def correos(monkeypatch):
    """ Captura los correos enviados en vez de escribirlos en la bandeja de desarrollo """
    from Utils import correo
    enviados = []
    monkeypatch.setattr(correo, "enviar", lambda para, asunto, texto: enviados.append({"para": para, "asunto": asunto, "texto": texto}))
    return enviados


def enlace_en(texto: str) -> str:
    """ Token del enlace (?t=...) dentro del texto de un correo """
    import re
    return re.search(r"[?&]t=([^\s]+)", texto).group(1)


def empresa_de(correo):
    """ id de la empresa de un correo (se consulta con la función de ingreso, sin contexto) """
    db = SessionLocal()
    try:
        return [str(f[0]) for f in db.execute(text("SELECT empresa_id FROM ingreso_empresas(:c)"), {"c": correo}).all()]
    finally:
        db.close()
