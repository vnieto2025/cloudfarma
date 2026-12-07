""" Fase 2 · bloque 3: fórmula médica y controlados en la venta (F2-01 §4, RG-18 dato sensible) """
import base64
import io
import os
import time
import uuid
from datetime import timedelta
import pytest
from PIL import Image
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils import formulas as uf
from test_caja import caja, datos, error, codigo, post_idem, venta  # noqa: F401 (fixture compartida)

HOY = fecha_local()


def foto_png() -> str:
    imagen = Image.new("RGB", (64, 48), (200, 30, 30))
    salida = io.BytesIO()
    imagen.save(salida, "PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode()


@pytest.fixture(scope="module")
def rx(caja):
    c = caja
    client, regente = c["client"], c["regente"]
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {x["grupo"]: x["id"] for x in opciones["categorias"]}
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}

    def producto(nombre, tipo_venta, factor, precio):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {uuid.uuid4().hex[:5]}", "categoria_id": categorias["etico"], "forma_farmaceutica": "tableta",
            "registro_invima": "INVIMA RX", "tipo_venta": tipo_venta, "principios": [{"nombre": nombre.split()[0], "valor": 2, "unidad": "mg"}], "fraccionable": factor > 1, "unidad_minima": "tableta",
            "presentaciones": [{"nombre": f"Caja x{factor}", "factor": factor, "precio": precio, "es_compra": True, "cerrada": True},
                               {"nombre": "Tableta", "factor": 1, "precio": precio // factor + 100}]}, token=regente))

    control = next(u for u in ubicaciones.values() if u.get("condicion") == "control_especial")
    clona = producto("Clonazepam prueba", "controlado", 30, 21500)
    amoxi = producto("Amoxicilina prueba", "formula", 50, 18000)
    carga = {"lineas": [
        {"producto_id": p["id"], "ubicacion_id": u["id"], "lote": f"RX-{i}", "vence_en": str(HOY + timedelta(days=300)),
         "cantidad": 200, "costo": 100} for i, (p, u) in enumerate(((clona, control), (amoxi, ubicaciones["GEN"])))]}
    datos(post_idem(client, "/inventario/carga_inicial", carga, regente))
    if not datos(post(client, "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(client, "/turno/abrir", {"base": 0}, c["cajero"]))
    pres = lambda p, n: next(x["id"] for x in p["presentaciones"] if x["nombre"] == n)  # noqa: E731
    return {**c, "clona": clona, "amoxi": amoxi, "clona_tab": pres(clona, "Tableta"), "amoxi_caja": pres(amoxi, "Caja x50")}


def formula(lineas, **extra):
    base = {"paciente": {"tipo_documento": "CC", "documento": "52381904", "nombre": "María Rodríguez Pérez", "telefono": "3104821190"},
            "medico": {"nombre": "Jorge Andrés Gómez", "registro_profesional": f"RM-{uuid.uuid4().hex[:6]}", "especialidad": "Medicina general"},
            "numero": "0412-88", "fecha": str(HOY - timedelta(days=3)), "entidad": "Sura", "lineas": lineas}
    return {**base, **extra}


def pago(c, valor):
    return [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": valor}]


def test_sin_formula_no_se_cobra(rx):
    c = rx
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["clona_tab"], "cantidad": 10}], pago(c, 100000)), c["cajero"])
    assert r.status_code == 409 and codigo(r) == "falta_formula" and "controlado" in r.json()["message"]
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["amoxi_caja"], "cantidad": 1}], pago(c, 18000)), c["cajero"])
    assert r.status_code == 409 and codigo(r) == "falta_formula" and "Amoxicilina" in r.json()["message"]


def test_validaciones_de_la_formula(rx):
    c = rx
    lineas = [{"presentacion_id": c["clona_tab"], "cantidad": 10}]
    foto = datos(post(c["client"], "/formula/subir_foto", {"archivo": foto_png()}, token=c["cajero"]))["token"]

    def intento(**cambios):
        f = formula([{"linea": 1, "formulada": 30, "recetario": "RO-77"}], foto=foto)
        f.update(cambios)
        return post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, 100000), formulas=[f]), c["cajero"])

    assert "futura" in error(intento(fecha=str(HOY + timedelta(days=1))))
    r = intento(fecha=str(HOY - timedelta(days=31)))
    assert r.status_code == 400 and codigo(r) == "formula_vencida"
    assert "mayor que la formulada" in error(intento(lineas=[{"linea": 1, "formulada": 5, "recetario": "RO-77"}]))
    r = intento(lineas=[{"linea": 1, "formulada": 30}])
    assert r.status_code == 409 and codigo(r) == "falta_formula"
    r = intento(foto=None)
    assert r.status_code == 409 and "foto" in r.json()["message"]
    assert "paciente" in error(intento(paciente={"documento": "", "nombre": ""}))
    # Un token de foto de otra empresa no sirve
    otro = f"{uuid.uuid4()}_{foto.split('_', 1)[1]}"
    assert "no es válida" in error(intento(foto=otro))
    # Nada se movió con los intentos
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM formula f JOIN venta_linea l ON l.venta_id = f.venta_id WHERE l.producto_id = :p"),
                           {"p": c["clona"]["id"]}).scalar() == 0


def test_venta_con_formula_y_controlado(rx):
    c = rx
    foto = datos(post(c["client"], "/formula/subir_foto", {"archivo": foto_png()}, token=c["cajero"]))
    assert foto["token"] and foto["tamano"] > 0
    lineas = [{"presentacion_id": c["clona_tab"], "cantidad": 10}, {"presentacion_id": c["amoxi_caja"], "cantidad": 1},
              {"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}]
    f = formula([{"linea": 1, "formulada": 30, "recetario": "RO-0099812"}, {"linea": 2, "formulada": 50}], foto=foto["token"])
    cot = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
    r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, cot["total"]), formulas=[f]), c["cajero"]))
    with admin_engine.begin() as con:
        fila = con.execute(text("SELECT id, paciente_cifrado, paciente_huella, foto_archivo, medico_id FROM formula WHERE venta_id = :v"),
                           {"v": r["venta_id"]}).one()
        lineas_f = con.execute(text("SELECT dispensada_unidades, formulada_unidades, parcial, controlado, controlado_cifrado IS NOT NULL "
                                    "FROM formula_linea WHERE formula_id = :f ORDER BY controlado DESC"), {"f": fila[0]}).all()
        # Dato sensible: nada del paciente ni del recetario en claro
        assert b"52381904" not in bytes(fila[1]) and "María" not in bytes(fila[1]).decode("latin-1")
        assert fila[2] == uf.huella("CC", "52381904")
        assert [tuple(x) for x in lineas_f] == [(10, 30, True, True, True), (50, 50, False, False, False)]
        auditoria = con.execute(text("SELECT sensible, despues FROM auditoria WHERE accion = 'caja.formula.registrar' AND entidad_id = :v"),
                                {"v": r["venta_id"]}).one()
        assert auditoria[0] is True and "52381904" not in str(auditoria[1])
        # La fórmula no se edita
        with pytest.raises(Exception):
            con.execute(text("UPDATE formula SET numero = 'x' WHERE id = :f"), {"f": fila[0]})
    # La foto quedó cifrada fuera de /media y la temporal ya no existe
    archivo = uf.PRIVADO_DIR / fila[3]
    assert archivo.exists() and not archivo.read_bytes().startswith(b"\xff\xd8")
    assert not (uf.TEMPORALES / f"{foto['token']}.bin").exists()
    # El comprobante no muestra la fórmula
    comprobante = datos(post(c["client"], "/venta/comprobante", {"venta_id": r["venta_id"]}, token=c["cajero"]))
    assert "María" not in comprobante["texto"] and "RO-0099812" not in comprobante["texto"]
    # El médico quedó en el directorio con su fórmula
    medicos = datos(post(c["client"], "/medico/buscar", {"texto": "Jorge Andrés"}, token=c["cajero"]))
    assert any(m["registro_profesional"] == f["medico"]["registro_profesional"] and m["formulas"] == 1 for m in medicos)
    r2 = post(c["client"], "/medico/save", {"nombre": "Otro", "registro_profesional": f["medico"]["registro_profesional"]}, token=c["cajero"])
    assert r2.status_code == 409 and codigo(r2) == "medico_repetido"

    # Consultar: el cajero no ve datos sensibles; el regente sí y queda auditado
    assert post(c["client"], "/formula/de_venta", {"venta_id": r["venta_id"]}, token=c["cajero"]).status_code == 403
    vistas = datos(post(c["client"], "/formula/de_venta", {"venta_id": r["venta_id"]}, token=c["regente"]))
    assert vistas[0]["paciente"]["nombre"] == "María Rodríguez Pérez" and vistas[0]["con_foto"]
    assert any(l.get("recetario") == "RO-0099812" for l in vistas[0]["lineas"])
    imagen = datos(post(c["client"], "/formula/foto", {"formula_id": vistas[0]["id"]}, token=c["regente"]))["imagen"]
    assert imagen.startswith("data:image/jpeg;base64,") and base64.b64decode(imagen.split(",", 1)[1])[:2] == b"\xff\xd8"
    with admin_engine.begin() as con:
        acciones = [x[0] for x in con.execute(text("SELECT accion FROM auditoria WHERE sensible AND accion LIKE 'formula.%' "
                                                   "AND (entidad_id = :v OR entidad_id = :f)"), {"v": r["venta_id"], "f": fila[0]}).all()]
    assert sorted(acciones) == ["formula.consultar", "formula.ver_foto"]


def test_linea_libre_no_va_en_la_formula_y_rx_parcial(rx):
    c = rx
    lineas = [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}]
    r = post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, 300), formulas=[formula([{"linea": 1, "formulada": 1}])]), c["cajero"])
    assert "venta libre" in error(r)


def test_fotos_temporales_se_borran():
    uf.TEMPORALES.mkdir(parents=True, exist_ok=True)
    vieja = uf.TEMPORALES / f"prueba_{uuid.uuid4().hex}.bin"
    vieja.write_bytes(b"x")
    hace = time.time() - 25 * 3600
    os.utime(vieja, (hace, hace))
    nueva = uf.TEMPORALES / f"prueba_{uuid.uuid4().hex}.bin"
    nueva.write_bytes(b"x")
    assert uf.limpiar_temporales() >= 1
    assert not vieja.exists() and nueva.exists()
    nueva.unlink()
