""" Fase 4, bloque 2 (F4-01): libro de movimientos de controlados, cierre por periodo, saldos y conteo (11-10, RN-CTR-03 y RN-CTR-05) """
import io
import uuid
from datetime import timedelta
import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from conftest import post
from Config.db import admin_engine
from Utils.tools import fecha_local
from Class.LibroControlado import periodo_de, etiqueta_periodo
from test_caja import caja, datos, error, codigo, post_idem, total_unidades  # noqa: F401 (fixture compartida)
from test_caja_formulas import rx, HOY  # noqa: F401 (fixture compartida)
from test_controlados import vender_controlado
from test_devoluciones import devolver


def libro(c, token=None, **filtros):
    return datos(post(c["client"], "/controlado/libro", filtros, token=token or c["regente"]))


def de_producto(resultado, producto_id):
    return next(p for p in resultado["productos"] if p["producto_id"] == producto_id)


def alertas(c, tipo):
    sede = datos(post(c["client"], "/sede/list", token=c["admin"]))[0]
    r = datos(post(c["client"], "/tablero/resumen", {"sede_id": sede["id"], "recalcular": True}, token=c["admin"]))
    return [a for a in r["alertas"] if a["tipo"] == tipo]


def parametro(c, clave, valor):
    datos(post(c["client"], "/empresa/guardar_parametro", {"clave": clave, "valor": valor}, token=c["admin"]))


def test_periodos():
    assert periodo_de(HOY.replace(month=11, day=18), 1) == (HOY.replace(month=11, day=1), HOY.replace(month=11, day=30))
    assert periodo_de(HOY.replace(month=11, day=18), 3) == (HOY.replace(month=10, day=1), HOY.replace(month=12, day=31))
    assert etiqueta_periodo(HOY.replace(month=11, day=1), HOY.replace(month=11, day=30)) == f"Noviembre {HOY.year}"
    assert etiqueta_periodo(HOY.replace(month=10, day=1), HOY.replace(month=12, day=31)) == f"Octubre a diciembre {HOY.year}"


def test_libro_cuadra_con_el_kardex(rx):
    """ Saldo inicial + entradas − salidas = saldo, y el saldo es lo que hay en el sistema """
    c = rx
    vender_controlado(c, 10)
    vender_controlado(c, 4)
    r = libro(c, producto_id=c["clona"]["id"])
    assert r["periodo"]["estado"] == "en_curso" and r["grupo"]["clave"] == "controlados"
    p = de_producto(r, c["clona"]["id"])
    assert p["inicial"] + p["entradas"] - p["salidas"] == p["final"] == total_unidades(c, c["clona"]["id"])
    assert p["entradas"] == 200 and p["dispensaciones"] == 14 and p["unidad"] == "tableta"
    conceptos = [m["concepto"] for m in p["movimientos"]]
    assert conceptos[0] == "Saldo cargado" and conceptos.count("Dispensación") == 2
    dispensacion = next(m for m in p["movimientos"] if m["concepto"] == "Dispensación")
    # Cada línea enlaza a su documento; el paciente va enmascarado
    assert dispensacion["documento"] == "Fórmula N.º 0412-88" and dispensacion["documento_tipo"] == "venta"
    assert "CC ****1904" in dispensacion["detalle"] and "Jorge Andrés Gómez" in dispensacion["detalle"] and "María" not in str(p)
    assert dispensacion["lote"] == "RX-0" and dispensacion["salida"] == 10
    assert [m["saldo"] for m in p["movimientos"]][-1] == p["final"]
    # El libro del grupo trae el producto; el panel de la pantalla pide solo el resumen
    assert de_producto(libro(c, detalle=False), c["clona"]["id"])["final"] == p["final"]
    assert post(c["client"], "/controlado/libro", {}, token=c["cajero"]).status_code == 403
    assert post(c["client"], "/controlado/cerrar_libro", {"desde": str(HOY)}, token=c["cajero"]).status_code == 403


def test_periodo_cerrado_no_cambia(rx):
    c = rx
    grupo = f"Antibióticos {uuid.uuid4().hex[:4]}"
    inicio_mes = fecha_local().replace(day=1)
    mes_pasado = (inicio_mes - timedelta(days=1)).replace(day=1)
    with admin_engine.begin() as con:
        con.execute(text("UPDATE producto SET libro_grupo = :g WHERE id = :p"), {"g": grupo, "p": c["amoxi"]["id"]})
        lote, ubicacion, sede, empresa = con.execute(text("""
            SELECT e.lote_id, e.ubicacion_id, e.sede_id, e.empresa_id FROM existencia e WHERE e.producto_id = :p LIMIT 1"""),
                                                     {"p": c["amoxi"]["id"]}).first()

    def movimiento(con, tipo, unidades, ocurrido, creado=None, motivo=None):
        con.execute(text("""
            INSERT INTO movimiento_inventario (id, empresa_id, sede_id, producto_id, lote_id, ubicacion_id, tipo, unidades, documento_tipo,
                                               documento_id, motivo, usuario_id, ocurrido_en, creado_en)
            VALUES (:i, :e, :s, :p, :l, :u, :t, :n, 'compra', :d, :m, :us, :o, coalesce(:c, now()))"""),
                    {"i": uuid.uuid4(), "e": empresa, "s": sede, "p": c["amoxi"]["id"], "l": lote, "u": ubicacion, "t": tipo, "n": unidades,
                     "d": uuid.uuid4(), "m": motivo, "us": uuid.uuid4(), "o": ocurrido, "c": creado})
        # La existencia se mueve igual (el proceso nocturno compara existencias contra movimientos); cajas completas de 50
        con.execute(text("UPDATE existencia SET unidades = unidades + :n WHERE lote_id = :l AND ubicacion_id = :u"), {"n": unidades, "l": lote, "u": ubicacion})

    try:
        # Una compra del mes pasado (registrada ese día)
        with admin_engine.begin() as con:
            movimiento(con, "compra", 50, f"{mes_pasado + timedelta(days=4)} 10:00-05", f"{mes_pasado + timedelta(days=4)} 10:00-05")
        periodos = datos(post(c["client"], "/controlado/periodos", {"grupo": grupo}, token=c["regente"]))
        assert [p["estado"] for p in periodos[:2]] == ["en_curso", "por_cerrar"] and periodos[1]["puede_cerrar"]
        # Aviso de periodo sin cerrar
        assert any(grupo.lower() in a["titulo"].lower() for a in alertas(c, "libro_sin_cerrar"))

        # El periodo en curso no se cierra
        r = post_idem(c["client"], "/controlado/cerrar_libro", {"grupo": grupo, "desde": str(inicio_mes)}, c["regente"])
        assert r.status_code == 409 and "aún no termina" in r.json()["message"]
        cierre = datos(post_idem(c["client"], "/controlado/cerrar_libro", {"grupo": grupo, "desde": str(mes_pasado), "nota": "Revisado"}, c["regente"]))
        assert cierre["productos"] == 1 and cierre["movimientos"] == 1 and len(cierre["huella"]) == 64
        r = post_idem(c["client"], "/controlado/cerrar_libro", {"grupo": grupo, "desde": str(mes_pasado)}, c["regente"])
        assert r.status_code == 409 and "ya está cerrado" in r.json()["message"]
        assert not any(grupo.lower() in a["titulo"].lower() for a in alertas(c, "libro_sin_cerrar"))

        # Llega después una salida con fecha del mes cerrado: el cierre no cambia y entra al periodo abierto con nota
        with admin_engine.begin() as con:
            movimiento(con, "merma", -50, f"{mes_pasado + timedelta(days=9)} 10:00-05", motivo="Roto")
        cerrado = libro(c, grupo=grupo, desde=str(mes_pasado))
        assert cerrado["periodo"]["estado"] == "cerrado" and cerrado["integro"] is True
        assert cerrado["periodo"]["cierre"]["nota"] == "Revisado" and cerrado["periodo"]["cierre"]["huella"] == cierre["huella"]
        p = de_producto(cerrado, c["amoxi"]["id"])
        assert (p["inicial"], p["entradas"], p["salidas"], p["final"]) == (0, 50, 0, 50) and len(p["movimientos"]) == 1
        actual = de_producto(libro(c, grupo=grupo), c["amoxi"]["id"])
        assert actual["inicial"] == 50 and actual["inicial"] + actual["entradas"] - actual["salidas"] == actual["final"]
        tardio = next(m for m in actual["movimientos"] if m["salida"] == 50)
        assert "periodo ya cerrado" in tardio["nota"]

        # Solo inserción y auditado
        with admin_engine.begin() as con:
            assert con.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'controlados.libro.cerrar' AND entidad_id = :i"),
                               {"i": cierre["id"]}).scalar() == 1
        with pytest.raises(DBAPIError):
            with admin_engine.begin() as con:
                con.execute(text("UPDATE libro_cierre SET nota = 'otra' WHERE id = :i"), {"i": cierre["id"]})
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE producto SET libro_grupo = NULL WHERE id = :p"), {"p": c["amoxi"]["id"]})


def test_conteo_con_diferencia_pide_motivo_y_alerta(rx):
    """ RN-CTR-05: la diferencia pide motivo, queda como alerta y se quita con un conteo que cuadre """
    c = rx
    gabinete = datos(post(c["client"], "/ubicacion/save", {"nombre": f"Gabinete {uuid.uuid4().hex[:4]}", "condicion": "control_especial"},
                          token=c["regente"]))
    carga = {"lineas": [{"producto_id": c["clona"]["id"], "ubicacion_id": gabinete["id"], "lote": "RX-GB", "vence_en": str(HOY + timedelta(days=300)),
                         "cantidad": 50, "costo": 100}]}
    datos(post_idem(c["client"], "/inventario/carga_inicial", carga, c["regente"]))

    def contar(unidades, motivo=None):
        conteo = datos(post(c["client"], "/conteo/abrir", {"ubicacion_id": gabinete["id"]}, token=c["regente"]))["conteo_id"]
        assert datos(post(c["client"], "/conteo/get", {"conteo_id": conteo}, token=c["regente"]))["con_libro"] is True
        datos(post(c["client"], "/conteo/linea", {"conteo_id": conteo, "producto_id": c["clona"]["id"], "lote": "RX-GB",
                                                  "vence_en": str(HOY + timedelta(days=300)), "unidades": unidades}, token=c["regente"]))
        return conteo, post_idem(c["client"], "/conteo/cerrar", {"conteo_id": conteo, **({"motivo": motivo} if motivo else {})}, c["regente"])

    conteo, r = contar(48)
    # Sin motivo no cierra, y no dice cuál ni cuánto (el conteo es ciego)
    assert r.status_code == 409 and codigo(r) == "motivo_libro" and "48" not in r.json()["message"]
    r = post_idem(c["client"], "/conteo/cerrar", {"conteo_id": conteo, "motivo": "Dos tabletas rotas en el gabinete"}, c["regente"])
    assert [d["diferencia"] for d in datos(r)["diferencias"]] == [-2]

    saldos = datos(post(c["client"], "/controlado/saldos", {}, token=c["regente"]))
    fila = next(p for p in saldos["productos"] if p["producto_id"] == c["clona"]["id"])
    assert fila["estado"] == "diferencia" and fila["conteo"]["diferencia"] == -2 and fila["conteo"]["motivo"] == "Dos tabletas rotas en el gabinete"
    assert fila["sistema"] == total_unidades(c, c["clona"]["id"]) and any(u["id"] == gabinete["id"] for u in saldos["ubicaciones_control"])
    assert datos(post(c["client"], "/controlado/resumen", {}, token=c["regente"]))["conteo"]["productos"] >= 1
    alerta = alertas(c, "controlados_diferencia")
    assert len(alerta) == 1 and c["clona"]["nombre"] in alerta[0]["titulo"] and alerta[0]["ruta"] == "controlados"
    # El ajuste queda en el libro con el motivo
    ajuste = next(m for m in de_producto(libro(c, producto_id=c["clona"]["id"]), c["clona"]["id"])["movimientos"] if m["concepto"] == "Ajuste por conteo")
    assert ajuste["salida"] == 2 and "Dos tabletas rotas" in ajuste["detalle"]
    # El cajero no ve la alerta (pide controlados.ver)
    sede = datos(post(c["client"], "/sede/list", token=c["admin"]))[0]
    r = post(c["client"], "/tablero/resumen", {"sede_id": sede["id"]}, token=c["cajero"])
    assert r.status_code == 403 or not [a for a in datos(r)["alertas"] if a["tipo"] == "controlados_diferencia"]

    # Un conteo que cuadra quita la alerta, sin pedir motivo
    _, r = contar(48)
    assert datos(r)["diferencias"] == []
    assert not alertas(c, "controlados_diferencia")
    fila = next(p for p in datos(post(c["client"], "/controlado/saldos", {}, token=c["regente"]))["productos"] if p["producto_id"] == c["clona"]["id"])
    assert fila["estado"] == "coincide"


def test_devolucion_de_controlados_configurable(rx):
    c = rx
    r, _ = vender_controlado(c, 6)
    venta = datos(post(c["client"], "/devolucion/buscar", {"venta_id": r["venta_id"]}, token=c["cajero"]))
    assert venta["controlados_devolucion"] is False
    linea = venta["lineas"][0]
    assert linea["controlado"] is True
    cuerpo = {"venta_id": r["venta_id"], "motivo": "desistio", "lineas": [{"venta_linea_id": linea["id"], "unidades": 2, "apto": False}]}
    r2 = devolver(c, cuerpo)
    assert r2.status_code == 409 and codigo(r2) == "controlado_sin_devolucion"
    parametro(c, "controlados_devolucion_cliente", {"valor": True})
    try:
        datos(devolver(c, cuerpo))
        movimientos = de_producto(libro(c, producto_id=c["clona"]["id"]), c["clona"]["id"])["movimientos"]
        entrada = next(m for m in movimientos if m["concepto"] == "Devolución del cliente")
        merma = next(m for m in movimientos if m["concepto"] == "Merma" and m["documento_tipo"] == "devolucion")
        assert entrada["entrada"] == 2 and "Cliente desistió" in entrada["detalle"] and merma["salida"] == 2 and "no apta" in merma["detalle"]
    finally:
        parametro(c, "controlados_devolucion_cliente", {"valor": False})


def test_libro_en_pdf_y_excel_con_plantilla(rx):
    c = rx
    vender_controlado(c, 3)
    r = post(c["client"], "/controlado/exportar_libro", {"formato": "pdf"}, token=c["regente"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert b"Clonazepam prueba" in r.content and b"Firma del director" in r.content and b"CC ****1904" in r.content
    assert b"52381904" not in r.content
    # El Excel trae todos los movimientos del periodo: saldo inicial, cada movimiento y saldo final por producto
    calculado = libro(c)
    hoja = load_workbook(io.BytesIO(post(c["client"], "/controlado/exportar_libro", {}, token=c["regente"]).content)).active
    filas = list(hoja.iter_rows(values_only=True))
    assert len(filas) - 1 == sum(len(p["movimientos"]) + 2 for p in calculado["productos"])
    assert filas[0][0] == "Fecha" and filas[0][-1] == "Saldo"
    # La plantilla cambia el formato sin tocar código; el saldo siempre va
    assert error(post(c["client"], "/empresa/guardar_parametro", {"clave": "libro_plantilla", "valor": {
        "titulo": "Libro oficial", "columnas": ["fecha", "producto"]}}, token=c["admin"])) == "El libro siempre lleva la columna Saldo."
    parametro(c, "libro_plantilla", {"titulo": "Libro oficial de prueba", "columnas": ["producto", "fecha", "salidas", "saldo"], "pie": ""})
    try:
        hoja = load_workbook(io.BytesIO(post(c["client"], "/controlado/exportar_libro", {}, token=c["regente"]).content)).active
        assert next(hoja.iter_rows(values_only=True)) == ("Medicamento", "Fecha", "Salidas", "Saldo")
    finally:
        from Utils.catalogo import PARAMETROS_EMPRESA
        parametro(c, "libro_plantilla", PARAMETROS_EMPRESA["libro_plantilla"])
    # El contador no lo exporta (dato sensible)
    assert post(c["client"], "/controlado/exportar_libro", {}, token=c["cajero"]).status_code == 403
