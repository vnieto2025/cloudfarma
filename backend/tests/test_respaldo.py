""" Respaldos (F4-01 tarea 7.3): se restaura de verdad en otra base y se comparan conteos y archivos """
import os
import shutil
import psycopg
import pytest
from sqlalchemy import text
import respaldo
from Config.db import admin_engine

WINDOWS = r"C:\Program Files\PostgreSQL\18\bin"
if not shutil.which("pg_dump") and not os.getenv("PG_BIN") and os.path.isdir(WINDOWS):
    os.environ["PG_BIN"] = WINDOWS
pytestmark = pytest.mark.skipif(not shutil.which("pg_dump") and not os.getenv("PG_BIN"), reason="No está pg_dump")


@pytest.fixture
def lugar(tmp_path, monkeypatch):
    for nombre in ("media/empresas/a", "privado/formulas", "privado/temporal"):
        (tmp_path / nombre).mkdir(parents=True)
    (tmp_path / "media/empresas/a/foto.webp").write_bytes(b"foto" * 1000)
    (tmp_path / "privado/formulas/ñandú.bin").write_bytes(os.urandom(5 * 1024 * 1024))  # más de un bloque
    (tmp_path / "privado/temporal/x.bin").write_bytes(b"sin terminar")
    for k, v in {"MEDIA_DIR": tmp_path / "media", "PRIVADO_DIR": tmp_path / "privado", "RESPALDOS_DIR": tmp_path / "respaldos",
                 "RESPALDO_CLAVE": "clave de respaldo solo para pruebas"}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.delenv("RESPALDO_REMOTO", raising=False)
    return tmp_path


def bases():
    with respaldo.conectar("postgres") as c:
        return {n for (n,) in c.execute("SELECT datname FROM pg_database")}


def test_respaldar_probar_y_restaurar(lugar):
    archivo = respaldo.respaldar()
    contenido = archivo.read_bytes()
    assert b"foto" * 10 not in contenido and b"PGDMP" not in contenido  # cifrado
    manifiesto = respaldo.probar(archivo)
    assert manifiesto["tablas"]["producto"] > 0 and manifiesto["tablas"]["auditoria"] > 0
    assert set(manifiesto["archivos"]) == {"media/empresas/a/foto.webp", "privado/formulas/ñandú.bin"}
    assert not [b for b in bases() if b.startswith("cloudfarma_prueba_")]  # la base de prueba no queda

    # Restaurar encima de una base que ya existe: la anterior queda guardada con otro nombre
    base = f"{os.environ['DB_NAME']}_restaurada"
    media, privado = lugar / "m2", lugar / "p2"
    media.mkdir()
    (media / "vieja.txt").write_text("no perder")
    with respaldo.conectar("postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{base}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{base}"')
    try:
        with pytest.raises(respaldo.Falla):
            respaldo.restaurar(archivo, base, media, privado, False)
        respaldo.restaurar(archivo, base, media, privado, True)
        with respaldo.conectar(base) as c:
            assert respaldo.contar(c) == manifiesto["tablas"]
            # RLS y los disparadores que impiden borrar también vuelven
            assert c.execute("SELECT count(*) FROM pg_policies").fetchone()[0] > 50
            with pytest.raises(psycopg.Error):
                c.execute("DELETE FROM auditoria")
        assert (media / "empresas/a/foto.webp").read_bytes() == b"foto" * 1000
        (guardada,) = [p for p in media.iterdir() if p.name.startswith("antes_")]
        assert (guardada / "vieja.txt").read_text() == "no perder"
        assert [b for b in bases() if b.startswith(f"{base}_antes_")]
    finally:
        with respaldo.conectar("postgres", autocommit=True) as c:
            for b in bases():
                if b.startswith(base):
                    c.execute(f'DROP DATABASE IF EXISTS "{b}" WITH (FORCE)')


def test_danado_cortado_o_con_otra_clave_no_se_restaura(lugar, monkeypatch):
    archivo = respaldo.respaldar()
    bueno = archivo.read_bytes()
    cambiado = bytearray(bueno)
    cambiado[len(bueno) // 2] ^= 1
    for contenido in (bytes(cambiado), bueno[:-40], bueno[:len(bueno) // 2], b"otra cosa"):
        archivo.write_bytes(contenido)
        with pytest.raises(respaldo.Falla):
            respaldo.probar(archivo)
    archivo.write_bytes(bueno)
    monkeypatch.setenv("RESPALDO_CLAVE", "otra clave que no es la que lo cifró")
    with pytest.raises(respaldo.Falla, match="RESPALDO_CLAVE"):
        respaldo.probar(archivo)


def test_si_faltan_filas_la_prueba_lo_dice(lugar, monkeypatch):
    archivo = respaldo.respaldar()
    contar = respaldo.contar
    monkeypatch.setattr(respaldo, "contar", lambda c: {**contar(c), "producto": 1})
    with pytest.raises(respaldo.Falla, match="conteos"):
        respaldo.probar(archivo)


def test_limpieza_solo_borra_respaldos_viejos(lugar):
    carpeta = lugar / "respaldos"
    carpeta.mkdir()
    viejo, ajeno = carpeta / "cloudfarma_20260101_030000.cfr", carpeta / "importante.txt"
    for p in (viejo, ajeno):
        p.write_text("x")
        os.utime(p, (0, 0))
    nuevo = respaldo.respaldar()
    assert not viejo.exists() and ajeno.exists() and nuevo.exists()
    with admin_engine.connect() as c:
        assert c.execute(text("SELECT 1")).scalar() == 1
