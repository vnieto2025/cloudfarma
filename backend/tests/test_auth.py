""" Ingreso, bloqueo, refresh rotativo y salida (F1-02 §3) """
from conftest import post, ingresar, empresa_de
from Utils.seguridad import COOKIE_REFRESH, problema_clave


def test_ingresa_y_recibe_permisos(client):
    data = ingresar(client, "admin@lasalud.demo")
    assert data["token"]
    assert client.cookies.get(COOKIE_REFRESH)
    yo = post(client, "/auth/yo", token=data["token"]).json()["data"]
    assert yo["empresa"]["nombre"] == "Droguería La Salud"
    assert yo["sedes"][0]["nombre"] == "Sede Centro"
    assert yo["permisos"]["config.usuarios"] == "directo"
    assert "ip" not in yo


def test_cajero_tiene_acciones_con_supervisor(client):
    permisos = ingresar(client, "cajero@lasalud.demo")["usuario"]["permisos"]
    assert permisos["caja.vender"] == "directo"
    assert permisos["caja.anular_venta"] == "con_supervisor"
    assert "ver.costos" not in permisos and "config.empresa" not in permisos


def test_contador_es_solo_lectura(client):
    empresa = empresa_de("contador@demo.co")[0]
    usuario = ingresar(client, "contador@demo.co", empresa_id=empresa)["usuario"]
    assert usuario["solo_lectura"] is True


def test_sin_header_accept_no_procesa(client):
    r = client.post("/auth/ingresar", json={"correo": "admin@lasalud.demo", "clave": "farmacia2026"})
    assert r.status_code == 406


def test_clave_mala_no_dice_si_el_correo_existe(client):
    mala = post(client, "/auth/ingresar", {"correo": "admin@lasalud.demo", "clave": "otra-clave-123"})
    inexistente = post(client, "/auth/ingresar", {"correo": "nadie@nada.demo", "clave": "otra-clave-123"})
    assert mala.status_code == inexistente.status_code == 401
    assert mala.json()["message"] == inexistente.json()["message"] == "Correo o clave incorrectos."


def test_cinco_intentos_bloquean_quince_minutos(client):
    for _ in range(4):
        assert post(client, "/auth/ingresar", {"correo": "bodega@lasalud.demo", "clave": "equivocada-1"}).status_code == 401
    quinto = post(client, "/auth/ingresar", {"correo": "bodega@lasalud.demo", "clave": "equivocada-1"})
    assert "15 minutos" in quinto.json()["message"]
    # Ni con la clave correcta entra mientras dura el bloqueo
    correcta = post(client, "/auth/ingresar", {"correo": "bodega@lasalud.demo", "clave": "farmacia2026"})
    assert correcta.status_code == 401 and "Intenta de nuevo" in correcta.json()["message"]
    from sqlalchemy import text
    from Config.db import admin_engine
    with admin_engine.begin() as c:  # lo libera para las demás pruebas
        c.execute(text("UPDATE usuario SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE correo = 'bodega@lasalud.demo'"))


def test_correo_en_dos_empresas_pide_elegir(client):
    r = post(client, "/auth/ingresar", {"correo": "contador@demo.co", "clave": "farmacia2026"})
    opciones = r.json()["data"]["elegir_empresa"]
    assert sorted(o["nombre"] for o in opciones) == ["Droguería La Salud", "Droguería San Jorge"]
    elegida = next(o for o in opciones if o["nombre"] == "Droguería San Jorge")
    usuario = ingresar(client, "contador@demo.co", empresa_id=elegida["empresa_id"])["usuario"]
    assert usuario["empresa"]["nombre"] == "Droguería San Jorge"


def test_refresh_rota_y_el_reusado_cierra_la_sesion(client):
    token = ingresar(client, "regente@lasalud.demo")["token"]
    viejo = client.cookies.get(COOKIE_REFRESH)
    r = post(client, "/auth/refrescar")
    assert r.status_code == 200
    nuevo_token = r.json()["data"]["token"]
    assert client.cookies.get(COOKIE_REFRESH) != viejo

    # Alguien usa el refresh viejo: la sesión se cierra para todos
    client.cookies.set(COOKIE_REFRESH, viejo)
    assert post(client, "/auth/refrescar").status_code == 401
    assert post(client, "/auth/yo", token=nuevo_token).status_code == 401
    assert post(client, "/auth/yo", token=token).status_code == 401


def test_salir_invalida_el_token(client):
    token = ingresar(client, "admin@sanjorge.demo")["token"]
    assert post(client, "/auth/salir", token=token).status_code == 200
    assert post(client, "/auth/yo", token=token).status_code == 401


def test_token_falso(client):
    assert post(client, "/auth/yo", token="no-es-un-token").status_code == 401


def test_reglas_de_clave():
    assert problema_clave("corta")
    assert problema_clave("1234567890")
    assert problema_clave("aaaaaaaaaaaa")
    assert problema_clave("mi perro come arepas") is None
