""" Pruebas obligatorias del esquema (F1-01 §7) para las tablas de plataforma. Corren con el rol cf_app, sujeto a RLS. """
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from Config.db import BASE, SessionLocal
from Utils.contexto import fijar_empresa
from Utils.tools import nuevo_id
from conftest import empresa_de

A = empresa_de("admin@lasalud.demo")[0]
B = empresa_de("admin@sanjorge.demo")[0]
TABLAS_EMPRESA = sorted(n for n, t in BASE.metadata.tables.items() if "empresa_id" in t.columns and n != "parametro")


# Códigos de Postgres (no dependen del idioma del servidor)
RLS = "42501"          # insufficient_privilege: la fila viola la política o no hay permiso
RESTRICCION = "23001"  # restrict_violation: triggers impedir_modificacion / impedir_borrado
CHECK = "23514"        # check_violation


def estado(error):
    return getattr(error.value.orig, "sqlstate", None)


def sesion(empresa=None):
    db = SessionLocal()
    if empresa:
        fijar_empresa(db, empresa)
    return db


@pytest.mark.parametrize("tabla", TABLAS_EMPRESA)
def test_con_empresa_a_no_se_ve_nada_de_b(tabla):
    db = sesion(A)
    try:
        ajenas = db.execute(text(f"SELECT count(*) FROM {tabla} WHERE empresa_id <> :a"), {"a": A}).scalar()
        assert ajenas == 0
    finally:
        db.close()


@pytest.mark.parametrize("tabla", ["sede", "usuario", "rol", "empresa", "auditoria", "rol_permiso"])
def test_sin_contexto_no_se_ve_nada(tabla):
    db = sesion()
    try:
        assert db.execute(text(f"SELECT count(*) FROM {tabla}")).scalar() == 0
    finally:
        db.close()


def test_empresa_solo_ve_la_propia():
    db = sesion(A)
    try:
        assert [str(i) for (i,) in db.execute(text("SELECT id FROM empresa")).all()] == [A]
    finally:
        db.close()


def test_no_se_puede_insertar_en_otra_empresa():
    db = sesion(A)
    try:
        with pytest.raises(DBAPIError) as error:
            db.execute(text("INSERT INTO sede (id, empresa_id, nombre, activo, creado_en) VALUES (:i, :b, 'Intrusa', true, now())"),
                       {"i": nuevo_id(), "b": B})
            db.flush()
        assert estado(error) == RLS
    finally:
        db.rollback()
        db.close()


def test_no_se_puede_mover_una_fila_a_otra_empresa():
    db = sesion(A)
    try:
        with pytest.raises(DBAPIError) as error:
            db.execute(text("UPDATE sede SET empresa_id = :b"), {"b": B})
        assert estado(error) == RLS
    finally:
        db.rollback()
        db.close()


@pytest.mark.parametrize("sql", ["UPDATE auditoria SET accion = 'x'", "DELETE FROM auditoria"])
def test_auditoria_es_solo_insercion(sql):
    db = sesion(A)
    try:
        assert db.execute(text("SELECT count(*) FROM auditoria")).scalar() > 0
        with pytest.raises(DBAPIError) as error:
            db.execute(text(sql))
        # cf_app ni siquiera tiene permiso; el trigger lo frena también para el dueño de las tablas
        assert estado(error) in (RLS, RESTRICCION)
    finally:
        db.rollback()
        db.close()


@pytest.mark.parametrize("tabla", ["sede", "caja", "usuario", "rol"])
def test_maestros_no_se_borran(tabla):
    db = sesion(A)
    try:
        with pytest.raises(DBAPIError, match="inact") as error:
            db.execute(text(f"DELETE FROM {tabla}"))
        assert estado(error) == RESTRICCION
    finally:
        db.rollback()
        db.close()


def test_parametro_no_se_modifica_y_ve_globales():
    db = sesion(A)
    try:
        claves = {c for (c,) in db.execute(text("SELECT clave FROM parametro")).all()}
        assert {"uvt", "dias_prueba", "semaforo_vencimiento"} <= claves
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE parametro SET valor = '{}'::jsonb"))
    finally:
        db.rollback()
        db.close()


def test_parametro_global_no_lo_crea_una_empresa():
    db = sesion(A)
    try:
        with pytest.raises(DBAPIError) as error:
            db.execute(text("INSERT INTO parametro (id, empresa_id, clave, valor, vigente_desde, creado_en) "
                            "VALUES (:i, NULL, 'uvt', '{\"valor\": 1}', current_date, now())"), {"i": nuevo_id()})
        assert estado(error) == RLS
    finally:
        db.rollback()
        db.close()


def test_supervisor_no_se_autoriza_a_si_mismo():
    db = sesion(A)
    try:
        usuario = db.execute(text("SELECT id FROM usuario LIMIT 1")).scalar()
        with pytest.raises(DBAPIError, match="ck_autorizacion_distintos"):
            db.execute(text("INSERT INTO autorizacion_supervisor (id, empresa_id, permiso, solicitante_id, supervisor_id, motivo, "
                            "token_hash, vence_en, creado_en) VALUES (:i, :a, 'caja.anular_venta', :u, :u, 'Prueba', 'x', now(), now())"),
                       {"i": nuevo_id(), "a": A, "u": usuario})
    finally:
        db.rollback()
        db.close()


def test_el_trigger_frena_tambien_al_duenio_de_las_tablas():
    from Config.db import admin_engine
    with admin_engine.connect() as conexion:
        for sql in ("UPDATE auditoria SET accion = 'x'", "DELETE FROM auditoria", "DELETE FROM parametro"):
            with pytest.raises(DBAPIError) as error:
                conexion.execute(text(sql))
            assert estado(error) == RESTRICCION
            conexion.rollback()
