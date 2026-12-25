""" Fase 4, bloque 3 (F4-01): registro de temperatura y humedad (11-11) e inicio del regente """
import io
import uuid
import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from conftest import post
from Config.db import admin_engine
from Class.Temperatura import decimas, grados, hora_legible
from test_caja import caja, datos, error, codigo, post_idem  # noqa: F401 (fixture compartida)
from test_libro_controlados import alertas, parametro


def st(r):
    return r.status_code


def planilla(c, token=None, **filtros):
    return datos(post(c["client"], "/temperatura/planilla", filtros, token=token or c["regente"]))


def nueva_area(c, horarios, minimo="2", maximo="8", humedad=None, tipo="otra"):
    cuerpo = {"nombre": f"Prueba {uuid.uuid4().hex[:5]}", "tipo": tipo, "temperatura_min": minimo, "temperatura_max": maximo,
              "horarios": [{"hora": h, "nombre": f"Toma {h}"} for h in horarios]}
    if humedad:
        cuerpo.update({"humedad_min": humedad[0], "humedad_max": humedad[1]})
    return datos(post(c["client"], "/temperatura/guardar_area", cuerpo, token=c["regente"]))


def registrar(c, area_id, momento, temperatura, **extra):
    return post_idem(c["client"], "/temperatura/registrar", {"area_id": area_id, "momento": momento, "temperatura": temperatura, **extra},
                     c["regente"])


def test_conversiones():
    assert decimas("4,5") == 45 and decimas(-2.3) == -23 and decimas("25") == 250
    assert grados(-15) == "-1,5 °C" and grados(91) == "9,1 °C"
    assert hora_legible("16:00") == "4:00 p. m." and hora_legible("08:30") == "8:30 a. m." and hora_legible("12:00") == "12:00 p. m."
    with pytest.raises(Exception):
        decimas("caliente")


def test_demo_y_areas(caja):
    c = caja
    r = planilla(c)
    tipos = {a["tipo"] for a in r["areas"]}
    assert {"ambiente", "nevera"} <= tipos
    # 14 días de historia con una toma fuera de rango en la nevera y su novedad
    assert any("Puerta de la nevera" in f["novedad"] for f in r["filas"])
    assert len(r["graficos"]) == 2 and len(r["graficos"][0]["dias"]) == 14
    # Ya tiene áreas: las sugeridas no se vuelven a crear
    assert st(post(c["client"], "/temperatura/sugeridas", {}, token=c["regente"])) == 409
    r = post(c["client"], "/temperatura/guardar_area", {"nombre": "Mala", "tipo": "otra", "temperatura_min": "8", "temperatura_max": "2",
                                                         "horarios": [{"hora": "08:00", "nombre": "Mañana"}]}, token=c["regente"])
    assert st(r) == 400 and "mayor" in error(r)
    # El cajero no tiene el permiso
    assert st(post(c["client"], "/temperatura/planilla", {}, token=c["cajero"])) == 403


def test_fuera_de_rango_exige_novedad(caja):
    c = caja
    area = nueva_area(c, ["00:00", "00:01"], minimo="-5", maximo="0")
    r = registrar(c, area["id"], "00:00", "2,5")
    assert st(r) == 409 and r.json()["data"]["codigo"] == "falta_novedad"
    r = registrar(c, area["id"], "00:00", "2,5", novedad_causa="Se cortó la luz", novedad_accion="Se pasó a otra nevera")
    assert st(r) == 201 and datos(r)["fuera_de_rango"] is True
    # Negativa y en rango: sin novedad
    assert datos(registrar(c, area["id"], "00:01", "-1,5"))["fuera_de_rango"] is False
    # Una sola toma válida por área, día y hora
    r = registrar(c, area["id"], "00:00", "-2")
    assert st(r) == 409 and r.json()["data"]["codigo"] == "toma_repetida"
    # Hora que no está en los horarios
    assert st(registrar(c, area["id"], "10:00", "-2")) == 409
    # Humedad obligatoria si el área la controla, y fuera de su rango también pide novedad
    humeda = nueva_area(c, ["00:00"], minimo="10", maximo="30", humedad=(30, 60))
    assert st(registrar(c, humeda["id"], "00:00", "20")) == 409
    r = registrar(c, humeda["id"], "00:00", "20", humedad=80)
    assert st(r) == 409 and r.json()["data"]["codigo"] == "falta_novedad"
    fila = next(f for f in planilla(c, area_id=area["id"])["filas"] if f["area_id"] == area["id"])
    assert fila["celdas"]["00:00"]["estado"] == "fuera" and "Se cortó la luz" in fila["novedad"]
    assert fila["celdas"]["00:01"]["toma"]["temperatura_texto"] == "-1,5 °C"


def test_toma_pendiente_alerta_y_se_resuelve(caja):
    c = caja
    parametro(c, "temperatura_margen_minutos", {"valor": 0})
    try:
        area = nueva_area(c, ["00:00", "23:59"])
        hoy = planilla(c)["hoy"]
        claves = {(p["area_id"], p["hora"]) for p in hoy["pendientes"]}
        # La de las 00:00 ya pasó; la de las 23:59 aún no
        assert (area["id"], "00:00") in claves and (area["id"], "23:59") not in claves
        assert alertas(c, "temperatura_pendiente")
        # Se registran todas las pendientes (en rango) y la alerta se resuelve sola
        areas = {a["id"]: a for a in planilla(c)["areas"]}
        for p in hoy["pendientes"]:
            a = areas[p["area_id"]]
            medio = (a["temperatura_min"] + a["temperatura_max"]) / 2
            humedad = (a["humedad_min"] + a["humedad_max"]) // 2 if a["humedad_min"] is not None else None
            assert st(registrar(c, a["id"], p["hora"], str(medio), humedad=humedad)) == 201
        assert not planilla(c)["hoy"]["pendientes"]
        assert not alertas(c, "temperatura_pendiente")
    finally:
        parametro(c, "temperatura_margen_minutos", {"valor": 60})


def test_toma_no_se_modifica_y_la_anulacion_guarda_el_motivo(caja):
    c = caja
    area = nueva_area(c, ["00:00"])
    toma = datos(registrar(c, area["id"], "00:00", "5"))
    with admin_engine.connect() as cx:
        with pytest.raises(DBAPIError):
            cx.execute(text("UPDATE toma_condicion SET temperatura = 40 WHERE id = :i"), {"i": toma["id"]})
        cx.rollback()
    assert st(post(c["client"], "/temperatura/anular", {"toma_id": toma["id"], "motivo": "Mal"}, token=c["regente"])) == 400
    r = post(c["client"], "/temperatura/anular", {"toma_id": toma["id"], "motivo": "Se anotó en el área equivocada"}, token=c["regente"])
    assert st(r) == 200
    assert st(post(c["client"], "/temperatura/anular", {"toma_id": toma["id"], "motivo": "Otra vez"}, token=c["regente"])) == 409
    # Se registra la correcta; la planilla muestra las dos
    assert st(registrar(c, area["id"], "00:00", "4,2")) == 201
    celda = next(f for f in planilla(c, area_id=area["id"])["filas"] if f["area_id"] == area["id"])["celdas"]["00:00"]
    assert celda["toma"]["temperatura"] == 4.2
    assert celda["anuladas"][0]["anulada"]["motivo"] == "Se anotó en el área equivocada" and celda["anuladas"][0]["temperatura"] == 5


def test_exportar_planilla(caja):
    c = caja
    r = post(c["client"], "/temperatura/exportar", {"formato": "pdf"}, token=c["regente"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and b"Planilla de temperatura" in r.content
    r = post(c["client"], "/temperatura/exportar", {"formato": "xlsx"}, token=c["regente"])
    assert r.status_code == 200
    hoja = load_workbook(io.BytesIO(r.content)).active
    titulos = [x.value for x in next(hoja.iter_rows(max_row=1))]
    assert titulos[:3] == ["Fecha", "Área", "Rango"] and titulos[-2:] == ["Responsable", "Novedad"]
    assert any("8:00 a. m." in (t or "") for t in titulos)


def test_modulo_apagado(caja):
    c = caja
    sede = datos(post(c["client"], "/sede/list", token=c["admin"]))[0]
    parametro(c, "temperatura_activa", {"valor": False})
    try:
        yo = datos(post(c["client"], "/auth/yo", token=c["regente"]))
        assert "temperatura.ver" not in yo["permisos"] and yo["empresa"]["modulos"]["temperatura"] is False
        assert st(post(c["client"], "/temperatura/planilla", {}, token=c["regente"])) == 403
        tablero = datos(post(c["client"], "/tablero/resumen", {"sede_id": sede["id"], "recalcular": True}, token=c["admin"]))
        assert tablero["farmacia"]["temperatura"] is None
        assert not [a for a in tablero["alertas"] if a["tipo"].startswith("temperatura")]
    finally:
        parametro(c, "temperatura_activa", {"valor": True})
    yo = datos(post(c["client"], "/auth/yo", token=c["regente"]))
    assert "temperatura.ver" in yo["permisos"] and yo["empresa"]["modulos"]["temperatura"] is True
    tablero = datos(post(c["client"], "/tablero/resumen", {"sede_id": sede["id"]}, token=c["admin"]))
    assert tablero["farmacia"]["temperatura"]["areas"] >= 2


def test_inicio_del_regente(caja):
    c = caja
    r = datos(post(c["client"], "/tablero/inicio", {"farmacia": True}, token=c["regente"]))
    f = r["farmacia"]
    assert {"vencimientos", "controlados", "temperatura", "sin_invima", "formulas_pendientes"} <= set(f)
    assert {"vencido", "rojo", "ambar"} <= set(f["vencimientos"]["kpis"])
    assert "hoy" in f["controlados"] and "productos" in f["controlados"]
    assert f["temperatura"]["del_dia"] >= 6 and r["sede"]["nombre"]
    # El cajero no tiene inicio de farmacia
    assert "farmacia" not in datos(post(c["client"], "/tablero/inicio", {"farmacia": True}, token=c["cajero"]))
