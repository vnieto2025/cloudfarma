""" Bloque 5 (F1-04 §9 y §12): ajustes y mermas con supervisor, traslados entre sedes, conteos ciegos, kardex,
importación del inventario inicial y proceso nocturno """
import base64
import io
import uuid
from datetime import timedelta
import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local

HOY = fecha_local()


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def error(r, status=400):
    assert r.status_code == status, r.text
    return r.json().get("message") or r.json().get("detail", {}).get("mensaje")


def escribir(client, path, body, token, key=None, autorizacion=None):
    headers = {"accept": "application/json", "Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid.uuid4().hex}
    if autorizacion:
        headers["X-Autorizacion"] = autorizacion
    return client.post(path, json=body, headers=headers)


@pytest.fixture(scope="module")
def e():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    regente = token_de(client, "regente@lasalud.demo")
    categorias = {c["grupo"]: c["id"] for c in datos(post(client, "/catalogo/opciones", token=regente))["categorias"]}
    ficha = datos(post(client, "/producto/save", {
        "nombre": f"Ibuprofeno ops {uuid.uuid4().hex[-6:]}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta",
        "registro_invima": "INVIMA X", "principios": [{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}], "fraccionable": True,
        "unidad_minima": "tableta", "presentaciones": [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True, "es_compra": True,
                                                       "generar_interno": True},
                                                      {"nombre": "Unidad", "factor": 1, "precio": 300}]}, token=regente))
    ubic = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    datos(escribir(client, "/inventario/carga_inicial", {"lineas": [
        {"producto_id": ficha["id"], "ubicacion_id": ubic["GEN"]["id"], "lote": "OP1", "vence_en": str(HOY + timedelta(days=300)), "cajas": 4,
         "costo": 10000, "costo_presentacion_id": ficha["presentaciones"][0]["id"]},
        {"producto_id": ficha["id"], "ubicacion_id": ubic["BOD"]["id"], "lote": "OP2", "vence_en": str(HOY + timedelta(days=400)), "cajas": 2},
    ]}, regente))
    lotes = {l["lote"]: l for l in datos(post(client, "/inventario/lotes", {"q": ficha["nombre"]}, token=regente))["lotes"]}
    return {"client": client, "regente": regente, "ficha": ficha, "ubic": ubic, "lotes": lotes}


def existencia(e, lote, ubicacion_id=None):
    filas = datos(post(e["client"], "/inventario/existencias", {"producto_id": e["ficha"]["id"]}, token=e["regente"]))["existencias"]
    return sum(f["unidades"] for f in filas if f["lote"] == lote and (ubicacion_id is None or f["ubicacion_id"] == ubicacion_id))


# ---------- Ajustes y mermas ----------

def test_ajustes_con_motivo_y_observacion(e):
    c, regente, ficha, ubic, op1 = e["client"], e["regente"], e["ficha"], e["ubic"], e["lotes"]["OP1"]
    base = {"motivo_codigo": "error_conteo", "lineas": [{"producto_id": ficha["id"], "lote_id": op1["lote_id"], "ubicacion_id": ubic["GEN"]["id"],
                                                          "sentido": "-", "sueltas": 7}]}
    datos(escribir(c, "/inventario/ajuste", base, regente))
    assert existencia(e, "OP1") == 193
    positivo = {"motivo_codigo": "encontrado", "lineas": [{**base["lineas"][0], "sentido": "+", "sueltas": 2}]}
    datos(escribir(c, "/inventario/ajuste", positivo, regente))
    assert existencia(e, "OP1") == 195
    assert "no aplica" in error(escribir(c, "/inventario/ajuste", {**base, "motivo_codigo": "encontrado"}, regente))
    assert "más que" not in error(escribir(c, "/inventario/ajuste", {**base, "lineas": [{**base["lineas"][0], "sueltas": 9999}]}, regente), 409)
    # Merma: la observación es obligatoria con "robo"; registra el costo perdido
    merma = {"motivo_codigo": "robo", "lineas": [{**base["lineas"][0], "sueltas": 5}]}
    assert "observación es obligatoria" in error(escribir(c, "/inventario/merma", merma, regente))
    resultado = datos(escribir(c, "/inventario/merma", {**merma, "observacion": "Faltante en vitrina"}, regente))
    assert resultado["costo_perdido"] == 1000  # 5 tabletas × $200
    assert existencia(e, "OP1") == 190


def test_bodega_ajusta_con_supervisor(e):
    c, ficha, ubic, op1 = e["client"], e["ficha"], e["ubic"], e["lotes"]["OP1"]
    bodega = token_de(c, "bodega@lasalud.demo")
    cuerpo = {"motivo_codigo": "averiado", "lineas": [{"producto_id": ficha["id"], "lote_id": op1["lote_id"], "ubicacion_id": ubic["GEN"]["id"],
                                                         "cantidad": 1, "presentacion_id": ficha["presentaciones"][0]["id"]}]}
    r = escribir(c, "/inventario/merma", cuerpo, bodega)
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "REQUIERE_SUPERVISOR" and r.json()["detail"]["permiso"] == "inventario.merma"
    autorizacion = datos(post(c, "/autorizacion/crear", {"permiso": "inventario.merma", "entidad": "merma", "motivo": "Caja golpeada",
                                                         "correo": "regente@lasalud.demo", "clave": "farmacia2026"}, token=bodega))["autorizacion"]
    antes = existencia(e, "OP1")
    resultado = datos(escribir(c, "/inventario/merma", cuerpo, bodega, autorizacion=autorizacion))
    assert existencia(e, "OP1") == antes - 50
    assert "costo_perdido" not in resultado  # bodega no ve costos
    # La autorización ya se usó
    assert escribir(c, "/inventario/merma", cuerpo, bodega, autorizacion=autorizacion).status_code == 403
    auditoria = datos(post(c, "/auditoria/list", {"accion": "inventario.merma.crear"}, token=token_de(c, "admin@lasalud.demo")))["registros"]
    assert auditoria[0]["autorizacion_id"]


def test_ajuste_no_se_modifica():
    with admin_engine.connect() as conexion:
        with pytest.raises(Exception):
            conexion.execute(text("UPDATE ajuste SET observacion = 'x' WHERE tipo = 'merma'"))


# ---------- Traslados ----------

def test_traslado_interno_y_entre_sedes(e):
    c, regente, admin = e["client"], e["regente"], token_de(e["client"], "admin@lasalud.demo")
    ficha, ubic, op2 = e["ficha"], e["ubic"], e["lotes"]["OP2"]
    # Interno: inmediato
    datos(escribir(c, "/inventario/traslado", {"origen_id": ubic["BOD"]["id"], "destino_id": ubic["GEN"]["id"],
                                               "lineas": [{"lote_id": op2["lote_id"], "cajas": 1}]}, regente))
    assert existencia(e, "OP2", ubic["GEN"]["id"]) == 50
    # Otra sede con su gente
    sede = datos(post(c, "/sede/save", {"nombre": f"Sede Norte {uuid.uuid4().hex[-4:]}"}, token=admin))
    usuarios = {u["correo"]: u for u in datos(post(c, "/usuario/list", token=admin))}
    regente_u = usuarios["regente@lasalud.demo"]
    datos(post(c, "/usuario/update", {"usuario_id": regente_u["id"], "nombre": regente_u["nombre"], "rol_ids": [r["id"] for r in regente_u["roles"]],
                                      "sede_ids": [s["id"] for s in regente_u["sedes"]] + [sede["id"]]}, token=admin))
    regente = token_de(c, "regente@lasalud.demo")
    destino = next(u for u in datos(post(c, "/ubicacion/list", {"sede_id": sede["id"]}, token=regente))["ubicaciones"] if u["codigo"].endswith("-GEN"))
    envio = datos(escribir(c, "/inventario/traslado", {"origen_id": ubic["BOD"]["id"], "destino_id": destino["id"],
                                                       "lineas": [{"lote_id": op2["lote_id"], "cajas": 1}]}, regente))
    assert envio["estado"] == "en_transito"
    # En tránsito no es vendible en ninguna sede
    assert existencia(e, "OP2", ubic["BOD"]["id"]) == 0
    assert "solo hay" in error(post(c, "/inventario/simular_salida", {"producto_id": ficha["id"], "sede_id": sede["id"], "cantidad": 1},
                                    token=regente), 409)
    pendientes = [t for t in datos(post(c, "/inventario/traslados", token=regente)) if t["id"] == envio["traslado_id"]]
    assert pendientes[0]["puedo_recibir"] and pendientes[0]["lineas"][0]["unidades"] == 50
    datos(escribir(c, "/inventario/traslado_recibir", {"traslado_id": envio["traslado_id"]}, regente))
    llegada = [f for f in datos(post(c, "/inventario/existencias", {"producto_id": ficha["id"]}, token=regente))["existencias"] if f["sede_id"] == sede["id"]]
    assert [(f["lote"], f["vence_en"], f["unidades"]) for f in llegada] == [("OP2", op2["vence_en"], 50)]
    # El costo viajó con la mercancía: la sede nueva tiene costo promedio
    from Utils.inventario import ServicioInventario
    from Config.db import SessionLocal
    from Utils.contexto import fijar_empresa
    from conftest import empresa_de
    db = SessionLocal()
    try:
        fijar_empresa(db, empresa_de("admin@lasalud.demo")[0])
        assert ServicioInventario(db, {"empresa_id": empresa_de("admin@lasalud.demo")[0], "usuario_id": None}).costo(ficha["id"], sede["id"]) == 200000
    finally:
        db.close()
    # Otro envío que se anula: vuelve al origen
    otro = datos(escribir(c, "/inventario/traslado", {"origen_id": ubic["GEN"]["id"], "destino_id": destino["id"],
                                                      "lineas": [{"lote_id": op2["lote_id"], "sueltas": 10}]}, regente))
    assert existencia(e, "OP2", ubic["GEN"]["id"]) == 40
    datos(escribir(c, "/inventario/traslado_anular", {"traslado_id": otro["traslado_id"], "motivo": "Se equivocaron de sede"}, regente))
    assert existencia(e, "OP2", ubic["GEN"]["id"]) == 50
    assert "tránsito" in error(escribir(c, "/inventario/traslado_recibir", {"traslado_id": otro["traslado_id"]}, regente))


# ---------- Conteos ----------

def test_conteo_ciego_con_cierre_por_diferencias(e):
    c, ficha, ubic = e["client"], e["ficha"], e["ubic"]
    regente = e["regente"]
    nevera = datos(post(c, "/ubicacion/save", {"nombre": f"Estante conteo {uuid.uuid4().hex[-4:]}", "codigo": f"CEN-CT{uuid.uuid4().hex[-4:]}".upper()},
                        token=regente))
    datos(escribir(c, "/inventario/carga_inicial", {"lineas": [
        {"producto_id": ficha["id"], "ubicacion_id": nevera["id"], "lote": "CT1", "vence_en": str(HOY + timedelta(days=200)), "cajas": 2, "sueltas": 3},
        {"producto_id": ficha["id"], "ubicacion_id": nevera["id"], "lote": "CT2", "vence_en": str(HOY + timedelta(days=250)), "sueltas": 20},
    ]}, regente))
    bodega = token_de(c, "bodega@lasalud.demo")
    conteo = datos(post(c, "/conteo/abrir", {"ubicacion_id": nevera["id"]}, token=bodega))["conteo_id"]
    lote_ct1 = next(l for l in datos(post(c, "/inventario/lotes", {"q": "CT1"}, token=regente))["lotes"] if l["lote"] == "CT1")
    datos(post(c, "/conteo/linea", {"conteo_id": conteo, "producto_id": ficha["id"], "lote_id": lote_ct1["lote_id"], "cajas": 2, "sueltas": 1},
               token=bodega))
    # Encontró un lote que el sistema no tenía ahí
    datos(post(c, "/conteo/linea", {"conteo_id": conteo, "producto_id": ficha["id"], "lote": "CT9", "vence_en": str(HOY + timedelta(days=500)),
                                    "sueltas": 4}, token=bodega))
    # Ciego: el contador no recibe lo que dice el sistema
    vista = datos(post(c, "/conteo/get", {"conteo_id": conteo}, token=bodega))
    assert vista["ciego"] and all("sistema" not in l for l in vista["lineas"])
    assert {l["lote"] for l in vista["lineas"]} == {"CT1", "CT9"}
    # Cerrar exige supervisor para bodega
    r = escribir(c, "/conteo/cerrar", {"conteo_id": conteo}, bodega)
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "REQUIERE_SUPERVISOR"
    autorizacion = datos(post(c, "/autorizacion/crear", {"permiso": "inventario.cerrar_conteo", "entidad": "conteo", "entidad_id": conteo,
                                                         "motivo": "Conteo cíclico", "correo": "regente@lasalud.demo", "clave": "farmacia2026"},
                              token=bodega))["autorizacion"]
    cierre = datos(escribir(c, "/conteo/cerrar", {"conteo_id": conteo}, bodega, autorizacion=autorizacion))
    diferencias = {d["lote"]: d["diferencia"] for d in cierre["diferencias"]}
    # CT1: 103 en sistema, contó 101 → −2; CT2 no se contó → −20; CT9 apareció → +4
    assert diferencias == {"CT1": -2, "CT2": -20, "CT9": 4}
    contenido = {x["lote"]: x["unidades"] for x in datos(post(c, "/ubicacion/contenido", {"ubicacion_id": nevera["id"]}, token=regente))["contenido"]}
    assert contenido == {"CT1": 101, "CT9": 4}
    cerrado = datos(post(c, "/conteo/get", {"conteo_id": conteo}, token=bodega))
    assert cerrado["estado"] == "cerrado" and all("sistema" in l for l in cerrado["lineas"])
    assert next(u for u in datos(post(c, "/ubicacion/list", token=regente))["ubicaciones"] if u["id"] == nevera["id"])["ultimo_conteo"]


# ---------- Kardex ----------

def test_kardex_con_saldos_y_exportacion(e):
    c, regente, ficha = e["client"], e["regente"], e["ficha"]
    kardex = datos(post(c, "/inventario/kardex", {"producto_id": ficha["id"]}, token=regente))
    movimientos = kardex["movimientos"]
    assert movimientos[0]["tipo"] == "carga_inicial" and kardex["saldo_inicial"] == 0
    saldo = 0
    for m in movimientos:
        saldo += (m["entrada"] or 0) - (m["salida"] or 0)
        assert m["saldo"] == saldo
    assert kardex["saldo_final"] == saldo and "costo_unitario" in movimientos[0]
    manana = str(HOY + timedelta(days=1))
    vacio = datos(post(c, "/inventario/kardex", {"producto_id": ficha["id"], "desde": manana}, token=regente))
    assert vacio["movimientos"] == [] and vacio["saldo_inicial"] == saldo
    bodega = token_de(c, "bodega@lasalud.demo")
    assert "costo_unitario" not in datos(post(c, "/inventario/kardex", {"producto_id": ficha["id"]}, token=bodega))["movimientos"][0]
    r = post(c, "/inventario/kardex_exportar", {"producto_id": ficha["id"]}, token=regente)
    assert r.status_code == 200 and "kardex-ibuprofeno-ops" in r.headers["content-disposition"]
    hoja = load_workbook(io.BytesIO(r.content)).active
    assert hoja["C2"].value == "Saldo inicial" and hoja.max_row == len(movimientos) + 2


# ---------- Importación del inventario inicial ----------

def test_importar_inventario_inicial(e):
    c, regente, ficha = e["client"], e["regente"], e["ficha"]
    codigo = next(cod["codigo"] for p in ficha["presentaciones"] for cod in p["codigos"])
    libro = Workbook()
    hoja = libro.active
    hoja.append(["EAN", "Producto", "Lote", "Vencimiento", "Ubicación", "Cantidad", "Costo"])
    hoja.append([codigo, "", "IMP1", "05/2028", "CEN-GEN", "2 cajas + 37 u", "9500"])
    hoja.append(["", ficha["nombre"], "IMP2", "2027-12-31", "CEN-BOD", "120", ""])
    hoja.append(["", ficha["nombre"], "IMP3", str(HOY - timedelta(days=5)), "CEN-GEN", "1 caja", ""])
    hoja.append(["", "No existe", "X", "2027-01-01", "CEN-GEN", "3", ""])
    hoja.append(["", ficha["nombre"], "IMP4", "2027-01-01", "CEN-NOEXISTE", "3", ""])
    salida = io.BytesIO()
    libro.save(salida)
    cargado = datos(post(c, "/importacion_inventario/cargar", {"archivo": base64.b64encode(salida.getvalue()).decode(),
                                                                 "nombre_archivo": "inventario.xlsx"}, token=regente))
    assert set(cargado["mapeo"].values()) == {"codigo", "producto", "lote", "vence", "ubicacion", "cantidad", "costo"}
    validado = datos(post(c, "/importacion_inventario/validar", {"importacion_id": cargado["id"], "mapeo": cargado["mapeo"]}, token=regente))
    assert (validado["correctas"], validado["con_error"]) == (3, 2)
    vencido = next(v for v in validado["vista_previa"] if v["fila"] == 4)
    assert any("vencido" in a.lower() for a in vencido["advertencias"])
    datos(post(c, "/importacion_inventario/aplicar", {"importacion_id": cargado["id"]}, token=regente))
    assert existencia(e, "IMP1") == 137 and existencia(e, "IMP2") == 120
    # MM/AAAA se toma como el último día del mes
    imp1 = next(x for x in datos(post(c, "/inventario/existencias", {"producto_id": ficha["id"]}, token=regente))["existencias"] if x["lote"] == "IMP1")
    assert imp1["vence_en"] == "2028-05-31"


# ---------- Proceso nocturno ----------

def test_proceso_nocturno_alerta_vencidos_una_vez_al_dia(e):
    from Utils.nocturno import ejecutar
    from conftest import empresa_de
    empresa = empresa_de("admin@lasalud.demo")[0]
    resultado = ejecutar()[empresa]
    assert resultado["descuadres"] == 0 and resultado["vencidos"] >= 1  # IMP3 quedó vencido en una ubicación vendible
    assert ejecutar()[empresa] == {"omitida": True}
    admin = token_de(e["client"], "admin@lasalud.demo")
    alertas = datos(post(e["client"], "/auditoria/list", {"accion": "inventario.alerta.vencidos"}, token=admin))["registros"]
    assert alertas and "por mover a cuarentena" in alertas[0]["motivo"]
