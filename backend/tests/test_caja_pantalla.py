""" Fase 2 · bloque 2: lo que la pantalla de caja pide al servidor (contexto y catálogo de la sede) y el mismo cálculo de precios
    en el navegador y en el servidor (F2-01 §0.3) """
import json
import shutil
import subprocess
import uuid
from pathlib import Path
import pytest
from conftest import post, token_de
from Utils.precios import calcular_linea, repartir, descuento_total_de
from Utils.facturacion import elegir_tipo_documento
from test_caja import caja, datos, post_idem, venta  # noqa: F401 (fixture compartida)

CASOS = Path(__file__).resolve().parent / "casos_precios.json"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


# ---------- Mismo cálculo en Python y en JavaScript ----------

def test_casos_compartidos_en_python():
    casos = json.loads(CASOS.read_text(encoding="utf-8"))
    for caso in casos["lineas"]:
        e = caso["entrada"]
        r = calcular_linea(e["cantidad"], e["factor"], e["precio"], [tuple(o) for o in e["opciones"]], e["modo"], e.get("descuento"),
                           e.get("porcentaje_bp", 0), e.get("incluido", True), e.get("valor_fijo"), e.get("adicional", 0),
                           promocion=e.get("promocion", 0))
        assert r == caso["esperado"], e
    # Descuento al total (F3-01 tarea 5.7): se reparte sin perder pesos
    for caso in casos["repartos"]:
        e = caso["entrada"]
        assert repartir(e["valor"], e["pesos"]) == caso["esperado"] and sum(caso["esperado"]) == e["valor"]
    for caso in casos["descuentos_total"]:
        assert descuento_total_de(caso["entrada"]["neto"], caso["entrada"]["descuento"]) == caso["esperado"]
    for caso in casos["documentos"]:
        e = caso["entrada"]
        assert elegir_tipo_documento(e["modo"], e["total"], e["uvt"], e["tope_pos_uvt"], e["pide_factura"]).value == caso["esperado"]
    # Los empates de redondeo (x,5) están cubiertos: es donde Python y JavaScript difieren si no se cuida
    assert any(c["entrada"].get("descuento", {}).get("valor") == 50 and c["entrada"]["precio"] in (5, 15) for c in casos["lineas"])


@pytest.mark.skipif(not shutil.which("node"), reason="Sin Node.js no se puede correr la copia de la caja")
def test_casos_compartidos_en_la_caja():
    r = subprocess.run(["node", "tests/precios.mjs"], cwd=FRONTEND, capture_output=True, text=True, timeout=60)
    resultado = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 0 and not resultado["fallas"], resultado["fallas"][:3]
    assert resultado["casos"] >= 250


# ---------- Contexto y catálogo ----------

def test_contexto_de_la_caja(caja):
    c = caja
    ctx = datos(post(c["client"], "/caja/contexto", token=c["cajero"]))
    assert ctx["terminal"]["autorizada"] and ctx["caja"]["id"] == c["caja_id"]
    assert ctx["facturacion"]["modo"] == "basico" and ctx["facturacion"]["tope_pos"] == 52374 * 5
    assert ctx["facturacion"]["leyenda"].startswith("Documento interno")
    assert {m["nombre"] for m in ctx["metodos"]} >= {"Efectivo", "Nequi", "Daviplata"}
    assert any(l["defecto"] for l in ctx["listas"])
    assert ctx["parametros"]["precio_cantidades_mixtas"] in ("optimizar", "unidad")
    assert any(v["nombre"] == "Andrés Pérez" for v in ctx["vendedores"])
    # Sin terminal verificada la caja lo dice, sin fallar (la pantalla muestra "Terminal no autorizada")
    otro = token_de(c["client"], "cajero@lasalud.demo")
    sin_terminal = datos(post(c["client"], "/caja/contexto", token=otro))
    assert not sin_terminal["terminal"]["autorizada"] and sin_terminal["caja"] is None
    # Bodega no vende
    bodega = token_de(c["client"], "bodega@lasalud.demo")
    assert post(c["client"], "/caja/contexto", token=bodega).status_code == 403


def test_catalogo_de_la_sede(caja):
    c = caja
    cat = datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))
    productos = {p["id"]: p for p in cat["productos"]}
    ibu = productos[c["ibu"]["id"]]
    assert ibu["fraccionable"] and ibu["factor_caja"] == 50 and ibu["presentacion_cerrada_id"]
    assert {p["nombre"] for p in ibu["presentaciones"]} == {"Caja x50", "Blíster x10", "Unidad"}
    assert ibu["principios"] == ["Ibuprofeno 400 mg"]
    # Existencias vendibles en orden FEFO, con caja abierta y ubicación
    lotes = [e["lote"] for e in ibu["existencias"]]
    assert lotes.index("CJ-A") < lotes.index("CJ-B")
    assert all(e["unidades"] > 0 and e["ubicacion"] for e in ibu["existencias"])
    solar = productos[c["solar"]["id"]]
    assert solar["impuesto"]["porcentaje_bp"] == 1900 and solar["incluye_impuesto"]
    # El catálogo viaja comprimido
    r = c["client"].post("/caja/catalogo", json={}, headers={"accept": "application/json", "Authorization": f"Bearer {c['cajero']}",
                                                             "Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"


def test_catalogo_sin_vencidos_ni_otra_empresa(caja):
    c = caja
    cat = datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))
    nombres = {p["nombre"] for p in cat["productos"]}
    # Loratadina tiene un lote vencido (L1999): nunca aparece como vendible
    lora = next(p for p in cat["productos"] if p["nombre"] == "Loratadina 10 mg")
    assert "L1999" not in [e["lote"] for e in lora["existencias"]]
    # Ningún producto de otra droguería (RLS): San Jorge crea uno y La Salud no lo ve
    otra = token_de(c["client"], "admin@sanjorge.demo")
    opciones = datos(post(c["client"], "/catalogo/opciones", token=otra))
    ajeno = f"Producto de San Jorge {uuid.uuid4().hex[:5]}"
    datos(post(c["client"], "/producto/save", {"nombre": ajeno, "categoria_id": opciones["categorias"][-1]["id"], "forma_farmaceutica": None,
                                               "presentaciones": [{"nombre": "Unidad", "factor": 1, "precio": 1000}]}, token=otra))
    nombres = {p["nombre"] for p in datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))["productos"]}
    assert ajeno not in nombres


def test_producto_rapido_y_mas_vendidos(caja):
    c = caja
    ficha = datos(post(c["client"], "/producto/get", {"producto_id": c["solar"]["id"]}, token=c["regente"]))
    cambio = {k: v for k, v in ficha.items() if k in ("nombre", "tipo", "categoria_id", "impuesto_id", "precio_incluye_impuesto")}
    cambio.update({"producto_id": ficha["id"], "rapido": True, "laboratorio_nombre": ficha.get("laboratorio"),
                   "presentaciones": [{"id": p["id"], "nombre": p["nombre"], "factor": p["factor"], "es_venta": p["es_venta"],
                                       "es_compra": p["es_compra"], "precio": p["precio"], "codigos": [x["codigo"] for x in p["codigos"]]}
                                      for p in ficha["presentaciones"]]})
    assert datos(post(c["client"], "/producto/save", cambio, token=c["regente"]))["rapido"] is True
    datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"])) if not datos(
        post(c["client"], "/turno/actual", token=c["cajero"]))["turno"] else None
    efectivo = c["metodos"]["Efectivo"]
    antes = next(p for p in datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))["productos"] if p["id"] == c["solar"]["id"])
    datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 2}],
                                                           [{"metodo_pago_id": efectivo, "valor": 77000}]), c["cajero"]))
    despues = next(p for p in datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))["productos"] if p["id"] == c["solar"]["id"])
    assert despues["rapido"] is True
    assert despues["vendidos_hoy"] == antes["vendidos_hoy"] + 2
    assert sum(e["unidades"] for e in despues["existencias"]) == sum(e["unidades"] for e in antes["existencias"]) - 2


def test_finalizar_devuelve_qr_y_el_comprobante_tambien(caja):
    c = caja
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))
    r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 3}],
                                                               [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 1000}],
                                                               comprobante={"canal": "qr"}), c["cajero"]))
    assert r["qr"].startswith("<svg") and r["enlace"].endswith(r["token"])
    comprobante = datos(post(c["client"], "/venta/comprobante", {"venta_id": r["venta_id"]}, token=c["cajero"]))
    assert comprobante["qr"].startswith("<svg")


def test_comprobante_por_correo_sale_en_segundo_plano(caja, tmp_path, monkeypatch):
    import time
    from Utils import correo
    bandeja = tmp_path / "correos.jsonl"
    monkeypatch.setattr(correo, "BANDEJA_DEV", bandeja)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    c = caja
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))
    destino = f"cliente{uuid.uuid4().hex[:6]}@correo.co"
    r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}],
                                                               [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300}],
                                                               comprobante={"canal": "correo", "destino": destino}), c["cajero"]))
    for _ in range(40):
        if bandeja.exists() and destino in bandeja.read_text(encoding="utf-8"):
            break
        time.sleep(0.05)
    correo_enviado = json.loads(bandeja.read_text(encoding="utf-8").splitlines()[-1])
    assert correo_enviado["para"] == destino and r["token"] in correo_enviado["texto"]
