""" Fase 3, bloque 6 (F3-01): promociones básicas y liquidación por vencimiento (12-promociones, RN-PRM-01 a 06, RN-LOT-04).
    El motor es el mismo en la caja y en el servidor: las propiedades (Hypothesis) lo comparan con la copia de JavaScript """
import json
import shutil
import subprocess
import uuid
from datetime import timedelta
from pathlib import Path
import pytest
from hypothesis import given, settings, HealthCheck, strategies as st
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils.precios import calcular_linea
from Utils import promociones as motor
from test_caja import caja, datos, error, codigo, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)
from test_sin_conexion import sin_conexion

HOY = fecha_local()
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
MOMENTO = {"fecha": HOY.isoformat(), "dia": HOY.isoweekday(), "hora": "10:00"}


def promo(**extra):
    return {"id": str(uuid.uuid4()), "nombre": "Promo", "tipo": "descuento", "porcentaje": 10, "productos": [], "laboratorios": [],
            "categorias": [], "poblaciones": [], "sedes": [], "dias": [], "acumulable": False, "prioridad": 0, "incluye_controlados": False, **extra}


def linea(**extra):
    return {"producto_id": "p1", "presentacion_id": "x1", "laboratorio_id": "l1", "categoria_id": "c1", "poblacion": "adulto", "controlado": False,
            "sede_id": "s1", "cantidad": 10, "unidades": 10, "bruto": 10000, "lotes": [{"unidades": 10, "dias": 200}], **extra}


# ---------- Motor (reglas puras) ----------

def test_gana_la_mejor_para_el_cliente_y_las_acumulables_se_suman():
    diez, veinte = promo(nombre="Diez", porcentaje=10), promo(nombre="Veinte", porcentaje=20)
    r = motor.aplicar(linea(), [diez, veinte], MOMENTO)
    assert r["descuento"] == 2000 and r["nombre"] == "Veinte" and len(r["aplicadas"]) == 1
    # Precio especial por unidad de la presentación: 10 × 850 = 8.500 → descuenta 1.500, menos que el 20 %
    precio = promo(nombre="Precio", tipo="precio", precio=850, presentacion_id="x1")
    assert motor.aplicar(linea(), [diez, precio], MOMENTO)["nombre"] == "Precio"
    assert motor.aplicar(linea(), [diez, veinte, precio], MOMENTO)["descuento"] == 2000
    # La acumulable va encima de la mejor; nunca más que el bruto
    extra = promo(nombre="Extra", porcentaje=5, acumulable=True)
    r = motor.aplicar(linea(), [diez, veinte, extra], MOMENTO)
    assert r["descuento"] == 2500 and [a["nombre"] for a in r["aplicadas"]] == ["Veinte", "Extra"]
    assert motor.aplicar(linea(), [promo(porcentaje=100), promo(porcentaje=50, acumulable=True)], MOMENTO)["descuento"] == 10000


def test_alcance_y_vigencia():
    assert not motor.aplicar(linea(), [promo(laboratorios=["otro"])], MOMENTO)["descuento"]
    assert motor.aplicar(linea(), [promo(laboratorios=["l1"], poblaciones=["adulto"])], MOMENTO)["descuento"] == 1000
    assert not motor.aplicar(linea(), [promo(laboratorios=["l1"], categorias=["otra"])], MOMENTO)["descuento"]  # se cumplen todas
    assert not motor.aplicar(linea(), [promo(sedes=["s2"])], MOMENTO)["descuento"]
    manana = (HOY + timedelta(days=1)).isoformat()
    assert not motor.aplicar(linea(), [promo(desde=manana)], MOMENTO)["descuento"]
    assert not motor.aplicar(linea(), [promo(hasta=(HOY - timedelta(days=1)).isoformat())], MOMENTO)["descuento"]
    assert not motor.aplicar(linea(), [promo(dias=[d for d in range(1, 8) if d != HOY.isoweekday()])], MOMENTO)["descuento"]
    assert motor.aplicar(linea(), [promo(hora_desde="09:00", hora_hasta="10:01")], MOMENTO)["descuento"]
    assert not motor.aplicar(linea(), [promo(hora_desde="09:00", hora_hasta="10:00")], MOMENTO)["descuento"]  # la hora final no entra


def test_controlados_sin_promocion_salvo_que_se_marque():
    controlado = linea(controlado=True)
    assert not motor.aplicar(controlado, [promo(porcentaje=50)], MOMENTO)["descuento"]
    assert motor.aplicar(controlado, [promo(porcentaje=50, incluye_controlados=True)], MOMENTO)["descuento"] == 5000


def test_liquidacion_solo_en_el_lote_que_vence():
    liquidar = promo(tipo="liquidacion", porcentaje=None, escalones=[{"dias": 90, "porcentaje": 10}, {"dias": 60, "porcentaje": 20},
                                                                    {"dias": 30, "porcentaje": 30}])
    assert motor.porcentaje_liquidacion(liquidar["escalones"], 12) == 30
    assert motor.porcentaje_liquidacion(liquidar["escalones"], 45) == 20
    assert motor.porcentaje_liquidacion(liquidar["escalones"], 91) == 0
    assert motor.porcentaje_liquidacion(liquidar["escalones"], None) == 0
    # 15 unidades: 10 del lote que vence en 20 días (−30 %) y 5 del que vence en un año (sin descuento)
    l = linea(cantidad=15, unidades=15, bruto=15000, lotes=[{"unidades": 10, "dias": 20}, {"unidades": 5, "dias": 365}])
    r = motor.aplicar(l, [liquidar], MOMENTO)
    assert r["descuento"] == 3000 and r["liquidacion"] == 3000
    # Todo del lote lejano: nada
    assert not motor.aplicar(linea(lotes=[{"unidades": 10, "dias": 365}]), [liquidar], MOMENTO)["descuento"]


# ---------- La caja y el servidor calculan lo mismo (Hypothesis contra la copia de JavaScript) ----------

IDS = ["a", "b", "c"]
FECHAS = [(HOY + timedelta(days=d)).isoformat() for d in (-3, 0, 2)]
HORAS = ["07:30", "10:00", "12:30", "18:00"]


@st.composite
def caso(draw):
    def subconjunto(valores):
        return draw(st.lists(st.sampled_from(valores), unique=True, max_size=2))

    promociones = []
    for i in range(draw(st.integers(0, 4))):
        tipo = draw(st.sampled_from(["descuento", "precio", "liquidacion"]))
        desde, hasta = draw(st.sampled_from([None] + FECHAS)), draw(st.sampled_from([None] + FECHAS))
        promociones.append({
            "id": f"{draw(st.sampled_from(IDS))}{i}", "nombre": f"P{i}", "tipo": tipo, "porcentaje": draw(st.integers(1, 100)),
            "precio": draw(st.integers(0, 6000)), "presentacion_id": draw(st.sampled_from(["x1", "x2"])),
            "escalones": draw(st.lists(st.fixed_dictionaries({"dias": st.integers(1, 120), "porcentaje": st.integers(1, 100)}), min_size=1, max_size=3)),
            "productos": subconjunto(["p1", "p2"]), "laboratorios": subconjunto(["l1", "l2", "None"]), "categorias": subconjunto(["c1", "c2"]),
            "poblaciones": subconjunto(["adulto", "pediatrico", "None"]), "sedes": subconjunto(["s1", "s2"]), "desde": desde, "hasta": hasta,
            "dias": draw(st.lists(st.integers(1, 7), unique=True, max_size=3)), "hora_desde": draw(st.sampled_from([None] + HORAS)),
            "hora_hasta": draw(st.sampled_from([None] + HORAS)), "acumulable": draw(st.booleans()), "prioridad": draw(st.integers(0, 2)),
            "incluye_controlados": draw(st.booleans()),
        })
    cantidad, factor = draw(st.integers(1, 20)), draw(st.sampled_from([1, 10]))
    precio = draw(st.integers(1, 60000))
    descuento = draw(st.sampled_from([None, {"tipo": "porcentaje", "valor": 5}, {"tipo": "porcentaje", "valor": 50}]))
    argumentos = [cantidad, factor, precio, [], "unidad", descuento, draw(st.sampled_from([0, 1900])), draw(st.booleans()), None]
    base = calcular_linea(*argumentos[:5])
    unidades = base["unidades"]
    lotes, resto = [], unidades
    while resto:
        u = draw(st.integers(1, resto))
        lotes.append({"unidades": u, "dias": draw(st.one_of(st.none(), st.integers(-5, 150)))})
        resto -= u
    l = {"producto_id": draw(st.sampled_from(["p1", "p2"])), "presentacion_id": draw(st.sampled_from(["x1", "x2"])),
         "laboratorio_id": draw(st.sampled_from(["l1", "l2", "None"])), "categoria_id": draw(st.sampled_from(["c1", "c2"])),
         "poblacion": draw(st.sampled_from(["adulto", "pediatrico", "None"])), "controlado": draw(st.booleans()),
         "sede_id": draw(st.sampled_from(["s1", "s2"])), "cantidad": cantidad, "unidades": unidades, "bruto": base["bruto"], "lotes": lotes}
    momento = {"fecha": draw(st.sampled_from(FECHAS)), "dia": draw(st.integers(1, 7)), "hora": draw(st.sampled_from(HORAS))}
    return {"linea": l, "promociones": promociones, "momento": momento, "argumentos": argumentos}


def en_python(c):
    promo_ = motor.aplicar(c["linea"], c["promociones"], c["momento"])
    a = c["argumentos"]
    return {"promo": promo_, "linea": calcular_linea(a[0], a[1], a[2], [tuple(o) for o in a[3]], a[4], a[5], a[6], a[7], a[8],
                                                     promocion=promo_["descuento"])}


@pytest.mark.skipif(not shutil.which("node"), reason="Sin Node.js no se puede correr la copia de la caja")
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.lists(caso(), min_size=1, max_size=25))
def test_caja_y_servidor_calculan_lo_mismo(casos):
    r = subprocess.run(["node", "tests/promociones.mjs"], cwd=FRONTEND, input=json.dumps(casos), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    en_caja = json.loads(r.stdout)
    for c, js in zip(casos, en_caja):
        py = en_python(c)
        assert js == json.loads(json.dumps(py)), c
        # Invariantes: nunca más que el bruto; los controlados sin promoción salvo que la promoción lo diga
        assert 0 <= py["promo"]["descuento"] <= c["linea"]["bruto"]
        if c["linea"]["controlado"] and not any(p["incluye_controlados"] for p in c["promociones"]):
            assert py["promo"]["descuento"] == 0


# ---------- En el servidor ----------

@pytest.fixture(scope="module")
def p(caja):
    """ Un producto con dos lotes (uno vence en 20 días) y otro controlado. Las promociones de estas pruebas solo alcanzan estos
        productos y se terminan al final: no cambian los precios de las demás pruebas """
    c = caja
    client, regente = c["client"], c["regente"]
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {x["grupo"]: x["id"] for x in opciones["categorias"]}
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    sufijo = uuid.uuid4().hex[:5]

    def producto(nombre, **extra):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {sufijo}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta", "registro_invima": "INVIMA PROMO",
            "laboratorio_nombre": f"Lab Promo {sufijo}", "principios": [{"nombre": nombre.split()[0], "valor": 5, "unidad": "mg"}],
            "presentaciones": [{"nombre": "Unidad", "factor": 1, "precio": 1000, "es_compra": True}], **extra}, token=regente))

    jarabe = producto("Jarabe promo", uso_cronico=True)
    control = producto("Fenobarbital promo", tipo_venta="controlado", categoria_id=categorias["etico"])
    carga = {"lineas": [
        {"producto_id": jarabe["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": f"PR-CERCA-{sufijo}", "vence_en": str(HOY + timedelta(days=20)),
         "cantidad": 10, "costo": 800},
        {"producto_id": jarabe["id"], "ubicacion_id": ubicaciones["BOD"]["id"], "lote": f"PR-LEJOS-{sufijo}", "vence_en": str(HOY + timedelta(days=365)),
         "cantidad": 50, "costo": 800}]}
    datos(post_idem(client, "/inventario/carga_inicial", carga, regente))
    if not datos(post(client, "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(client, "/turno/abrir", {"base": 0}, c["cajero"]))
    creadas = []
    yield {"jarabe": jarabe, "unidad": jarabe["presentaciones"][0]["id"], "control": control, "control_unidad": control["presentaciones"][0]["id"],
           "laboratorio_id": jarabe["laboratorio_id"], "creadas": creadas}
    for promocion_id in creadas:
        post_idem(client, "/promocion/estado", {"promocion_id": promocion_id, "accion": "terminar"}, regente)


def crear(c, p, token=None, autorizacion=None, **cuerpo):
    r = post_idem(c["client"], "/promocion/guardar", {"nombre": "Promo de prueba", "tipo": "descuento", **cuerpo}, token or c["regente"],
                  autorizacion=autorizacion)
    if r.status_code in (200, 201):
        p["creadas"].append(r.json()["data"]["promocion_id"])
    return r


def cotizar(c, lineas):
    return datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))


def test_dos_promociones_gana_la_mejor_y_la_venta_guarda_la_regla(caja, p):
    c = caja
    alcance = {"productos": [p["jarabe"]["id"]]}
    diez = datos(crear(c, p, nombre="Diez jarabe", porcentaje=10, alcance=alcance))["promocion_id"]
    lab = datos(crear(c, p, nombre="Laboratorio 25", porcentaje=25, alcance={"laboratorios": [p["laboratorio_id"]]}))["promocion_id"]
    # 2 unidades salen del lote lejano: sin liquidación. Gana el 25 % (500) sobre el 10 %; la promoción no pide supervisor por el umbral
    q = cotizar(c, [{"presentacion_id": p["unidad"], "cantidad": 2, "lote_id": None}])
    l = q["lineas"][0]
    assert l["promocion"]["promocion_id"] == lab and l["descuento"] == 500 and l["total"] == 1500 and q["promociones"] == 500
    assert q["requiere"] == []
    # La caja recibe las promociones con el catálogo (viajan sin conexión)
    cat = datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))
    assert {diez, lab} <= {x["id"] for x in cat["promociones"]}
    ficha = next(x for x in cat["productos"] if x["id"] == p["jarabe"]["id"])
    assert ficha["laboratorio_id"] == p["laboratorio_id"] and ficha["uso_cronico"] is True
    # Pausada no aplica
    datos(post_idem(c["client"], "/promocion/estado", {"promocion_id": lab, "accion": "pausar"}, c["regente"]))
    assert cotizar(c, [{"presentacion_id": p["unidad"], "cantidad": 2}])["lineas"][0]["promocion"]["promocion_id"] == diez
    datos(post_idem(c["client"], "/promocion/estado", {"promocion_id": lab, "accion": "activar"}, c["regente"]))

    m = c["metodos"]
    v = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": p["unidad"], "cantidad": 2}],
                                                             [{"metodo_pago_id": m["Efectivo"], "valor": 1500}], total_esperado=1500), c["cajero"]))
    with admin_engine.begin() as con:
        fila = con.execute(text("SELECT promocion_id, descuento_promocion, promociones, descuento, total FROM venta_linea WHERE venta_id = :v"),
                           {"v": v["venta_id"]}).first()
    assert str(fila[0]) == lab and fila[1] == 500 and fila[2][0]["nombre"] == "Laboratorio 25" and fila[3] == 500 and fila[4] == 1500
    # Los resultados de la promoción salen de las líneas vendidas
    lista = datos(post(c["client"], "/promocion/list", {"q": "Laboratorio 25"}, token=c["regente"]))["promociones"]
    assert next(x for x in lista if x["id"] == lab)["resultados"]["descuento"] >= 500
    for promocion_id in (diez, lab):
        datos(post_idem(c["client"], "/promocion/estado", {"promocion_id": promocion_id, "accion": "terminar"}, c["regente"]))
    # Terminada no se reactiva ni se edita
    assert error(post_idem(c["client"], "/promocion/estado", {"promocion_id": lab, "accion": "activar"}, c["regente"]), 409)
    assert error(crear(c, p, promocion_id=lab, nombre="Otra vez", porcentaje=5), 409)


def test_liquidacion_solo_al_lote_que_vence(caja, p):
    c = caja
    liquidar = datos(crear(c, p, nombre="Liquidación jarabe", tipo="liquidacion", alcance={"productos": [p["jarabe"]["id"]]},
                           escalones=[{"dias": 90, "porcentaje": 10}, {"dias": 60, "porcentaje": 20}, {"dias": 30, "porcentaje": 30}]))["promocion_id"]
    existencias = datos(post(c["client"], "/inventario/existencias", {"producto_id": p["jarabe"]["id"]}, token=c["regente"]))["existencias"]
    cerca = sum(e["unidades"] for e in existencias if e["lote"].startswith("PR-CERCA"))
    assert cerca > 0
    # FEFO toma primero todo el lote que vence en 20 días (−30 %) y 5 más del lote lejano a precio normal
    q = cotizar(c, [{"presentacion_id": p["unidad"], "cantidad": cerca + 5}])
    l = q["lineas"][0]
    esperado = round(cerca * 1000 * 30 / 100)
    assert l["promocion"]["promocion_id"] == liquidar and l["promocion"]["liquidacion"] == esperado
    assert l["total"] == (cerca + 5) * 1000 - esperado
    # El lote cercano queda a 700 por unidad, bajo el costo (800): la liquidación no pide supervisor (RN-PRM-02)
    assert q["requiere"] == []
    # Dos líneas del mismo producto: la segunda ya no tiene unidades del lote cercano
    q = cotizar(c, [{"presentacion_id": p["unidad"], "cantidad": cerca}, {"presentacion_id": p["unidad"], "cantidad": 3}])
    assert q["lineas"][0]["promocion"]["descuento"] == esperado and q["lineas"][1]["promocion"]["descuento"] == 0
    # En Lotes: el lote cercano lleva el badge y el filtro "Con liquidación activa" lo encuentra; el lejano no
    lotes = datos(post(c["client"], "/inventario/lotes", {"filtro": "con_liquidacion", "q": p["jarabe"]["nombre"]}, token=c["regente"]))["lotes"]
    assert [x["lote"] for x in lotes] == [f"PR-CERCA-{p['jarabe']['nombre'].split()[-1]}".upper()]
    assert lotes[0]["liquidacion"]["porcentaje"] == 30
    panel = datos(post(c["client"], "/promocion/liquidacion", token=c["regente"]))
    assert any(r["id"] == liquidar for r in panel["reglas"]) and {"recuperado", "mermas_vencimiento", "devuelto_proveedores"} <= set(panel["mes"])
    datos(post_idem(c["client"], "/promocion/estado", {"promocion_id": liquidar, "accion": "terminar"}, c["regente"]))


def test_controlado_no_recibe_promocion(caja, p):
    c = caja
    datos(crear(c, p, nombre="Todo controlado", porcentaje=30, alcance={"productos": [p["control"]["id"]]}))
    l = cotizar(c, [{"presentacion_id": p["control_unidad"], "cantidad": 1}])["lineas"][0]
    assert l["promocion"]["descuento"] == 0 and l["total"] == 1000
    # Marcada para controlados, sí (RN-PRM-03 es el valor por defecto)
    datos(crear(c, p, nombre="Controlado marcado", porcentaje=10, incluye_controlados=True, alcance={"productos": [p["control"]["id"]]}))
    assert cotizar(c, [{"presentacion_id": p["control_unidad"], "cantidad": 1}])["lineas"][0]["promocion"]["descuento"] == 100
    for promocion_id in p["creadas"][-2:]:
        datos(post_idem(c["client"], "/promocion/estado", {"promocion_id": promocion_id, "accion": "terminar"}, c["regente"]))


def test_regla_bajo_el_costo_pide_autorizacion(caja, p):
    c = caja
    client = c["client"]
    admin = c["admin"]
    roles = {r["plantilla"] or r["nombre"].lower(): r for r in datos(post(client, "/rol/list", token=admin))["roles"]}
    cajero = roles.get("cajero")
    originales = dict(cajero["permisos"])
    permisos = {**originales, "promociones.ver": "directo", "promociones.editar": "directo", "promociones.bajo_costo": "con_supervisor"}
    datos(post(client, "/rol/update_permisos", {"rol_id": cajero["id"], "permisos": permisos}, token=admin))
    try:
        token = token_de(client, "cajero@lasalud.demo")
        cuerpo = {"nombre": "Muy barata", "porcentaje": 30, "alcance": {"productos": [p["jarabe"]["id"]]}}
        # 1.000 − 30 % = 700, bajo el costo de 800: la revisión lo muestra
        revision = datos(post(client, "/promocion/revisar", {"tipo": "descuento", **cuerpo}, token=token))
        assert revision["total"] == 1 and revision["productos"][0]["con_promocion"] == 700 and revision["productos"][0]["costo"] == 800
        r = crear(c, p, token=token, **cuerpo)
        assert r.status_code == 403 and codigo(r) == "REQUIERE_SUPERVISOR"
        firma = autorizar(client, token, "promociones.bajo_costo", "promocion")
        creada = datos(crear(c, p, token=token, autorizacion=firma, **cuerpo))
        assert creada["bajo_costo"] == 1
        with admin_engine.begin() as con:
            fila = con.execute(text("SELECT bajo_costo_autorizado, autorizacion_id FROM promocion WHERE id = :i"), {"i": creada["promocion_id"]}).first()
        assert fila[0] is True and fila[1] is not None
        # Autorizada, la caja la aplica sin volver a pedir supervisor
        assert cotizar(c, [{"presentacion_id": p["unidad"], "cantidad": 2}])["requiere"] == []
        # Un 10 % deja 900: sobre el costo, se guarda sin autorización
        assert crear(c, p, token=token, nombre="Normal", porcentaje=10, alcance={"productos": [p["jarabe"]["id"]]}).status_code == 201
        # Con margen mínimo del 15 %, 900 < 800 × 1,15 = 920: ahora sí pide
        datos(post(client, "/empresa/guardar_parametro", {"clave": "promocion_margen_minimo_pct", "valor": {"valor": 15}}, token=admin))
        try:
            assert datos(post(client, "/promocion/revisar", {"tipo": "descuento", "nombre": "Normal", "porcentaje": 10,
                                                              "alcance": {"productos": [p["jarabe"]["id"]]}}, token=token))["total"] == 1
        finally:
            datos(post(client, "/empresa/guardar_parametro", {"clave": "promocion_margen_minimo_pct", "valor": {"valor": 0}}, token=admin))
    finally:
        datos(post(client, "/rol/update_permisos", {"rol_id": cajero["id"], "permisos": originales}, token=admin))
        for promocion_id in list(p["creadas"]):
            post_idem(client, "/promocion/estado", {"promocion_id": promocion_id, "accion": "terminar"}, c["regente"])


def test_sin_conexion_se_respeta_la_promocion_cobrada(caja, p):
    c = caja
    m = c["metodos"]
    # La caja cobró con una promoción de 20 % que ya no existe en el servidor (la terminaron mientras estaba sin conexión)
    cobrada = {"descuento": 400, "promocion_id": None, "nombre": "Promo vieja", "aplicadas": [{"id": str(uuid.uuid4()), "nombre": "Promo vieja",
                                                                                                "tipo": "descuento", "descuento": 400}]}
    lineas = [{"presentacion_id": p["unidad"], "cantidad": 2, "precio_offline": 1000, "promocion_offline": cobrada}]
    en_linea = post_idem(c["client"], "/venta/finalizar", venta(c, lineas, [{"metodo_pago_id": m["Efectivo"], "valor": 1600}], total_esperado=1600),
                         c["cajero"])
    assert en_linea.status_code == 409 and codigo(en_linea) == "precios_cambiaron"
    v = datos(post_idem(c["client"], "/venta/finalizar", sin_conexion(c, lineas, [{"metodo_pago_id": m["Efectivo"], "valor": 1600}], total_esperado=1600),
                        c["cajero"]))
    assert v["total"] == 1600
    with admin_engine.begin() as con:
        fila = con.execute(text("SELECT descuento_promocion, total FROM venta_linea WHERE venta_id = :v"), {"v": v["venta_id"]}).first()
    assert fila == (400, 1600)


def test_validaciones_y_permisos(caja, p):
    c = caja
    assert "escalones" in error(crear(c, p, tipo="liquidacion", escalones=[]))
    assert "menos días" in error(crear(c, p, tipo="liquidacion", escalones=[{"dias": 90, "porcentaje": 30}, {"dias": 30, "porcentaje": 10}])).lower()
    assert "menor que el precio normal" in error(crear(c, p, tipo="precio", presentacion_id=p["unidad"], precio=1000))
    assert "hora final" in error(crear(c, p, porcentaje=10, hora_desde="18:00", hora_hasta="08:00"))
    # El cajero y bodega no ven ni crean promociones (las aplica la caja sola)
    assert post(c["client"], "/promocion/list", token=c["cajero"]).status_code == 403
    bodega = token_de(c["client"], "bodega@lasalud.demo")
    assert post_idem(c["client"], "/promocion/guardar", {"nombre": "No", "tipo": "descuento", "porcentaje": 5}, bodega).status_code == 403
    # Una promoción no se borra: la base de datos lo impide
    promocion_id = datos(crear(c, p, nombre="No se borra", porcentaje=5, alcance={"productos": [p["jarabe"]["id"]]}))["promocion_id"]
    with admin_engine.connect() as con:
        with pytest.raises(Exception):
            con.execute(text("DELETE FROM promocion WHERE id = :i"), {"i": promocion_id})
