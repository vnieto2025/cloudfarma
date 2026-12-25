import os
import sqlalchemy
from dotenv import load_dotenv
from sqlalchemy import event, text
from sqlalchemy.orm import sessionmaker, declarative_base, Session

BASE = declarative_base()
load_dotenv()

host = os.getenv("DB_HOST", "localhost")
port = os.getenv("DB_PORT", "5432")
db_name = os.getenv("DB_NAME", "cloudfarma")


def make_engine(user, passwd, database=None):
    connect_url = sqlalchemy.engine.url.URL.create(
        "postgresql+psycopg",
        username=user,
        password=passwd,
        host=host,
        port=int(port),
        database=database or db_name,
    )
    # pool_pre_ping evita errores con conexiones que Postgres ya cerró.
    # Las fechas se guardan y se leen en UTC (F1-01 §1); cada sede las muestra en hora de Bogotá.
    return sqlalchemy.create_engine(
        connect_url,
        pool_pre_ping=True,
        connect_args={"options": "-c timezone=UTC"},
        # Un error de SQL no lleva los valores (pueden ser datos de pacientes) a los registros del servidor
        hide_parameters=os.getenv("APP_ENV", "production") == "production",
    )


# Dueño de las tablas (cf_migraciones): corre Alembic y seed.py
admin_engine = make_engine(os.getenv("DB_USER"), os.getenv("DB_PASS"))

# La API usa cf_app: no es dueño de las tablas ni tiene BYPASSRLS, así que Row Level Security la limita (F1-01 §2).
APP_USER = os.getenv("DB_APP_USER")
engine = make_engine(APP_USER, os.getenv("DB_APP_PASS")) if APP_USER else admin_engine

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@event.listens_for(Session, "after_begin")
def fijar_contexto(session, transaction, connection):
    """ RN-PLA-01: cada transacción fija app.empresa_id y app.usuario_id (equivale a SET LOCAL).
        Sin empresa fijada, las tablas con RLS no devuelven nada: el error se ve en las pruebas. """
    empresa_id = session.info.get("empresa_id")
    usuario_id = session.info.get("usuario_id")
    if empresa_id:
        connection.execute(text("SELECT set_config('app.empresa_id', :v, true)"), {"v": str(empresa_id)})
    if usuario_id:
        connection.execute(text("SELECT set_config('app.usuario_id', :v, true)"), {"v": str(usuario_id)})


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
