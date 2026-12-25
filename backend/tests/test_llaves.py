""" Llaves de acceso (F4-01 tarea 7.1): segundo paso, supervisor y terminales. El TOTP siempre queda de respaldo """
import pytest
from sqlalchemy import text
from conftest import post, ingresar, token_de, codigo_totp, DEMO_CLAVE
from llave_virtual import LlaveVirtual
from Config.db import admin_engine

ADMIN = "admin@lasalud.demo"


def sql(consulta, **valores):
    with admin_engine.begin() as c:
        r = c.execute(text(consulta), valores)
        return r.all() if r.returns_rows else None


@pytest.fixture(autouse=True)
def limpio():
    yield
    sql("DELETE FROM usuario_webauthn")
    sql("UPDATE usuario SET intentos_fallidos = 0, bloqueado_hasta = NULL")


def registrar(client, token, llave=None, nombre="Portátil"):
    llave = llave or LlaveVirtual()
    o = post(client, "/llave/opciones", {"clave": DEMO_CLAVE}, token=token)
    assert o.status_code == 200, o.text
    o = o.json()["data"]
    return llave, post(client, "/llave/registrar", {"reto_id": o["reto_id"], "nombre": nombre, "credencial": llave.registrar(o["opciones"])}, token=token)


def reto_de(client, correo=ADMIN):
    return post(client, "/auth/ingresar", {"correo": correo, "clave": DEMO_CLAVE}).json()["data"]


def test_registrar_entrar_perder_y_volver_con_el_codigo(client):
    token = token_de(client, ADMIN)
    assert reto_de(client)["llave"] is False
    llave, r = registrar(client, token)
    assert r.status_code == 201, r.text
    paso = reto_de(client)
    assert paso["paso"] == "2fa" and paso["llave"] is True
    o = post(client, "/auth/2fa/llave/opciones", {"reto": paso["reto"]}).json()["data"]
    firma = llave.firmar(o["opciones"])
    r = post(client, "/auth/2fa/llave", {"reto": paso["reto"], "reto_id": o["reto_id"], "credencial": firma})
    assert r.status_code == 200, r.text
    assert post(client, "/auth/yo", token=r.json()["data"]["token"]).status_code == 200
    # La misma firma no sirve dos veces
    assert post(client, "/auth/2fa/llave", {"reto": paso["reto"], "reto_id": o["reto_id"], "credencial": firma}).status_code == 401
    # Perdió la llave: el código sigue sirviendo y desde Mi cuenta la quita
    token = ingresar(client, ADMIN)["token"]
    guardada = post(client, "/llave/list", token=token).json()["data"][0]
    assert guardada["nombre"] == "Portátil" and guardada["ultimo_uso"]
    assert post(client, "/llave/quitar", {"llave_id": guardada["id"], "clave": "otra clave mala"}, token=token).status_code == 401
    assert post(client, "/llave/quitar", {"llave_id": guardada["id"], "clave": DEMO_CLAVE}, token=token).status_code == 200
    assert reto_de(client)["llave"] is False


@pytest.mark.parametrize("mala", [LlaveVirtual(origen="https://cloudfarrna.co"), LlaveVirtual(sitio="otro.co"), LlaveVirtual(verifica=False)],
                         ids=["origen falso", "otro sitio", "sin huella ni PIN"])
def test_registro_rechaza_llaves_no_validas(client, mala):
    _, r = registrar(client, token_de(client, ADMIN), mala)
    assert r.status_code == 401
    assert sql("SELECT count(*) FROM usuario_webauthn")[0][0] == 0


def test_llave_ajena_clonada_o_de_otro_reto(client):
    llave, _ = registrar(client, token_de(client, ADMIN))
    paso = reto_de(client)

    def intentar(quien):
        o = post(client, "/auth/2fa/llave/opciones", {"reto": paso["reto"]}).json()["data"]
        return post(client, "/auth/2fa/llave", {"reto": paso["reto"], "reto_id": o["reto_id"], "credencial": quien.firmar(o["opciones"])})
    assert intentar(LlaveVirtual()).status_code == 401
    assert intentar(llave).status_code == 200
    llave.contador = 0  # una copia de la llave lleva el contador atrasado
    assert intentar(llave).status_code == 401
    # El reto de otra persona no sirve
    post(client, "/auth/ingresar", {"correo": "admin@sanjorge.demo", "clave": DEMO_CLAVE})
    o = post(client, "/auth/2fa/llave/opciones", {"reto": paso["reto"]}).json()["data"]
    token_b = token_de(client, "admin@sanjorge.demo")
    r = post(client, "/llave/registrar", {"reto_id": o["reto_id"], "nombre": "Robada", "credencial": LlaveVirtual().registrar(o["opciones"])}, token=token_b)
    assert r.status_code == 401


def test_cinco_llaves_malas_bloquean(client):
    registrar(client, token_de(client, ADMIN))
    paso = reto_de(client)
    for _ in range(5):
        o = post(client, "/auth/2fa/llave/opciones", {"reto": paso["reto"]}).json()["data"]
        r = post(client, "/auth/2fa/llave", {"reto": paso["reto"], "reto_id": o["reto_id"], "credencial": LlaveVirtual().firmar(o["opciones"])})
    assert "Demasiados intentos" in r.json()["message"]


def test_sin_codigo_activo_no_hay_llave(client):
    r = post(client, "/llave/opciones", {"clave": DEMO_CLAVE}, token=token_de(client, "cajero@lasalud.demo"))
    assert r.status_code == 400 and "respaldo" in r.json()["message"]


def test_supervisor_autoriza_con_su_llave(client):
    llave, _ = registrar(client, token_de(client, ADMIN))
    cajero = token_de(client, "cajero@lasalud.demo")
    base = {"permiso": "caja.anular_venta", "entidad": None, "entidad_id": None, "motivo": "Cliente se arrepintió", "correo": ADMIN}
    o = post(client, "/autorizacion/llave", {"correo": ADMIN}, token=cajero).json()["data"]
    cuerpo = {**base, "reto_id": o["reto_id"], "credencial": llave.firmar(o["opciones"])}
    r = post(client, "/autorizacion/crear", cuerpo, token=cajero)
    assert r.status_code in (200, 201), r.text
    assert r.json()["data"]["autorizacion"]
    assert post(client, "/autorizacion/crear", cuerpo, token=cajero).status_code == 403
    # Sin llave ni clave no pasa, y quien no tiene llave recibe la misma respuesta que quien no existe
    assert post(client, "/autorizacion/crear", base, token=cajero).status_code >= 400
    a = post(client, "/autorizacion/llave", {"correo": "regente@lasalud.demo"}, token=cajero)
    b = post(client, "/autorizacion/llave", {"correo": "nadie@lasalud.demo"}, token=cajero)
    assert (a.status_code, a.json()["message"]) == (b.status_code, b.json()["message"])


def test_terminal_con_llave_del_equipo(client):
    token = token_de(client, ADMIN)
    creada = post(client, "/terminal/create", {"nombre": "PC con huella", "tipo": "pc", "caja_id": None}, token=token).json()["data"]
    equipo = LlaveVirtual()
    o = post(client, "/terminal/llave/opciones", {"codigo": creada["codigo"]}, token=token).json()["data"]
    assert o["opciones"]["authenticatorSelection"]["authenticatorAttachment"] == "platform"
    r = post(client, "/terminal/llave/emparejar", {"codigo": creada["codigo"], "reto_id": o["reto_id"], "credencial": equipo.registrar(o["opciones"])}, token=token)
    assert r.status_code == 200, r.text
    terminal = r.json()["data"]["terminal_id"]
    cajero = token_de(client, "cajero@lasalud.demo")
    assert not post(client, "/auth/yo", token=cajero).json()["data"]["terminal_verificada"]
    # Con llave no hay token que copiar
    assert post(client, "/terminal/verificar", {"terminal_id": terminal, "token": "x" * 43}, token=cajero).status_code == 403

    def verificar(quien):
        o = post(client, "/terminal/llave/reto", {"terminal_id": terminal}, token=cajero).json()["data"]
        return post(client, "/terminal/llave/verificar", {"terminal_id": terminal, "reto_id": o["reto_id"], "credencial": quien.firmar(o["opciones"])}, token=cajero)
    assert verificar(LlaveVirtual()).status_code == 401
    assert verificar(equipo).status_code == 200
    assert post(client, "/auth/yo", token=cajero).json()["data"]["terminal_verificada"]
    post(client, "/terminal/revocar", {"terminal_id": terminal, "motivo": "se vendió"}, token=token)
    assert post(client, "/terminal/llave/reto", {"terminal_id": terminal}, token=token_de(client, "cajero@lasalud.demo")).status_code == 403


def test_restablecer_o_quitar_el_2fa_borra_las_llaves(client):
    regente = "regente@lasalud.demo"
    from conftest import SECRETOS
    token = token_de(client, regente)
    SECRETOS[regente] = post(client, "/auth/2fa/preparar", token=token).json()["data"]["secreto"]
    assert post(client, "/auth/2fa/activar", {"codigo": codigo_totp(regente)}, token=token).status_code == 200
    registrar(client, token)
    assert post(client, "/auth/2fa/desactivar", {"clave": DEMO_CLAVE, "codigo": codigo_totp(regente)}, token=token).status_code == 200
    assert sql("SELECT count(*) FROM usuario_webauthn")[0][0] == 0
    SECRETOS.pop(regente)


def test_sobre_una_ip_lo_dice_claro(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "http://192.168.1.68:5174")
    r = post(client, "/llave/opciones", {"clave": DEMO_CLAVE}, token=token_de(client, ADMIN))
    assert r.status_code == 400 and "dominio" in r.json()["message"]
