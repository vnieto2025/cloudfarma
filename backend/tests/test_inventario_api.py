""" Endpoints de inventario y ubicaciones: carga inicial, idempotencia, existencias, lotes, mover y árbol de ubicaciones """
import uuid
from datetime import timedelta
import pytest
from conftest import post, token_de
from Utils.tools import fecha_local

HOY = fecha_local()


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def error(r, status=400):
    assert r.status_code == status, r.text
    return r.json().get("message") or r.json().get("detail", {}).get("mensaje")


def clave():
    return {"headers": {"Idempotency-Key": uuid.uuid4().hex}}


def post_idem(client, path, body, token, key=None):
    headers = {"accept": "application/json", "Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid.uuid4().hex}
    return client.post(path, json=body, headers=headers)


@pytest.fixture(scope="module")
def entorno():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    regente = token_de(client, "regente@lasalud.demo")
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {c["grupo"]: c["id"] for c in opciones["categorias"]}
    nombre = f"Ibuprofeno API {uuid.uuid4().hex[:6]}"
    ficha = datos(post(client, "/producto/save", {
        "nombre": nombre, "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta", "registro_invima": "INVIMA X",
        "principios": [{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}], "fraccionable": True, "unidad_minima": "tableta",
        "presentaciones": [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True, "es_compra": True},
                           {"nombre": "Unidad", "factor": 1, "precio": 300}]}, token=regente))
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    return {"client": client, "token": regente, "ficha": ficha, "ubicaciones": ubicaciones,
            "caja": next(p for p in ficha["presentaciones"] if p["factor"] == 50)}


def test_carga_inicial_cajas_mas_sueltas_e_idempotencia(entorno):
    client, token, ficha = entorno["client"], entorno["token"], entorno["ficha"]
    cuerpo = {"lineas": [{"producto_id": ficha["id"], "ubicacion_id": entorno["ubicaciones"]["GEN"]["id"], "lote": "ib402",
                          "vence_en": str(HOY + timedelta(days=200)), "cajas": 8, "sueltas": 4, "costo": 9000,
                          "costo_presentacion_id": entorno["caja"]["id"]}]}
    # Sin clave de idempotencia no se acepta
    assert post(client, "/inventario/carga_inicial", cuerpo, token=token).status_code == 428
    key = uuid.uuid4().hex
    primera = datos(post_idem(client, "/inventario/carga_inicial", cuerpo, token, key))
    # Repetirla (doble clic, reintento por mala conexión) no duplica: devuelve la misma respuesta
    assert datos(post_idem(client, "/inventario/carga_inicial", cuerpo, token, key)) == primera
    assert "otros datos" in error(post_idem(client, "/inventario/carga_inicial", {**cuerpo, "observacion": "otra"}, token, key), 422)

    existencias = datos(post(client, "/inventario/existencias", {"producto_id": ficha["id"]}, token=token))
    assert [(e["lote"], e["cantidad"], e["caja_abierta"]) for e in existencias["existencias"]] == [("IB402", "8 cajas + 4 u", 4)]
    assert existencias["costo_promedio"] == 180  # $9.000 la caja de 50 = $180 la tableta


def test_simular_salida_no_escribe(entorno):
    client, token, ficha = entorno["client"], entorno["token"], entorno["ficha"]
    simulada = datos(post(client, "/inventario/simular_salida", {"producto_id": ficha["id"], "presentacion_id": entorno["caja"]["id"],
                                                                 "cantidad": 2}, token=token))
    assert simulada["unidades"] == 100 and simulada["asignaciones"][0]["lote"] == "IB402"
    assert datos(post(client, "/inventario/existencias", {"producto_id": ficha["id"]}, token=token))["existencias"][0]["unidades"] == 404


def test_lotes_semaforo_y_mover_a_cuarentena(entorno):
    client, token, ficha = entorno["client"], entorno["token"], entorno["ficha"]
    ubic = entorno["ubicaciones"]
    datos(post_idem(client, "/inventario/carga_inicial", {"lineas": [
        {"producto_id": ficha["id"], "ubicacion_id": ubic["GEN"]["id"], "lote": "V-API", "vence_en": str(HOY - timedelta(days=2)), "cantidad": 1,
         "presentacion_id": entorno["caja"]["id"]},
        {"producto_id": ficha["id"], "ubicacion_id": ubic["BOD"]["id"], "lote": "R-API", "vence_en": str(HOY + timedelta(days=12)), "sueltas": 18},
    ]}, token))
    lotes = datos(post(client, "/inventario/lotes", {"q": ficha["nombre"]}, token=token))
    estados = {l["lote"]: (l["estado"], l["dias"]) for l in lotes["lotes"]}
    assert estados["V-API"] == ("vencido", -2) and estados["R-API"] == ("rojo", 12)
    assert lotes["kpis"]["vencido"]["lotes"] >= 1
    vencido = next(l for l in lotes["lotes"] if l["lote"] == "V-API")
    datos(post_idem(client, "/inventario/mover", {"lote_id": vencido["lote_id"], "origen_id": vencido["ubicacion_id"],
                                                  "destino_id": ubic["CUA"]["id"]}, token))
    cuarentena = datos(post(client, "/inventario/lotes", {"filtro": "cuarentena", "q": ficha["nombre"]}, token=token))["lotes"]
    assert [(l["lote"], l["cantidad"]) for l in cuarentena] == [("V-API", "1 caja")]
    # Lo que está en cuarentena no se vende: la simulación no lo toma
    simulada = datos(post(client, "/inventario/simular_salida", {"producto_id": ficha["id"], "cantidad": 422}, token=token))
    assert {a["lote"] for a in simulada["asignaciones"]} == {"IB402", "R-API"}
    assert "solo hay" in error(post(client, "/inventario/simular_salida", {"producto_id": ficha["id"], "cantidad": 423}, token=token), 409)


def test_arbol_de_ubicaciones(entorno):
    client, token = entorno["client"], entorno["token"]
    exhibicion = datos(post(client, "/ubicacion/save", {"nombre": "Exhibición API", "codigo": "CEN-EXA", "prioridad_venta": 10}, token=token))
    vitrina = datos(post(client, "/ubicacion/save", {"nombre": "Vitrina A", "padre_id": exhibicion["id"]}, token=token))
    nivel = datos(post(client, "/ubicacion/save", {"nombre": "Vitrina A · nivel 2", "padre_id": vitrina["id"], "descripcion": "Antialérgicos"},
                       token=token))
    assert nivel["codigo"] == "CEN-EXA-VIT-02"
    arbol = {u["id"]: u for u in datos(post(client, "/ubicacion/list", token=token))["ubicaciones"]}
    assert (arbol[exhibicion["id"]]["nivel"], arbol[vitrina["id"]]["nivel"], arbol[nivel["id"]]["nivel"]) == (0, 1, 2)
    nevera = datos(post(client, "/ubicacion/save", {"nombre": "Nevera API", "condicion": "refrigerado", "temp_min": 2, "temp_max": 8}, token=token))
    assert arbol and nevera["codigo"].startswith("CEN-")
    cuarentena = datos(post(client, "/ubicacion/save", {"nombre": "Cuarentena API", "condicion": "cuarentena"}, token=token))
    assert next(u for u in datos(post(client, "/ubicacion/list", token=token))["ubicaciones"] if u["id"] == cuarentena["id"])["vendible"] is False
    # No se cargan existencias en una zona con ubicaciones adentro
    r = post_idem(client, "/inventario/carga_inicial", {"lineas": [{"producto_id": entorno["ficha"]["id"], "ubicacion_id": vitrina["id"],
                                                                    "lote": "X1", "vence_en": str(HOY + timedelta(days=90)), "sueltas": 1}]}, token)
    assert "ubicaciones adentro" in error(r)
    # Con existencias no se inactiva
    assert "existencias" in error(post(client, "/ubicacion/change_status", {"ubicacion_id": entorno["ubicaciones"]["GEN"]["id"], "activo": False},
                                       token=token))


def test_permisos_de_inventario(entorno):
    client = entorno["client"]
    cajero = token_de(client, "cajero@lasalud.demo")
    assert datos(post(client, "/inventario/lotes", token=cajero))["lotes"] is not None
    r = post_idem(client, "/inventario/carga_inicial", {"lineas": []}, cajero)
    assert r.status_code == 403
    assert post(client, "/ubicacion/save", {"nombre": "No"}, token=cajero).status_code == 403
    # El cajero no ve costos
    lotes = datos(post(client, "/inventario/lotes", token=cajero))["lotes"]
    assert lotes and "valor_costo" not in lotes[0]
