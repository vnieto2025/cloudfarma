"""
Aplica las migraciones (Alembic), crea el rol de la aplicación con sus permisos y carga el catálogo fijo
(permisos y parámetros globales). Se puede ejecutar varias veces: no duplica lo que ya existe.

Uso:
    python seed.py            (esquema, rol cf_app y catálogo)
    python seed.py --demo     (además, dos droguerías de ejemplo con sus usuarios)

El usuario de DB_USER es el dueño de las tablas (cf_migraciones en producción) y necesita BYPASSRLS
para sembrar los parámetros globales: las tablas tienen FORCE ROW LEVEL SECURITY (ADR-013).
"""
import argparse
import os
from pathlib import Path
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
import Models  # noqa: F401 (registra todas las tablas)
from Config.db import admin_engine, SessionLocal
from Models.permiso_model import PermisoModel
from Models.parametro_model import ParametroModel
from Models.usuario_model import UsuarioModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.usuario_sede_model import UsuarioSedeModel
from Utils.catalogo import PERMISOS, PARAMETROS_GLOBALES
from Utils.empresa_nueva import crear_empresa
from Utils.seguridad import hash_clave
from Utils.tools import nuevo_id

DEMO_CLAVE = "farmacia2026"


def literal(valor: str):
    return "'" + str(valor).replace("'", "''") + "'"


def migrar(engine=None):
    """ Lleva la base de datos a la última versión del esquema """
    base = Path(__file__).resolve().parent
    config = AlembicConfig(str(base / "alembic.ini"))
    config.set_main_option("script_location", str(base / "migrations"))
    if engine is not None:
        with engine.begin() as conexion:
            config.attributes["connection"] = conexion
            command.upgrade(config, "head")
    else:
        command.upgrade(config, "head")


def rol_aplicacion(engine, usuario, clave):
    """ cf_app: sin superusuario ni BYPASSRLS, así RLS la limita siempre (F1-01 §2) """
    with engine.begin() as conn:
        existe = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": usuario}).first()
        accion = "ALTER" if existe else "CREATE"
        conn.execute(text(f'{accion} ROLE "{usuario}" LOGIN PASSWORD {literal(clave)} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE'))
        base = conn.execute(text("SELECT current_database()")).scalar()
        conn.execute(text(f'GRANT CONNECT ON DATABASE "{base}" TO "{usuario}"'))
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{usuario}"'))
        conn.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{usuario}"'))
        # Catálogo global: la aplicación solo lo lee
        conn.execute(text(f'REVOKE INSERT, UPDATE, DELETE ON permiso, producto_maestro FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON historial_precio FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON auditoria, parametro FROM "{usuario}"'))
        conn.execute(text(f'REVOKE ALL ON alembic_version FROM "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION ingreso_empresas(citext) TO "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION nit_registrado(text) TO "{usuario}"'))


def catalogo(engine):
    db = sessionmaker(bind=engine)()
    try:
        for codigo, (modulo, tipo, supervisable, descripcion) in PERMISOS.items():
            permiso = db.get(PermisoModel, codigo)
            if not permiso:
                db.add(PermisoModel({"codigo": codigo, "modulo": modulo, "tipo": tipo,
                                     "supervisable": supervisable, "descripcion": descripcion}))
            else:
                permiso.modulo, permiso.tipo, permiso.supervisable, permiso.descripcion = modulo, tipo, supervisable, descripcion
        for clave, (valor, desde) in PARAMETROS_GLOBALES.items():
            existe = db.query(ParametroModel).filter(ParametroModel.clave == clave, ParametroModel.empresa_id.is_(None)).first()
            if not existe:
                db.add(ParametroModel({"id": nuevo_id(), "clave": clave, "valor": valor, "vigente_desde": desde}))
        db.commit()
    finally:
        db.close()


DEMO = [
    {
        "empresa": {"nit": "900123456", "dv": 8, "razon_social": "Droguería La Salud S.A.S.", "nombre_comercial": "Droguería La Salud"},
        "sede": "Sede Centro",
        "usuarios": [
            ("Paula Gómez", "admin@lasalud.demo", "administrador", False, "Dueña"),
            ("Laura Ríos", "regente@lasalud.demo", "regente", False, "Regente de farmacia"),
            ("Andrés Pérez", "cajero@lasalud.demo", "cajero", False, "Cajero"),
            ("Jorge Mesa", "bodega@lasalud.demo", "bodega", False, "Auxiliar de bodega"),
            ("Contadora Demo", "contador@demo.co", "contador", True, "Contadora externa"),
        ],
    },
    {
        "empresa": {"nit": "901765432", "dv": 1, "razon_social": "Droguería San Jorge S.A.S.", "nombre_comercial": "Droguería San Jorge"},
        "sede": "Sede Principal",
        "usuarios": [
            ("Marta Díaz", "admin@sanjorge.demo", "administrador", False, "Dueña"),
            ("Contadora Demo", "contador@demo.co", "contador", True, "Contadora externa"),
        ],
    },
]


def demo():
    """ Dos droguerías de ejemplo. Se crean con el rol de la aplicación: prueba de punta a punta que RLS deja crear """
    db = SessionLocal()
    try:
        for definicion in DEMO:
            empresa = definicion["empresa"]
            existe = db.execute(text("SELECT 1 FROM ingreso_empresas(:c)"), {"c": definicion["usuarios"][0][1]}).first()
            db.rollback()
            if existe:
                print("ya existe", empresa["nombre_comercial"])
                continue
            creada = crear_empresa(db, empresa, definicion["sede"])
            for nombre, correo, plantilla, solo_lectura, cargo in definicion["usuarios"]:
                usuario = UsuarioModel({"id": nuevo_id(), "empresa_id": creada["empresa_id"], "nombre": nombre, "correo": correo,
                                        "hash_clave": hash_clave(DEMO_CLAVE), "debe_cambiar_clave": False,
                                        "es_solo_lectura": solo_lectura, "cargo": cargo})
                db.add(usuario)
                db.flush()
                db.add(UsuarioRolModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "rol_id": creada["roles"][plantilla]}))
                db.add(UsuarioSedeModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "sede_id": creada["sede_id"]}))
            db.commit()
            print("creada", empresa["nombre_comercial"], "- clave de los usuarios:", DEMO_CLAVE)
    finally:
        db.close()


def preparar(engine=None, con_demo=False):
    engine = engine or admin_engine
    migrar(engine if engine is not admin_engine else None)
    if os.getenv("DB_APP_USER"):
        rol_aplicacion(engine, os.getenv("DB_APP_USER"), os.getenv("DB_APP_PASS"))
    catalogo(engine)
    if con_demo:
        demo()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Crea dos droguerías de ejemplo")
    args = parser.parse_args()
    preparar(con_demo=args.demo)
    print("Base de datos lista.")
