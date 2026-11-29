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


def ingresar(client, correo, clave=DEMO_CLAVE, empresa_id=None):
    r = post(client, "/auth/ingresar", {"correo": correo, "clave": clave, **({"empresa_id": empresa_id} if empresa_id else {})})
    assert r.status_code == 200, r.text
    return r.json()["data"]


def empresa_de(correo):
    """ id de la empresa de un correo (se consulta con la función de ingreso, sin contexto) """
    db = SessionLocal()
    try:
        return [str(f[0]) for f in db.execute(text("SELECT empresa_id FROM ingreso_empresas(:c)"), {"c": correo}).all()]
    finally:
        db.close()
