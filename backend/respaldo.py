"""
Respaldos de CloudFarma (F4-01 tarea 7.3): PostgreSQL + /media + PRIVADO_DIR en un solo archivo cifrado.

    python respaldo.py ahora                                  hace un respaldo
    python respaldo.py diario                                 se queda corriendo y respalda cada día a RESPALDO_HORA (hora de Colombia)
    python respaldo.py probar [archivo]                       restaura en una base aparte, compara todos los conteos y archivos y la borra
    python respaldo.py restaurar archivo --base cloudfarma --media /datos/media --privado /datos/privado --si
    python respaldo.py list

Variables: DB_HOST, DB_PORT, DB_USER, DB_PASS, DB_NAME, MEDIA_DIR, PRIVADO_DIR, RESPALDOS_DIR y RESPALDO_CLAVE (mínimo 20 caracteres).
Opcionales: RESPALDO_HORA (3), RESPALDO_DIAS (30), RESPALDO_REMOTO (destino de rclone, p. ej. «b2:cloudfarma»), PG_BIN, RESPALDO_AVISO_CORREO.

Cómo garantiza que sirve:
- Los conteos por tabla y pg_dump leen la misma foto de la base (pg_export_snapshot), aunque se esté vendiendo.
- Cifrado AES-256-GCM por bloques con la clave derivada (scrypt). Un archivo cortado, alterado o con otra clave no se puede abrir.
- «diario» prueba la restauración cada domingo. Sin RESPALDO_CLAVE no hay forma de abrirlos: guárdala fuera del servidor, junto con
  CLAVE_CIFRADO (sin ella no se leen fórmulas ni códigos 2FA aunque la base se restaure).
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import psycopg
from psycopg import sql
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FIRMA = b"CLOUDFARMA-R1\n"
BLOQUE = 4 * 1024 * 1024
COLOMBIA = timezone(timedelta(hours=-5))
NOMBRE = re.compile(r"^cloudfarma_\d{8}_\d{6}\.cfr$")
EXTENSION = ".exe" if os.name == "nt" else ""


class Falla(Exception):
    pass


def entorno(nombre, defecto=None):
    valor = os.getenv(nombre) or defecto
    if valor is None:
        raise Falla(f"Falta {nombre}.")
    return valor


def carpeta_respaldos() -> Path:
    carpeta = Path(entorno("RESPALDOS_DIR"))
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def conectar(base=None, **opciones):
    return psycopg.connect(host=entorno("DB_HOST", "localhost"), port=int(entorno("DB_PORT", "5432")), user=entorno("DB_USER"),
                           password=entorno("DB_PASS"), dbname=base or entorno("DB_NAME"), **opciones)


def programa(nombre, *argumentos):
    """ pg_dump, pg_restore… La clave va por el entorno, no en la línea de comandos (se vería en la lista de procesos) """
    ruta = str(Path(os.environ["PG_BIN"]) / f"{nombre}{EXTENSION}") if os.getenv("PG_BIN") else nombre
    r = subprocess.run([ruta, "-h", entorno("DB_HOST", "localhost"), "-p", entorno("DB_PORT", "5432"), "-U", entorno("DB_USER"), "-w", *argumentos],
                       env={**os.environ, "PGPASSWORD": entorno("DB_PASS")}, capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise Falla(f"{nombre} falló: {r.stderr.strip()[-800:]}")


# ---------- Cifrado por bloques ----------

def _llave(sal: bytes) -> AESGCM:
    clave = entorno("RESPALDO_CLAVE")
    if len(clave) < 20:
        raise Falla("RESPALDO_CLAVE debe tener mínimo 20 caracteres.")
    return AESGCM(Scrypt(salt=sal, length=32, n=2 ** 15, r=8, p=1).derive(clave.encode()))


class Cifrador:
    """ Archivo de escritura: cada bloque lleva su número y si es el último, así no se pueden quitar, repetir ni reordenar """

    def __init__(self, archivo):
        sal, self.base = secrets.token_bytes(16), secrets.token_bytes(7)
        self.archivo, self.aes, self.n, self.pendiente = archivo, _llave(sal), 0, bytearray()
        archivo.write(FIRMA + sal + self.base)

    def _bloque(self, datos, ultimo):
        cifrado = self.aes.encrypt(self.base + struct.pack(">IB", self.n, ultimo), datos, FIRMA)
        self.archivo.write(struct.pack(">I", len(cifrado)) + cifrado)
        self.n += 1

    def write(self, datos):
        self.pendiente += datos
        while len(self.pendiente) > BLOQUE:
            self._bloque(bytes(self.pendiente[:BLOQUE]), 0)
            del self.pendiente[:BLOQUE]
        return len(datos)

    def cerrar(self):
        self._bloque(bytes(self.pendiente), 1)


class Descifrador:
    """ Archivo de lectura para tarfile """

    def __init__(self, archivo):
        if archivo.read(len(FIRMA)) != FIRMA:
            raise Falla("El archivo no es un respaldo de CloudFarma.")
        self.archivo, sal, self.base = archivo, archivo.read(16), archivo.read(7)
        self.aes, self.n, self.listo, self.fin = _llave(sal), 0, bytearray(), False

    def _siguiente(self):
        largo = self.archivo.read(4)
        if len(largo) < 4:
            raise Falla("El respaldo está cortado.")
        cifrado = self.archivo.read(struct.unpack(">I", largo)[0])
        for ultimo in (0, 1):
            try:
                self.listo += self.aes.decrypt(self.base + struct.pack(">IB", self.n, ultimo), cifrado, FIRMA)
                self.n, self.fin = self.n + 1, bool(ultimo)
                return
            except InvalidTag:
                continue
        raise Falla("El respaldo está dañado o RESPALDO_CLAVE no es la que lo cifró.")

    def read(self, cuantos=-1):
        while not self.fin and (cuantos < 0 or len(self.listo) < cuantos):
            self._siguiente()
        cuantos = len(self.listo) if cuantos < 0 else cuantos
        datos = bytes(self.listo[:cuantos])
        del self.listo[:cuantos]
        return datos


# ---------- Respaldar ----------

def contar(conexion) -> dict:
    tablas = [t for (t,) in conexion.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")]
    return {t: conexion.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))).fetchone()[0] for t in tablas}


def archivos_de(raiz: Path):
    return sorted(p for p in raiz.rglob("*") if p.is_file()) if raiz.is_dir() else []


def respaldar() -> Path:
    carpetas = {"media": Path(entorno("MEDIA_DIR")), "privado": Path(entorno("PRIVADO_DIR"))}
    destino = carpeta_respaldos() / f"cloudfarma_{datetime.now(COLOMBIA):%Y%m%d_%H%M%S}.cfr"
    parcial = destino.with_suffix(".parcial")
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
            volcado = Path(temporal) / "base.dump"
            with conectar() as c:
                c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                rol = c.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()[0]
                if not rol:
                    raise Falla("DB_USER debe ser el dueño con BYPASSRLS: con otro rol el respaldo saldría incompleto.")
                foto = c.execute("SELECT pg_export_snapshot()").fetchone()[0]
                tablas = contar(c)
                programa("pg_dump", "-Fc", "--no-owner", "--no-privileges", f"--snapshot={foto}", "-f", str(volcado), entorno("DB_NAME"))
            manifiesto = {"creado_en": datetime.now(timezone.utc).isoformat(), "tablas": tablas, "archivos": {}}
            with parcial.open("wb") as salida:
                cifrador = Cifrador(salida)
                with tarfile.open(fileobj=cifrador, mode="w|") as tar:
                    tar.add(volcado, "base.dump")
                    for nombre, raiz in carpetas.items():
                        for archivo in archivos_de(raiz):
                            relativa = archivo.relative_to(raiz).as_posix()
                            if nombre == "privado" and relativa.startswith("temporal/"):
                                continue  # fotos de ventas sin terminar: se borran solas a las 24 h
                            try:
                                contenido = archivo.read_bytes()
                            except FileNotFoundError:
                                continue
                            info = tarfile.TarInfo(f"{nombre}/{relativa}")
                            info.size, info.mtime = len(contenido), int(archivo.stat().st_mtime)
                            tar.addfile(info, _Memoria(contenido))
                            manifiesto["archivos"][info.name] = hashlib.sha256(contenido).hexdigest()
                    datos = json.dumps(manifiesto).encode()
                    info = tarfile.TarInfo("manifiesto.json")
                    info.size = len(datos)
                    tar.addfile(info, _Memoria(datos))
                cifrador.cerrar()
        parcial.rename(destino)
    finally:
        parcial.unlink(missing_ok=True)
    print(f"Respaldo listo: {destino.name} ({destino.stat().st_size / 1048576:.1f} MB, {sum(tablas.values())} filas, "
          f"{len(manifiesto['archivos'])} archivos)", flush=True)
    enviar_fuera(destino)
    limpiar(destino)
    return destino


class _Memoria:
    def __init__(self, datos):
        self.datos, self.i = datos, 0

    def read(self, n=-1):
        trozo = self.datos[self.i:] if n < 0 else self.datos[self.i:self.i + n]
        self.i += len(trozo)
        return trozo


def enviar_fuera(archivo: Path):
    remoto = os.getenv("RESPALDO_REMOTO")
    if not remoto:
        print("AVISO: sin RESPALDO_REMOTO el respaldo solo está en este servidor. Si el servidor se pierde, se pierde también.", flush=True)
        return
    r = subprocess.run(["rclone", "copy", "--checksum", str(archivo), remoto], capture_output=True, text=True)
    if r.returncode:
        raise Falla(f"El respaldo quedó en el servidor, pero no se pudo enviar fuera: {r.stderr.strip()[-500:]}")
    print(f"Enviado a {remoto}", flush=True)


def limpiar(reciente: Path):
    """ Borra solo archivos con el nombre de los respaldos y nunca el recién hecho. Los de fuera los vence el proveedor """
    limite = time.time() - int(entorno("RESPALDO_DIAS", "30")) * 86400
    for viejo in reciente.parent.iterdir():
        if NOMBRE.match(viejo.name) and viejo != reciente and viejo.stat().st_mtime < limite:
            viejo.unlink()


# ---------- Restaurar ----------

def abrir(archivo: Path, destino: Path) -> dict:
    """ Descifra y saca todo a una carpeta; comprueba cada archivo contra el manifiesto """
    with archivo.open("rb") as entrada:
        lector = Descifrador(entrada)
        with tarfile.open(fileobj=lector, mode="r|") as tar:
            tar.extractall(destino, filter="data")
        lector.read()  # hasta el último bloque: un archivo cortado se nota aquí
    manifiesto = json.loads((destino / "manifiesto.json").read_text(encoding="utf-8"))
    malos = [n for n, h in manifiesto["archivos"].items() if not (destino / n).is_file() or hashlib.sha256((destino / n).read_bytes()).hexdigest() != h]
    if malos:
        raise Falla(f"{len(malos)} archivos no coinciden con el manifiesto, p. ej. {malos[0]}")
    return manifiesto


def cargar_base(volcado: Path, base: str, manifiesto: dict):
    programa("pg_restore", "--no-owner", "--no-privileges", "--exit-on-error", "-d", base, str(volcado))
    with conectar(base) as c:
        quedaron = contar(c)
    distintas = {t: (n, quedaron.get(t)) for t, n in manifiesto["tablas"].items() if quedaron.get(t) != n}
    if distintas or set(quedaron) != set(manifiesto["tablas"]):
        raise Falla(f"Los conteos no coinciden (tabla: respaldo, restaurado): {distintas or set(quedaron) ^ set(manifiesto['tablas'])}")


def crear_base(c, base):
    c.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(base)))


def ultimo() -> Path:
    respaldos = sorted(p for p in carpeta_respaldos().iterdir() if NOMBRE.match(p.name))
    if not respaldos:
        raise Falla("No hay respaldos.")
    return respaldos[-1]


def probar(archivo: Path = None):
    archivo, inicio = archivo or ultimo(), time.time()
    base = f"cloudfarma_prueba_{secrets.token_hex(4)}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal, conectar("postgres", autocommit=True) as c:
        manifiesto = abrir(archivo, Path(temporal))
        crear_base(c, base)
        try:
            cargar_base(Path(temporal) / "base.dump", base, manifiesto)
        finally:
            c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(base)))
    print(f"Restauración probada: {archivo.name}, {len(manifiesto['tablas'])} tablas con los mismos conteos ({sum(manifiesto['tablas'].values())} "
          f"filas) y {len(manifiesto['archivos'])} archivos iguales, en {time.time() - inicio:.0f} s", flush=True)
    return manifiesto


def restaurar(archivo: Path, base: str, media: Path, privado: Path, confirmado: bool):
    """ No borra nada: la base y las carpetas que ya existen quedan con otro nombre (…_antes_FECHA) """
    if not confirmado:
        raise Falla("Detén antes el backend. Los datos actuales se guardan aparte con otro nombre. Agrega --si para seguir.")
    marca = f"antes_{datetime.now(COLOMBIA):%Y%m%d_%H%M%S}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal, conectar("postgres", autocommit=True) as c:
        manifiesto = abrir(archivo, Path(temporal))
        # Primero se carga y se compara en una base nueva; solo si todo cuadra toma el nombre definitivo
        nueva = f"{base}_{secrets.token_hex(4)}"
        crear_base(c, nueva)
        try:
            cargar_base(Path(temporal) / "base.dump", nueva, manifiesto)
        except Exception:
            c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nueva)))
            raise
        if c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (base,)).fetchone():
            c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()", (base,))
            c.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(base), sql.Identifier(f"{base}_{marca}")))
        c.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(nueva), sql.Identifier(base)))
        for nombre, destino in (("media", media), ("privado", privado)):
            # La carpeta puede ser un volumen de Docker (no se puede renombrar): se mueve lo de adentro
            destino.mkdir(parents=True, exist_ok=True)
            actuales = [p for p in destino.iterdir() if not p.name.startswith("antes_")]
            if actuales:
                (destino / marca).mkdir()
                for p in actuales:
                    shutil.move(str(p), str(destino / marca / p.name))
            for p in (Path(temporal) / nombre).iterdir() if (Path(temporal) / nombre).is_dir() else ():
                shutil.move(str(p), str(destino / p.name))
    print(f"Restaurado en «{base}». Falta «python seed.py»: vuelve a dar los permisos del rol de la aplicación.", flush=True)


# ---------- Diario ----------

def avisar(texto: str):
    print(f"ERROR: {texto}", file=sys.stderr, flush=True)
    destino = os.getenv("RESPALDO_AVISO_CORREO")
    if destino and os.getenv("SMTP_HOST"):
        try:
            from Utils.correo import enviar  # en el contenedor, este archivo vive junto al backend
            enviar(destino, "[CloudFarma] Falló el respaldo", texto)
        except Exception as error:
            print(f"ERROR: tampoco se pudo avisar por correo ({type(error).__name__})", file=sys.stderr, flush=True)


def diario():
    hora = int(entorno("RESPALDO_HORA", "3"))
    print(f"Respaldo diario a las {hora}:00 (Colombia)", flush=True)
    hecho = None
    while True:
        ahora = datetime.now(COLOMBIA)
        if ahora.hour >= hora and hecho != ahora.date():
            hoy = [p for p in carpeta_respaldos().iterdir() if NOMBRE.match(p.name) and p.name.startswith(f"cloudfarma_{ahora:%Y%m%d}")]
            hecho = ahora.date()
            try:
                if not hoy:  # si el contenedor se reinicia no repite el del día
                    archivo = respaldar()
                    if ahora.weekday() == 6:
                        probar(archivo)
            except Exception as error:
                avisar(str(error))
                time.sleep(1800)
                hecho = None  # se vuelve a intentar en media hora
        time.sleep(60)


def main():
    p = argparse.ArgumentParser(description="Respaldos de CloudFarma")
    p.add_argument("accion", choices=["ahora", "diario", "probar", "restaurar", "list"])
    p.add_argument("archivo", nargs="?", type=Path)
    p.add_argument("--base")
    p.add_argument("--media", type=Path)
    p.add_argument("--privado", type=Path)
    p.add_argument("--si", action="store_true")
    a = p.parse_args()
    try:
        if a.accion == "ahora":
            respaldar()
        elif a.accion == "diario":
            diario()
        elif a.accion == "probar":
            probar(a.archivo)
        elif a.accion == "list":
            for r in sorted(x for x in carpeta_respaldos().iterdir() if NOMBRE.match(x.name)):
                print(f"{r.name}  {r.stat().st_size / 1048576:.1f} MB")
        else:
            if not (a.archivo and a.base and a.media and a.privado):
                p.error("restaurar necesita archivo, --base, --media y --privado")
            restaurar(a.archivo, a.base, a.media, a.privado, a.si)
    except Falla as error:
        raise SystemExit(f"ERROR: {error}")


if __name__ == "__main__":
    main()
