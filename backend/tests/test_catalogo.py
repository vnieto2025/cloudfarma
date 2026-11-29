""" Catálogo (F1-03 §10): códigos, catálogo maestro, equivalencias, precios, fotos, inactivar sin borrar """
import base64
import io
import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from conftest import post, token_de
from Config.db import admin_engine, SessionLocal
from Utils import codigos
from Utils.contexto import fijar_empresa
from Utils.tools import nuevo_id


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def error(r, status=400):
    assert r.status_code == status, r.text
    return r.json().get("message") or r.json().get("detail", {}).get("mensaje")


def ean(cuerpo12: str) -> str:
    return cuerpo12 + str(codigos.digito_control(cuerpo12))


@pytest.fixture(scope="module")
def admin():
    from fastapi.testclient import TestClient
    from main import app
    return token_de(TestClient(app), "admin@lasalud.demo")


@pytest.fixture(scope="module")
def opciones(admin):
    from fastapi.testclient import TestClient
    from main import app
    o = datos(post(TestClient(app), "/catalogo/opciones", token=admin))
    return {"categorias": {c["grupo"]: c["id"] for c in o["categorias"]}, "impuestos": {i["nombre"]: i["id"] for i in o["impuestos"]},
            "listas": o["listas"]}


def medicamento(opciones, nombre, principios, forma="tableta", laboratorio="Lab. Sur", codigo=None, **extra):
    return {"nombre": nombre, "categoria_id": opciones["categorias"]["popular"], "laboratorio_nombre": laboratorio,
            "forma_farmaceutica": forma, "registro_invima": "INVIMA 2020M-000001", "impuesto_id": opciones["impuestos"]["Excluido"],
            "principios": principios,
            "presentaciones": [{"nombre": "Caja x10", "factor": 10, "precio": 6900, "codigos": [{"codigo": codigo}] if codigo else []}],
            **extra}


# ---------- Códigos ----------

def test_ean13_valido_e_invalido_incluido_digito_cero():
    con_cero = next(c for c in (ean(f"77020010{n:04d}") for n in range(100)) if c.endswith("0"))
    assert codigos.clasificar(con_cero) == ("ean13", None)
    assert codigos.clasificar(con_cero[:-1] + "1")[1]
    assert codigos.clasificar("96385074") == ("ean8", None)
    assert codigos.clasificar("036000291452") == ("upc", None)
    assert codigos.clasificar("ABC-123") == ("otro", None)
    assert codigos.clasificar(codigos.interno(7))[0] == "interno"


def test_gs1_con_lote_y_vencimiento(client, admin):
    gtin = "0" + ean("770200100005")
    r = datos(post(client, "/producto/analizar_gs1", {"cadena": f"]d201{gtin}10L2309\x1d17280500"}, token=admin))
    assert r["lote"] == "L2309" and r["vence"] == "2028-05-31" and r["ean13"] == gtin[1:]


def test_codigo_repetido_en_la_empresa_y_permitido_en_otra(client, admin, opciones):
    codigo = ean("770999000001")
    datos(post(client, "/producto/save", medicamento(opciones, "Loratadina 10 mg", [{"nombre": "Loratadina", "valor": 10, "unidad": "mg"}],
                                                      codigo=codigo), token=admin))
    otro = medicamento(opciones, "Loratadina genérica", [{"nombre": "Loratadina", "valor": 10, "unidad": "mg"}], codigo=codigo)
    assert "ya es de «Loratadina 10 mg" in error(post(client, "/producto/save", otro, token=admin))
    # Mal digitado: dígito de control equivocado
    otro["presentaciones"][0]["codigos"] = [{"codigo": codigo[:-1] + str((int(codigo[-1]) + 1) % 10)}]
    assert "dígito de control" in error(post(client, "/producto/save", otro, token=admin))
    # En otra droguería el mismo código sí se puede
    admin_b = token_de(client, "admin@sanjorge.demo")
    opciones_b = datos(post(client, "/catalogo/opciones", token=admin_b))
    otro_b = medicamento({"categorias": {c["grupo"]: c["id"] for c in opciones_b["categorias"]},
                          "impuestos": {i["nombre"]: i["id"] for i in opciones_b["impuestos"]}},
                         "Loratadina 10 mg", [{"nombre": "Loratadina", "valor": 10, "unidad": "mg"}], codigo=codigo)
    datos(post(client, "/producto/save", otro_b, token=admin_b))
    # Y cada una resuelve el código a su propio producto
    assert datos(post(client, "/producto/resolver_codigo", {"codigo": codigo}, token=admin))["origen"] == "propio"


def test_codigo_interno_consecutivo(client, admin, opciones):
    producto = {"nombre": "Algodón 25 g", "categoria_id": opciones["categorias"]["cuidado_personal"],
                "presentaciones": [{"nombre": "Unidad", "factor": 1, "precio": 2500, "generar_interno": True}]}
    a = datos(post(client, "/producto/save", producto, token=admin))
    b = datos(post(client, "/producto/save", {**producto, "nombre": "Gasa estéril"}, token=admin))
    ca, cb = a["presentaciones"][0]["codigos"][0], b["presentaciones"][0]["codigos"][0]
    assert ca["tipo"] == cb["tipo"] == "interno" and ca["codigo"].startswith("29")
    assert int(cb["codigo"][2:12]) == int(ca["codigo"][2:12]) + 1


# ---------- Reglas del producto ----------

def test_medicamento_exige_principio_forma_e_invima(client, admin, opciones):
    base = medicamento(opciones, "Ibuprofeno 400 mg", [{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}])
    assert "principio activo" in error(post(client, "/producto/save", {**base, "principios": []}, token=admin))
    assert "forma" in error(post(client, "/producto/save", {**base, "forma_farmaceutica": None}, token=admin))
    assert "INVIMA" in error(post(client, "/producto/save", {**base, "registro_invima": None}, token=admin))
    # Un producto de cuidado personal no lo necesita
    datos(post(client, "/producto/save", {"nombre": "Protector solar FPS 50", "categoria_id": opciones["categorias"]["cuidado_personal"],
                                          "presentaciones": [{"nombre": "Tubo 60 g", "factor": 1, "precio": 38500}]}, token=admin))


def test_fraccionable_con_caja_cerrada_y_minimos_en_unidades(client, admin, opciones):
    base = medicamento(opciones, "Ibuprofeno 400 mg tableta", [{"nombre": "Ibuprofeno", "valor": 400, "unidad": "mg"}],
                       fraccionable=True, unidad_minima="tableta", minimo=3, maximo=12)
    base["presentaciones"] = [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "es_compra": True},
                              {"nombre": "Blíster x10", "factor": 10, "precio": 2800}]
    assert "factor 1" in error(post(client, "/producto/save", base, token=admin))
    base["presentaciones"].append({"nombre": "Unidad", "factor": 1, "precio": 300})
    assert "cerrada" in error(post(client, "/producto/save", base, token=admin))
    base["presentaciones"][0]["cerrada"] = True
    ficha = datos(post(client, "/producto/save", base, token=admin))
    assert ficha["minimo_u"] == 150 and ficha["maximo_u"] == 600  # 3 y 12 cajas de 50
    cerrada = next(p for p in ficha["presentaciones"] if p["cerrada"])
    assert cerrada["nombre"] == "Caja x50"
    repetido = {**base, "presentaciones": base["presentaciones"] + [{"nombre": "Otra", "factor": 10}]}
    assert "mismo factor" in error(post(client, "/producto/save", repetido, token=admin))


def test_refrigerado_necesita_rango(client, admin, opciones):
    base = medicamento(opciones, "Insulina glargina 100 UI/mL", [{"nombre": "Insulina glargina", "valor": 100, "unidad": "UI/mL"}],
                       forma="solución inyectable", refrigerado=True)
    assert "rango" in error(post(client, "/producto/save", base, token=admin))
    ficha = datos(post(client, "/producto/save", {**base, "temp_min": "2", "temp_max": "8"}, token=admin))
    assert ficha["temp_min"] == 2 and ficha["temp_max"] == 8


# ---------- Precios ----------

def test_cambio_de_precio_deja_historial_y_bodega_no_cambia_precios(client, admin, opciones):
    ficha = datos(post(client, "/producto/save", medicamento(opciones, "Naproxeno 250 mg", [{"nombre": "Naproxeno", "valor": 250, "unidad": "mg"}]),
                       token=admin))
    presentacion = ficha["presentaciones"][0]
    datos(post(client, "/catalogo/precios", {"producto_id": ficha["id"], "precios": [
        {"presentacion_id": presentacion["id"], "precio": 7200, "listas": {opciones["listas"][0]["id"]: None}}]}, token=admin))
    historial = datos(post(client, "/catalogo/historial_precios", {"presentacion_id": presentacion["id"]}, token=admin))
    assert [(h["anterior"], h["nuevo"]) for h in historial][:2] == [(6900, 7200), (None, 6900)]
    # El historial no se puede modificar
    with admin_engine.connect() as c:
        with pytest.raises(DBAPIError):
            c.execute(text("UPDATE historial_precio SET precio_nuevo = 1"))
    bodega = token_de(client, "bodega@lasalud.demo")
    r = post(client, "/catalogo/precios", {"producto_id": ficha["id"], "precios": [{"presentacion_id": presentacion["id"], "precio": 1}]}, token=bodega)
    assert r.status_code == 403
    # Bodega crea productos (catalogo.editar) pero sin precio
    sin_precio = medicamento(opciones, "Omeprazol 20 mg", [{"nombre": "Omeprazol", "valor": 20, "unidad": "mg"}], forma="cápsula")
    assert error(post(client, "/producto/save", sin_precio, token=bodega), 403)
    sin_precio["presentaciones"][0]["precio"] = None
    datos(post(client, "/producto/save", sin_precio, token=bodega))


def test_cambio_masivo_con_vista_previa(client, admin, opciones):
    lab = datos(post(client, "/catalogo/guardar_laboratorio", {"nombre": "Lab. Masivo"}, token=admin))
    ficha = datos(post(client, "/producto/save", medicamento(opciones, "Cetirizina 10 mg", [{"nombre": "Cetirizina", "valor": 10, "unidad": "mg"}],
                                                             laboratorio="Lab. Masivo"), token=admin))
    cuerpo = {"porcentaje": "10", "laboratorio_id": lab["id"], "redondeo": 100}
    vista = datos(post(client, "/catalogo/cambio_masivo", cuerpo, token=admin))
    assert vista["total"] == 1 and vista["cambios"][0]["despues"] == 7600  # 6.900 + 10 % = 7.590 → 7.600
    assert datos(post(client, "/producto/get", {"producto_id": ficha["id"]}, token=admin))["presentaciones"][0]["precio"] == 6900
    datos(post(client, "/catalogo/cambio_masivo", {**cuerpo, "vista_previa": False}, token=admin))
    assert datos(post(client, "/producto/get", {"producto_id": ficha["id"]}, token=admin))["presentaciones"][0]["precio"] == 7600


# ---------- Equivalencias ----------

def test_equivalencias_por_firma_y_manuales(client, admin, opciones):
    def crear(nombre, principios, forma="tableta", lab="Lab. A"):
        return datos(post(client, "/producto/save", medicamento(opciones, nombre, principios, forma=forma, laboratorio=lab), token=admin))["id"]
    aceta = [{"nombre": "Acetaminofén", "valor": 500, "unidad": "mg"}]
    a = crear("Acetaminofén 500 mg Lab A", aceta)
    b = crear("Acetaminofén 500 mg Lab B", [{"nombre": "acetaminofen", "valor": "0.5", "unidad": "g"}], lab="Lab. B")
    c = crear("Acetaminofén 250 mg", [{"nombre": "Acetaminofén", "valor": 250, "unidad": "mg"}])
    d = crear("Acetaminofén jarabe", aceta, forma="jarabe")
    e = crear("Acetaminofén + cafeína", aceta + [{"nombre": "Cafeína", "valor": 65, "unidad": "mg"}])

    def equivalentes(producto):
        return {x["id"] for x in datos(post(client, "/producto/equivalentes", {"producto_id": producto}, token=admin))["equivalentes"]}
    assert equivalentes(a) == {b}
    assert not {c, d, e} & equivalentes(a)
    datos(post(client, "/producto/equivalencia_manual", {"producto_id": a, "equivalente_id": b, "accion": "excluir"}, token=admin))
    datos(post(client, "/producto/equivalencia_manual", {"producto_id": a, "equivalente_id": e, "accion": "agregar"}, token=admin))
    assert equivalentes(a) == {e}
    datos(post(client, "/producto/equivalencia_manual", {"producto_id": a, "equivalente_id": b, "accion": "quitar"}, token=admin))
    assert equivalentes(a) == {b, e}


# ---------- Catálogo maestro ----------

def test_crear_desde_el_catalogo_maestro_sin_tocar_el_maestro(client, admin, opciones):
    gtin = ean("770888000003")
    with admin_engine.begin() as c:
        c.execute(text("INSERT INTO producto_maestro (id, gtin, nombre, forma_farmaceutica, laboratorio, registro_invima, tipo_venta, "
                       "principios, fuente, verificado, actualizado_en) VALUES (:i, :g, 'Diclofenaco 50 mg', 'tableta', 'Lab. Maestro', "
                       "'INVIMA 2019M-0099', 'libre', '[{\"nombre\": \"Diclofenaco\", \"valor\": 50, \"unidad\": \"mg\"}]', 'curaduria', true, now())"),
                  {"i": nuevo_id(), "g": gtin})
    r = datos(post(client, "/producto/resolver_codigo", {"codigo": gtin}, token=admin))
    assert r["origen"] == "maestro" and r["maestro"]["nombre"] == "Diclofenaco 50 mg"
    m = r["maestro"]
    ficha = datos(post(client, "/producto/save", medicamento(opciones, m["nombre"], m["principios"], laboratorio=m["laboratorio"], codigo=gtin,
                                                             producto_maestro_id=m["id"]), token=admin))
    assert ficha["producto_maestro_id"] == m["id"]
    # La API no puede escribir en el maestro
    db = SessionLocal()
    try:
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE producto_maestro SET nombre = 'x'"))
    finally:
        db.rollback()
        db.close()
    assert datos(post(client, "/catalogo/maestro", {"q": "diclofen"}, token=admin))[0]["gtin"] == gtin


# ---------- Fotos, inactivar, búsqueda ----------

def png(ancho=600, alto=600):
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), "#2BB596").save(salida, "PNG")
    return base64.b64encode(salida.getvalue()).decode()


def test_fotos_con_miniaturas_y_maximo_cinco(client, admin, opciones):
    ficha = datos(post(client, "/producto/save", {"nombre": "Termómetro digital", "categoria_id": opciones["categorias"]["dispositivo"],
                                                  "presentaciones": [{"nombre": "Unidad", "factor": 1, "precio": 25000}]}, token=admin))
    fotos = [datos(post(client, "/catalogo/subir_foto", {"producto_id": ficha["id"], "archivo": png()}, token=admin)) for _ in range(5)]
    assert fotos[0]["principal"] and not fotos[1]["principal"]
    assert fotos[0]["miniatura_96"].endswith(".webp")
    assert client.get(f"/media/{fotos[0]['miniatura_96']}").status_code == 200
    assert "5 fotos" in error(post(client, "/catalogo/subir_foto", {"producto_id": ficha["id"], "archivo": png()}, token=admin))
    datos(post(client, "/catalogo/quitar_foto", {"foto_id": fotos[0]["id"]}, token=admin))
    ficha = datos(post(client, "/producto/get", {"producto_id": ficha["id"]}, token=admin))
    assert len(ficha["fotos"]) == 4 and ficha["fotos"][0]["principal"]
    assert "imagen" in error(post(client, "/catalogo/subir_foto", {"producto_id": ficha["id"], "archivo": base64.b64encode(b"hola" * 10).decode()},
                                  token=admin))


def test_inactivar_con_historia_y_borrar_imposible(client, admin, opciones):
    ficha = datos(post(client, "/producto/save", medicamento(opciones, "Cefalexina 500 mg", [{"nombre": "Cefalexina", "valor": 500, "unidad": "mg"}],
                                                             forma="cápsula", tipo_venta="formula"), token=admin))
    datos(post(client, "/producto/change_status", {"producto_id": ficha["id"], "activo": False, "motivo": "Ya no se trabaja"}, token=admin))
    lista = datos(post(client, "/producto/list", {"q": "Cefalexina"}, token=admin))
    assert lista["productos"] == []
    assert datos(post(client, "/producto/list", {"q": "Cefalexina", "estado": "inactivos"}, token=admin))["total"] == 1
    db = SessionLocal()
    try:
        fijar_empresa(db, ficha_empresa(admin))
        with pytest.raises(DBAPIError, match="inact"):
            db.execute(text("DELETE FROM producto WHERE id = :i"), {"i": ficha["id"]})
    finally:
        db.rollback()
        db.close()


def ficha_empresa(token):
    from Utils.seguridad import validar_acceso
    return validar_acceso(token)["empresa_id"]


def test_busqueda_por_principio_y_codigo_y_filtros(client, admin, opciones):
    codigo = ean("770777000004")
    datos(post(client, "/producto/save", medicamento(opciones, "Dolex Forte", [{"nombre": "Paracetamol", "valor": 500, "unidad": "mg"}],
                                                     codigo=codigo), token=admin))
    assert [p["nombre"] for p in datos(post(client, "/producto/list", {"q": "paracetamol"}, token=admin))["productos"]] == ["Dolex Forte"]
    assert [p["nombre"] for p in datos(post(client, "/producto/list", {"q": codigo}, token=admin))["productos"]] == ["Dolex Forte"]
    lista = datos(post(client, "/producto/list", {"filtro": "sin_foto"}, token=admin))
    assert lista["conteos"]["sin_foto"] == lista["total"] > 0
    assert "Termómetro digital" not in {p["nombre"] for p in lista["productos"]}
    # El cajero ve el catálogo pero no lo edita
    cajero = token_de(client, "cajero@lasalud.demo")
    assert datos(post(client, "/producto/list", {"q": "Dolex"}, token=cajero))["total"] == 1
    assert post(client, "/producto/save", {"nombre": "x" * 5, "presentaciones": []}, token=cajero).status_code == 403


def test_sincronizacion_trae_solo_lo_que_cambio(client, admin, opciones):
    inicial = datos(post(client, "/catalogo/sincronizacion", token=admin))
    assert inicial["productos"] and inicial["hasta"]
    marca = inicial["hasta"]
    # Sin cambios, la siguiente sincronización viene vacía
    assert datos(post(client, "/catalogo/sincronizacion", {"desde": marca}, token=admin))["productos"] == []
    ficha = datos(post(client, "/producto/save", medicamento(opciones, "Sincronizado 10 mg", [{"nombre": "Sincronina", "valor": 10, "unidad": "mg"}]),
                       token=admin))
    cambios = datos(post(client, "/catalogo/sincronizacion", {"desde": marca}, token=admin))
    assert [p["nombre"] for p in cambios["productos"]] == ["Sincronizado 10 mg"]
    assert cambios["productos"][0]["presentaciones"][0]["precio"] == 6900
    # Un cambio solo de precio también llega
    marca = cambios["hasta"]
    datos(post(client, "/catalogo/precios", {"producto_id": ficha["id"], "precios": [{"presentacion_id": ficha["presentaciones"][0]["id"], "precio": 7100}]},
               token=admin))
    cambio = datos(post(client, "/catalogo/sincronizacion", {"desde": marca}, token=admin))["productos"]
    assert [(p["nombre"], p["presentaciones"][0]["precio"]) for p in cambio] == [("Sincronizado 10 mg", 7100)]
    # Y llega solo lo de la propia empresa
    admin_b = token_de(client, "admin@sanjorge.demo")
    assert "Sincronizado 10 mg" not in {p["nombre"] for p in datos(post(client, "/catalogo/sincronizacion", token=admin_b))["productos"]}
