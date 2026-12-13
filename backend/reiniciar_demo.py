"""
Borra la base de desarrollo (DB_NAME del .env) y la vuelve a crear con las dos droguerías de ejemplo completas: productos,
lotes por vencer, clientes, proveedores, bancos y caja menor. Para pruebas manuales; nunca en producción.

Uso:  env\\Scripts\\python reiniciar_demo.py
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")
base = os.environ.get("DB_NAME", "")
if os.environ.get("APP_ENV", "development") != "development" or not base or "prod" in base.lower():
    sys.exit(f"Solo en desarrollo (APP_ENV={os.environ.get('APP_ENV')}, DB_NAME={base}).")
if input(f"Se borrará la base «{base}» con todo lo que tenga. Escriba SI para seguir: ").strip().upper() != "SI":
    sys.exit("Cancelado.")

import psycopg  # noqa: E402

with psycopg.connect(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")), user=os.environ["DB_USER"],
                     password=os.environ["DB_PASS"], dbname="postgres", autocommit=True) as c:
    c.execute(f'DROP DATABASE IF EXISTS "{base}" WITH (FORCE)')
    c.execute(f'CREATE DATABASE "{base}" ENCODING \'UTF8\' TEMPLATE template0')

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed import preparar  # noqa: E402

preparar(con_demo=True)
correos = Path(__file__).resolve().parent / "correos_dev.jsonl"
correos.unlink(missing_ok=True)
print(f"Listo: «{base}» tiene las droguerías de ejemplo. Clave de todos los usuarios: farmacia2026")
