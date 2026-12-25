"""
Corre los recorridos de interfaz sobre bases propias que se recrean antes de cada recorrido: la base de desarrollo no se toca.
Los reparte en partes que corren al mismo tiempo; cada una levanta su backend (8100…), su frontend (5180…), su base
(cloudfarma_e2e_1…), su bandeja de correo y sus carpetas de archivos.

Uso:
    python correr_todo.py                      (todos, en 4 partes)
    python correr_todo.py --partes 2
    python correr_todo.py plataforma caja      (solo esos)
    python correr_todo.py --compilado          (la versión de producción, con su política de contenido)
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
PYTHON_BACKEND = BACKEND / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
RECORRIDOS = ["ingreso", "plataforma", "catalogo", "inventario", "operaciones", "caja", "caja_cliente", "caja_formula", "turnos", "devolucion",
              "facturacion", "sin_conexion", "tablet", "compras", "compras_xml", "clientes", "creditos", "cartera", "gastos", "promociones",
              "tablero", "controlados", "temperatura", "sismed", "reportes", "accesibilidad", "tablet_completo", "tablet_webkit", "produccion", "piloto"]
CREAR = threading.Lock()  # sembrar cambia el rol cf_app, que es de todo el servidor: de a una


class Parte:
    def __init__(self, numero: int, carpeta: Path, compilado: bool):
        self.compilado = compilado
        self.api, self.app = 8100 + numero, 5180 + numero
        self.base = f"{os.getenv('DB_NAME_E2E', 'cloudfarma_e2e')}_{numero}"
        self.bandeja = carpeta / "correos.jsonl"
        self.registro = (carpeta / "backend.log").open("w", encoding="utf-8")
        self.entorno = {**os.environ, "DB_NAME": self.base, "DB_NAME_E2E": self.base, "APP_ENV": "development", "LIMITE_PUBLICO": "100000",
                        "PUBLIC_URL": f"http://localhost:{self.app}", "E2E_APP": f"http://localhost:{self.app}", "BANDEJA_DEV": str(self.bandeja),
                        "MEDIA_DIR": str(carpeta / "media"), "PRIVADO_DIR": str(carpeta / "privado"), "VITE_CACHE": str(carpeta / "vite"),
                        "VITE_BACKEND": f"http://localhost:{self.api}", "VITE_SW": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        self.procesos = []

    def python(self, *argumentos):
        r = subprocess.run([str(PYTHON_BACKEND), *argumentos], cwd=BACKEND, env=self.entorno, capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(r.stderr[-1500:])

    def sql_postgres(self, *ordenes):
        self.python("-c", "import os, psycopg; from dotenv import load_dotenv; load_dotenv();"
                    "c = psycopg.connect(host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT','5432')), user=os.getenv('DB_USER'),"
                    " password=os.getenv('DB_PASS'), dbname='postgres', autocommit=True);" + ";".join(f"c.execute({o!r})" for o in ordenes))

    def recrear_base(self):
        with CREAR:
            self.sql_postgres(f'DROP DATABASE IF EXISTS "{self.base}" WITH (FORCE)', f"CREATE DATABASE \"{self.base}\" ENCODING 'UTF8' TEMPLATE template0")
            self.python("seed.py", "--demo")
        self.bandeja.unlink(missing_ok=True)

    def levantar(self):
        self.recrear_base()
        self.procesos = [
            subprocess.Popen([str(PYTHON_BACKEND), "-m", "uvicorn", "main:app", "--port", str(self.api)], cwd=BACKEND, env=self.entorno,
                             stdout=self.registro, stderr=subprocess.STDOUT),
            subprocess.Popen(f"npx vite preview --port {self.app} --strictPort" if self.compilado else f"npx vite --port {self.app} --strictPort --bypass-lock", cwd=FRONTEND, shell=True, env=self.entorno,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]

    def correr(self, nombre: str) -> tuple:
        inicio = time.time()
        self.recrear_base()
        esperar(f"http://localhost:{self.api}/salud")
        esperar(f"http://localhost:{self.app}/")
        r = subprocess.run([sys.executable, f"{nombre}.py"], cwd=Path(__file__).parent, env=self.entorno, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, time.time() - inicio, r.stdout + r.stderr

    def cerrar(self):
        for proceso in self.procesos:
            if os.name == "nt":
                subprocess.run(f"taskkill /F /T /PID {proceso.pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                proceso.terminate()
            proceso.wait()
        self.registro.close()
        self.sql_postgres(f'DROP DATABASE IF EXISTS "{self.base}" WITH (FORCE)')


def esperar(url):
    for _ in range(120):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"No respondió {url}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("recorridos", nargs="*")
    p.add_argument("--partes", type=int, default=4)
    p.add_argument("--compilado", action="store_true")
    a = p.parse_args()
    if a.compilado:
        # La misma política que manda Caddy: si algo de la aplicación la incumple, el recorrido falla
        os.environ["VITE_CSP"] = re.search(r'Content-Security-Policy "([^"]+)"', (FRONTEND / "Caddyfile").read_text(encoding="utf-8")).group(1)
        subprocess.run("npx vite build", cwd=FRONTEND, shell=True, check=True, stdout=subprocess.DEVNULL)
    pendientes, fallidos, candado = list(a.recorridos or RECORRIDOS), [], threading.Lock()

    def trabajar(numero, carpeta):
        carpeta.mkdir()
        parte = Parte(numero, carpeta, a.compilado)
        try:
            parte.levantar()
            while True:
                with candado:
                    if not pendientes:
                        return
                    nombre = pendientes.pop(0)
                try:
                    codigo, segundos, salida = parte.correr(nombre)
                except Exception as error:
                    codigo, segundos, salida = 1, 0, str(error)
                with candado:
                    print(f"== {nombre}: {'ok' if not codigo else 'FALLÓ'} ({segundos:.0f} s)", flush=True)
                    if codigo:
                        fallidos.append(nombre)
                        print(salida[-4000:], flush=True)
        finally:
            parte.cerrar()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
        hilos = [threading.Thread(target=trabajar, args=(i, Path(temporal) / str(i))) for i in range(1, min(a.partes, len(pendientes)) + 1)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
    if pendientes:
        fallidos += pendientes
    print("Fallaron: " + ", ".join(fallidos) if fallidos else "Todos los recorridos pasaron.")
    sys.exit(1 if fallidos else 0)


if __name__ == "__main__":
    main()
