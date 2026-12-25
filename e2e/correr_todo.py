"""
Corre los recorridos de interfaz sobre una base propia (DB_NAME_E2E, por defecto cloudfarma_e2e) que se recrea antes
de cada recorrido: la base de desarrollo no se toca. Levanta el backend (puerto 8100) y el frontend (5180).

Uso:
    python correr_todo.py              (todos)
    python correr_todo.py plataforma   (uno)
"""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
PYTHON_BACKEND = BACKEND / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
RECORRIDOS = ["ingreso", "plataforma", "catalogo", "inventario", "operaciones", "caja", "caja_cliente", "caja_formula", "turnos", "devolucion", "facturacion", "sin_conexion", "tablet", "compras", "compras_xml", "clientes", "creditos", "cartera", "gastos", "promociones", "tablero", "controlados", "temperatura", "sismed", "reportes", "accesibilidad", "tablet_completo", "tablet_webkit"]
BASE = os.getenv("DB_NAME_E2E", "cloudfarma_e2e")
ENTORNO = {**os.environ, "DB_NAME": BASE, "APP_ENV": "development", "PUBLIC_URL": "http://localhost:5180", "LIMITE_PUBLICO": "100000"}


def recrear_base():
    codigo = (
        "import os, psycopg; from dotenv import load_dotenv; load_dotenv();"
        "c = psycopg.connect(host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT','5432')), user=os.getenv('DB_USER'),"
        " password=os.getenv('DB_PASS'), dbname='postgres', autocommit=True);"
        f"c.execute('DROP DATABASE IF EXISTS \"{BASE}\" WITH (FORCE)');"
        f"c.execute('CREATE DATABASE \"{BASE}\" ENCODING ''UTF8'' TEMPLATE template0')"
    )
    subprocess.run([str(PYTHON_BACKEND), "-c", codigo], cwd=BACKEND, env=ENTORNO, check=True)
    subprocess.run([str(PYTHON_BACKEND), "seed.py", "--demo"], cwd=BACKEND, env=ENTORNO, check=True, stdout=subprocess.DEVNULL)
    (BACKEND / "correos_dev.jsonl").unlink(missing_ok=True)


def esperar(url):
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"No respondió {url}")


def main():
    elegidos = sys.argv[1:] or RECORRIDOS
    backend = subprocess.Popen([str(PYTHON_BACKEND), "-m", "uvicorn", "main:app", "--port", "8100"], cwd=BACKEND, env=ENTORNO,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    frontend = subprocess.Popen("npx vite --port 5180 --strictPort --bypass-lock", cwd=FRONTEND, shell=True,
                                env={**ENTORNO, "VITE_BACKEND": "http://localhost:8100", "VITE_SW": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fallidos = []
    try:
        for nombre in elegidos:
            recrear_base()
            esperar("http://localhost:8100/salud")
            esperar("http://localhost:5180/")
            print(f"== {nombre}", flush=True)
            if subprocess.run([sys.executable, f"{nombre}.py"], cwd=Path(__file__).parent).returncode:
                fallidos.append(nombre)
    finally:
        backend.terminate()
        if os.name == "nt":
            subprocess.run(f"taskkill /F /T /PID {frontend.pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            frontend.terminate()
    print("Fallaron: " + ", ".join(fallidos) if fallidos else "Todos los recorridos pasaron.")
    sys.exit(1 if fallidos else 0)


if __name__ == "__main__":
    main()
