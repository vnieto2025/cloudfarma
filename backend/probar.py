"""
Corre todas las pruebas repartidas en partes al mismo tiempo, cada una con su base, su carpeta de archivos y su bandeja de correo.

Uso:  python probar.py            (6 partes)
      python probar.py 3
Las bases (cloudfarma_test_1…) se recrean en cada corrida y se borran al terminar. Una sola: python -m pytest
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def repartir(partes: int) -> list:
    """ De la más larga a la más corta, cada una a la parte con menos carga """
    grupos = [[0, []] for _ in range(partes)]
    for archivo in sorted((RAIZ / "tests").glob("test_*.py"), key=lambda a: -a.stat().st_size):
        menor = min(grupos, key=lambda g: g[0])
        menor[0] += archivo.stat().st_size
        menor[1].append(f"tests/{archivo.name}")
    # Dentro de cada parte, el orden de siempre: algunas pruebas cuentan con los datos de ejemplo recién sembrados
    return [sorted(g[1]) for g in grupos if g[1]]


def main():
    partes, corriendo = repartir(int(sys.argv[1]) if len(sys.argv) > 1 else 6), []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
        for i, archivos in enumerate(partes, start=1):
            carpeta = Path(temporal) / str(i)
            entorno = {**os.environ, "DB_NAME_TEST": f"cloudfarma_test_{i}", "MEDIA_DIR": str(carpeta / "media"), "PRIVADO_DIR": str(carpeta / "privado"),
                       "BANDEJA_DEV": str(carpeta / "correos.jsonl"), "PUERTO_SMTP_PRUEBA": str(18025 + i), "PYTHONUTF8": "1"}
            carpeta.mkdir()
            salida = (carpeta / "salida.txt").open("w+", encoding="utf-8")
            corriendo.append((i, subprocess.Popen([sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", *archivos], cwd=RAIZ,
                                                  env=entorno, stdout=salida, stderr=subprocess.STDOUT), salida))
            time.sleep(1.5)  # todas cambian el mismo rol cf_app al empezar
        malas = 0
        for i, proceso, salida in corriendo:
            codigo = proceso.wait()
            salida.seek(0)
            texto = salida.read().strip()
            salida.close()
            malas += codigo != 0
            print(f"== Parte {i}: {texto if codigo else texto.splitlines()[-1]}", flush=True)
    borrar_bases(len(partes))
    print("Fallaron pruebas." if malas else "Todas las pruebas pasaron.")
    sys.exit(1 if malas else 0)


def borrar_bases(cuantas: int):
    import psycopg
    from dotenv import load_dotenv
    load_dotenv(RAIZ / ".env")
    with psycopg.connect(host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", "5432")), user=os.environ["DB_USER"],
                         password=os.environ["DB_PASS"], dbname="postgres", autocommit=True) as c:
        for i in range(1, cuantas + 1):
            c.execute(f'DROP DATABASE IF EXISTS "cloudfarma_test_{i}" WITH (FORCE)')


if __name__ == "__main__":
    main()
