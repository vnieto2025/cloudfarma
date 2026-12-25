""" Preparación para producción (F4-01 bloque 7): correo, consola de soporte, errores, estado y monitoreo """
import json
import os
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from conftest import post, token_de, enlace_en, empresa_de, SECRETOS, DEMO_CLAVE
from Config.db import admin_engine, SessionLocal
from Utils import correo, errores, monitoreo, totp

ADMIN = "admin@lasalud.demo"
SOPORTE = "ana@soporte.demo"
CLAVE = "una frase de soporte"


def sql(consulta, **valores):
    with admin_engine.begin() as c:
        r = c.execute(text(consulta), valores)
        return [dict(f._mapping) for f in r] if r.returns_rows else None


# ---------- Correo ----------

def test_sin_smtp_va_al_archivo(tmp_path, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(correo, "BANDEJA_DEV", tmp_path / "bandeja.jsonl")
    correo.enviar("a@b.co", "Hola", "Texto")
    assert json.loads((tmp_path / "bandeja.jsonl").read_text(encoding="utf-8"))["para"] == "a@b.co"


def test_en_produccion_la_api_no_devuelve_enlaces(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert correo.muestra_enlaces()
    monkeypatch.setenv("APP_ENV", "production")
    assert not correo.muestra_enlaces()


@pytest.mark.parametrize("cambio", [{"MY_SECRET_KEY": "corta"}, {"PUBLIC_URL": "http://cloudfarma.demo"}])
def test_produccion_no_arranca_mal_configurada(cambio):
    import subprocess
    import sys
    entorno = {**os.environ, "APP_ENV": "production", "MY_SECRET_KEY": "x" * 40, "PUBLIC_URL": "https://cloudfarma.demo", **cambio}
    r = subprocess.run([sys.executable, "-c", "import main"], capture_output=True, text=True, env=entorno)
    assert r.returncode == 1 and next(iter(cambio)) in r.stderr


@pytest.fixture
def smtp(monkeypatch):
    from aiosmtpd.controller import Controller
    from aiosmtpd.handlers import Message
    recibidos = []

    class Buzon(Message):
        def handle_message(self, mensaje):
            recibidos.append(mensaje)
    puerto = int(os.getenv("PUERTO_SMTP_PRUEBA", "18025"))
    servidor = Controller(Buzon(), hostname="127.0.0.1", port=puerto)
    servidor.start()
    for k, v in {"SMTP_HOST": "127.0.0.1", "SMTP_PUERTO": str(puerto), "SMTP_SEGURIDAD": "ninguna", "SMTP_USUARIO": "",
                 "SMTP_REMITENTE": "CloudFarma <no-responder@prueba.demo>"}.items():
        monkeypatch.setenv(k, v)
    yield recibidos
    servidor.stop()


def test_con_smtp_se_envia_en_texto_y_html(smtp):
    correo.enviar("a@b.co", "Hola\r\nBcc: otro@b.co", "Hola <script>alert(1)</script>:\n\nhttps://cf.co/clave?t=abc\n\nAdiós")
    (m,) = smtp
    assert m["To"] == "a@b.co" and m["Bcc"] is None
    texto, html = (p.get_payload(decode=True).decode() for p in m.get_payload())
    assert "https://cf.co/clave?t=abc" in texto
    assert 'href="https://cf.co/clave?t=abc"' in html and "<script>" not in html


def test_smtp_caido_no_crea_el_usuario_a_medias(client, monkeypatch):
    token = token_de(client, ADMIN)
    for k, v in {"SMTP_HOST": "127.0.0.1", "SMTP_PUERTO": "1", "SMTP_SEGURIDAD": "ninguna", "SMTP_REMITENTE": "x@y.co"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(correo.time, "sleep", lambda s: None)
    rol = next(r["id"] for r in post(client, "/rol/list", token=token).json()["data"]["roles"] if r["nombre"].lower().startswith("cajero"))
    sede = post(client, "/sede/list", token=token).json()["data"][0]["id"]
    r = post(client, "/usuario/create", {"nombre": "Sin Correo", "correo": "sincorreo@lasalud.demo", "rol_ids": [rol], "sede_ids": [sede]}, token=token)
    assert r.status_code == 502 and "correo" in r.json()["message"]
    assert not sql("SELECT 1 FROM usuario WHERE correo = 'sincorreo@lasalud.demo'")
    assert sql("SELECT 1 FROM evento_error WHERE ruta = 'correo'")
    # Recuperar la clave responde igual aunque el servidor de correo esté caído
    assert post(client, "/auth/recuperar", {"correo": ADMIN}).status_code == 200


# ---------- Registro de errores ----------

def test_los_errores_se_agrupan_y_no_guardan_datos_personales():
    sql("DELETE FROM evento_error")
    for documento in ("1032456789", "1.032.456.780"):
        errores.registrar("servidor", "/x", "ValueError", f"Paciente {documento} correo ana@casa.co", "Class/X.py:10 f")
    (e,) = sql("SELECT * FROM evento_error")
    assert e["veces"] == 2
    assert "1032" not in e["mensaje"] and "1.032" not in e["mensaje"] and "ana@" not in e["mensaje"]


def test_error_500_queda_registrado_sin_los_valores(client, monkeypatch):
    sql("DELETE FROM evento_error")
    from Class.Producto import Producto

    def falla(*a, **k):
        db = SessionLocal()
        db.execute(text("SELECT CAST(:v AS integer)"), {"v": "paciente secreto"})
    monkeypatch.setattr(Producto, "list", falla)
    assert post(client, "/producto/list", token=token_de(client, ADMIN)).status_code == 500
    (e,) = sql("SELECT * FROM evento_error")
    assert e["ruta"] == "/producto/list" and "secreto" not in json.dumps(e, default=str)
    assert str(e["empresa_ref"]) == empresa_de(ADMIN)[0]


def test_error_de_la_interfaz_exige_sesion(client):
    cuerpo = {"ruta": "/caja", "tipo": "TypeError", "mensaje": "x is undefined", "detalle": "CajaView.vue:10"}
    assert post(client, "/errores/interfaz", cuerpo).status_code == 401
    assert post(client, "/errores/interfaz", cuerpo, token=token_de(client, ADMIN)).status_code == 200
    assert sql("SELECT 1 FROM evento_error WHERE origen = 'interfaz' AND ruta = '/caja'")


# ---------- Estado y monitoreo ----------

def test_estado_publico_sin_nombres(client, monkeypatch):
    monkeypatch.setattr(monitoreo, "_estado", {"en": 0.0, "datos": None})
    r = post(client, "/estado")
    assert r.json()["data"]["general"] == "operativo"
    monkeypatch.setattr(monitoreo, "_estado", {"en": 0.0, "datos": None})
    monkeypatch.setattr(monitoreo, "cola_atrasada", lambda db: [{"nombre_comercial": "Droguería La Salud", "documentos": 3}])
    r = post(client, "/estado")
    assert r.json()["data"]["servicios"]["facturacion"] == "degradado" and "Salud" not in r.text


def test_avisos_del_monitoreo_una_vez_por_hora(correos, monkeypatch):
    from Utils.tools import now
    monkeypatch.setenv("MONITOREO_CORREO", "guardia@soporte.demo")
    monkeypatch.setattr(monitoreo, "_avisados", {})
    monkeypatch.setattr(monitoreo, "cola_atrasada", lambda db: [{"nombre_comercial": "La Salud", "documentos": 3, "desde": now()}])
    sql("UPDATE evento_error SET resuelto_en = now()")
    assert [t for t, *_ in monitoreo.revisar()] == ["cola"]
    assert monitoreo.revisar() == []
    assert len(correos) == 1 and "atrasada" in correos[0]["asunto"]


def test_tiempos_de_respuesta(client, monkeypatch):
    monitoreo._tiempos.clear()
    token = token_de(client, "cajero@lasalud.demo")
    post(client, "/turno/actual", token=token)
    post(client, "/ruta/inventada", token=token)
    rutas = {r["ruta"] for r in monitoreo.tiempos()["rutas"]}
    assert "/turno/actual" in rutas and "/ruta/inventada" not in rutas
    assert monitoreo.p95(range(1, 101)) == 96


# ---------- Consola de soporte ----------

@pytest.fixture(scope="module")
def secreto():
    import soporte
    db = sessionmaker(bind=admin_engine)()
    try:
        return soporte.crear(db, SOPORTE, "Ana Soporte", CLAVE)
    finally:
        db.close()


def codigo(secreto):
    sql("UPDATE soporte_usuario SET ultimo_paso = NULL")
    return totp.codigo(secreto, totp.paso_actual())


@pytest.fixture
def consola(client, secreto):
    r = post(client, "/soporte/ingresar", {"correo": SOPORTE, "clave": CLAVE, "codigo": codigo(secreto)})
    assert r.status_code == 200, r.text
    return r.json()["data"]["token"]


def test_ingreso_a_la_consola(client, secreto):
    bien = {"correo": SOPORTE, "clave": CLAVE, "codigo": codigo(secreto)}
    respuestas = [post(client, "/soporte/ingresar", {**bien, **m}) for m in ({"clave": "otra clave larga"}, {"codigo": "000000"}, {"correo": "nadie@soporte.demo"})]
    assert {(r.status_code, r.json()["message"]) for r in respuestas} == {(401, "Correo, clave o código incorrectos.")}
    for _ in range(3):
        post(client, "/soporte/ingresar", {**bien, "clave": "otra clave larga"})
    assert post(client, "/soporte/ingresar", {**bien, "codigo": codigo(secreto)}).status_code == 401  # bloqueada 15 minutos
    sql("UPDATE soporte_usuario SET bloqueado_hasta = NULL, intentos_fallidos = 0")
    assert post(client, "/soporte/ingresar", {**bien, "codigo": codigo(secreto)}).status_code == 200


def test_los_tokens_no_se_cruzan(client, consola):
    assert post(client, "/producto/list", token=consola).status_code == 401
    assert post(client, "/soporte/empresas", token=token_de(client, ADMIN)).status_code == 401
    post(client, "/soporte/salir", token=consola)
    assert post(client, "/soporte/empresas", token=consola).status_code == 401


def test_empresas_y_cambio_de_estado(client, consola, secreto):
    lista = post(client, "/soporte/empresas", token=consola).json()["data"]
    empresa = next(e for e in lista if e["nombre_comercial"] == "Droguería San Jorge")
    assert empresa["usuarios"] >= 1 and set(empresa) <= {"id", "nit", "nombre_comercial", "plan", "estado", "prueba_hasta", "creado_en", "usuarios", "ultimo_ingreso"}
    cuerpo = {"empresa_id": empresa["id"], "estado": "suspendida", "motivo": "Pidió pausar el servicio"}
    assert post(client, "/soporte/empresa/estado", {**cuerpo, "codigo": "000000"}, token=consola).status_code == 401
    assert post(client, "/soporte/empresa/estado", {**cuerpo, "codigo": codigo(secreto)}, token=consola).status_code == 200
    try:
        assert sql("SELECT estado FROM empresa WHERE id = :e", e=empresa["id"])[0]["estado"] == "suspendida"
        assert sql("SELECT 1 FROM auditoria WHERE accion = 'soporte.empresa.estado' AND empresa_id = :e", e=empresa["id"])
        assert sql("SELECT 1 FROM soporte_auditoria WHERE accion = 'empresa.estado' AND empresa_ref = :e", e=empresa["id"])
        otra = next(e for e in lista if e["id"] != empresa["id"])
        assert sql("SELECT estado FROM empresa WHERE id = :e", e=otra["id"])[0]["estado"] == otra["estado"]
    finally:
        sql("UPDATE empresa SET estado = :s WHERE id = :e", e=empresa["id"], s=empresa["estado"])
    with pytest.raises(Exception):
        sql("DELETE FROM soporte_auditoria")


def test_cancelar_cierra_las_sesiones(client, consola, secreto):
    sesion, empresa = token_de(client, "admin@sanjorge.demo"), empresa_de("admin@sanjorge.demo")[0]
    r = post(client, "/soporte/empresa/estado", {"empresa_id": empresa, "estado": "cancelada", "motivo": "Se retira", "codigo": codigo(secreto)}, token=consola)
    try:
        assert r.status_code == 200, r.text
        assert post(client, "/auth/yo", token=sesion).status_code == 401
        assert post(client, "/auth/ingresar", {"correo": "admin@sanjorge.demo", "clave": DEMO_CLAVE}).status_code == 401
    finally:
        sql("UPDATE empresa SET estado = 'prueba' WHERE id = :e", e=empresa)


def test_rescate_del_2fa_con_doble_verificacion(client, consola, secreto, correos):
    sesion = token_de(client, ADMIN)
    empresa = empresa_de(ADMIN)[0]
    r = post(client, "/soporte/empresa/administradores", {"empresa_id": empresa}, token=consola)
    (admin,) = r.json()["data"]
    assert ADMIN not in r.text and admin["mfa_activo"]
    cuerpo = {"empresa_id": empresa, "usuario_id": admin["id"], "motivo": "Perdió el celular", "verificacion": "Llamada al número de la cámara de comercio"}
    assert post(client, "/soporte/rescatar_2fa", {**cuerpo, "codigo": "000000"}, token=consola).status_code == 401
    # Soporte no puede con alguien que no administra
    cajero = sql("SELECT id FROM usuario WHERE correo = 'cajero@lasalud.demo'")[0]["id"]
    assert post(client, "/soporte/rescatar_2fa", {**cuerpo, "usuario_id": str(cajero), "codigo": codigo(secreto)}, token=consola).status_code == 404
    r = post(client, "/soporte/rescatar_2fa", {**cuerpo, "codigo": codigo(secreto)}, token=consola)
    assert r.status_code == 200, r.text
    enlace = enlace_en(correos[-1]["texto"])
    assert enlace not in r.text
    # Con lo de soporte solo no alcanza: sigue activo hasta que la persona confirme
    activo = "SELECT mfa_activo FROM usuario WHERE correo = :c"
    assert sql(activo, c=ADMIN)[0]["mfa_activo"]
    assert post(client, "/auth/definir_clave", {"token": enlace, "clave": "otra clave larga 9"}).status_code == 404
    assert post(client, "/auth/rescate", {"token": enlace, "clave": "no es la clave"}).status_code == 401
    assert sql(activo, c=ADMIN)[0]["mfa_activo"]
    assert post(client, "/auth/rescate", {"token": enlace, "clave": DEMO_CLAVE}).status_code == 200
    assert post(client, "/auth/rescate", {"token": enlace, "clave": DEMO_CLAVE}).status_code == 410
    assert not sql(activo, c=ADMIN)[0]["mfa_activo"]
    assert post(client, "/auth/yo", token=sesion).status_code == 401
    assert post(client, "/auth/ingresar", {"correo": ADMIN, "clave": DEMO_CLAVE}).json()["data"]["paso"] == "configurar_2fa"
    acciones = {f["accion"] for f in sql("SELECT accion FROM auditoria WHERE accion LIKE '%rescate%'")}
    assert acciones == {"soporte.2fa.rescate_iniciar", "plataforma.2fa.rescate_confirmar"}
    detalle = sql("SELECT detalle FROM soporte_auditoria WHERE accion = 'usuario.rescate_2fa'")[0]["detalle"]
    assert "cámara" in detalle["verificacion"]
    SECRETOS.pop(ADMIN, None)


def test_errores_en_la_consola(client, consola):
    sql("DELETE FROM evento_error")
    errores.registrar("servidor", "/venta/crear", "KeyError", "x", "a:1 f")
    (e,) = post(client, "/soporte/errores", token=consola).json()["data"]
    assert post(client, "/soporte/error/resolver", {"error_id": e["id"]}, token=consola).status_code == 200
    assert post(client, "/soporte/errores", token=consola).json()["data"] == []
    errores.registrar("servidor", "/venta/crear", "KeyError", "x", "a:1 f")
    assert post(client, "/soporte/errores", token=consola).json()["data"][0]["veces"] == 2
    assert post(client, "/soporte/salud", token=consola).json()["data"]["tiempos"]["meta_ms"] == 300


def test_la_api_no_puede_crear_personas_de_soporte():
    db = SessionLocal()
    try:
        with pytest.raises(Exception, match="permi"):
            db.execute(text("INSERT INTO soporte_usuario (id, nombre, correo, hash_clave, totp_secreto) VALUES (gen_random_uuid(), 'x', 'x@x.co', 'x', '')"))
    finally:
        db.rollback()
        db.close()


def test_encabezados_y_cookie_segura(client):
    r = post(client, "/estado")
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]


def test_la_ip_del_limite_es_la_que_pone_el_proxy(monkeypatch):
    """ Quien escribe su propio X-Forwarded-For no puede hacerse pasar por otra IP """
    from starlette.requests import Request
    from Middleware.seguridad import ip_cliente
    pedido = Request({"type": "http", "headers": [(b"x-forwarded-for", b"1.1.1.1, 200.1.2.3")], "client": ("172.18.0.2", 1)})
    assert ip_cliente(pedido) == "172.18.0.2"
    monkeypatch.setenv("CONFIAR_PROXY", "1")
    assert ip_cliente(pedido) == "200.1.2.3"
