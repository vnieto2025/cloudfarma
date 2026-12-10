""" Fase 2 · bloque 6: ventas hechas sin conexión que llegan de la cola de la caja (F2-01 §9, 15.5) y numeración por bloques
    (F2-00 §8). La venta ya ocurrió: se acepta siempre, con su hora, su precio, su número reservado y su enlace del QR """
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from test_caja import caja, datos, error, codigo, post_idem, venta  # noqa: F401 (fixture compartida)


def abrir(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def hace(minutos):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutos)).isoformat()


def reservas(c, tipo="comprobante_interno"):
    r = datos(post(c["client"], "/caja/reservar_numeracion", token=c["cajero"]))
    return [x for x in r["reservas"] if x["tipo"] == tipo]


def sin_conexion(c, lineas, pagos, minutos=5, numero=None, **extra):
    cuerpo = venta(c, lineas, pagos, sin_conexion=True, vendida_en=hace(minutos), token_publico=secrets.token_urlsafe(24), **extra)
    if numero:
        cuerpo["numero_reservado"] = numero
    return cuerpo


def doc(venta_id):
    with admin_engine.begin() as con:
        return con.execute(text("SELECT d.prefijo, d.numero, d.estado, d.en_contingencia_desde, v.finalizada_en, v.creada_sin_conexion, v.token_publico "
                                "FROM documento_venta d JOIN venta v ON v.id = d.venta_id WHERE d.venta_id = :v AND d.documento_origen_id IS NULL"),
                           {"v": venta_id}).mappings().one()


def test_bloque_reservado_y_ventas_en_orden_sin_duplicados(caja):
    """ F2-01 §12 prueba 11 en el servidor: 3 ventas sin conexión llegan en orden, con sus números y sin duplicarse """
    c = caja
    abrir(c)
    bloque = reservas(c)
    assert bloque and len(bloque[0]["libres"]) >= 13
    # Pedir otra vez no reserva más mientras queden números
    assert reservas(c)[0]["reserva_id"] == bloque[0]["reserva_id"]
    libres = bloque[0]["libres"]
    efectivo = c["metodos"]["Efectivo"]
    cuerpos = [sin_conexion(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1, "precio_offline": 300}],
                            [{"metodo_pago_id": efectivo, "valor": 300}], minutos=10 - i, total_esperado=300,
                            numero={"reserva_id": bloque[0]["reserva_id"], "numero": libres[i]}) for i in range(3)]
    llaves = [uuid.uuid4().hex for _ in cuerpos]
    hechas = [datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"], key=llave)) for cuerpo, llave in zip(cuerpos, llaves)]
    for i, h in enumerate(hechas):
        d = doc(h["venta_id"])
        assert d["numero"] == libres[i] and d["estado"] == "emitido" and d["creada_sin_conexion"]
        assert d["token_publico"] == cuerpos[i]["token_publico"]
        assert abs((d["finalizada_en"] - datetime.fromisoformat(cuerpos[i]["vendida_en"])).total_seconds()) < 1
    # La cola reenvía (se cortó la red a mitad de la respuesta): misma llave, misma venta, nada duplicado
    otra = datos(post_idem(c["client"], "/venta/finalizar", cuerpos[1], c["cajero"], key=llaves[1]))
    assert otra["venta_id"] == hechas[1]["venta_id"]
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT count(*) FROM venta WHERE id = ANY(:ids)"), {"ids": [h["venta_id"] for h in hechas]}).scalar() == 3
    # Una venta con conexión de la misma caja sigue con el bloque: el siguiente número libre, sin saltos
    normal = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}],
                                                                    [{"metodo_pago_id": efectivo, "valor": 300}]), c["cajero"]))
    assert doc(normal["venta_id"])["numero"] == libres[3]
    # Un número ya usado no se repite: la venta se numera normal
    repetido = datos(post_idem(c["client"], "/venta/finalizar", sin_conexion(
        c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1, "precio_offline": 300}], [{"metodo_pago_id": efectivo, "valor": 300}],
        total_esperado=300, numero={"reserva_id": bloque[0]["reserva_id"], "numero": libres[0]}), c["cajero"]))
    assert doc(repetido["venta_id"])["numero"] != libres[0]


def test_faltante_y_precio_de_la_caja(caja):
    c = caja
    abrir(c)
    efectivo = c["metodos"]["Efectivo"]
    # Más de lo que había: se acepta, la existencia queda negativa y sale la alerta
    with admin_engine.begin() as con:
        hay = con.execute(text("SELECT coalesce(sum(unidades), 0) FROM existencia WHERE producto_id = :p"), {"p": c["solar"]["id"]}).scalar()
    pedidas = hay + 2
    cuerpo = sin_conexion(c, [{"presentacion_id": c["tubo"], "cantidad": pedidas, "precio_offline": 38500}],
                          [{"metodo_pago_id": efectivo, "valor": 38500 * pedidas}], total_esperado=38500 * pedidas)
    v = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"]))
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT sum(unidades) FROM existencia WHERE producto_id = :p"), {"p": c["solar"]["id"]}).scalar() == -2
        alerta = con.execute(text("SELECT despues FROM auditoria WHERE accion = 'inventario.alerta.faltante_sin_conexion' AND entidad_id = :v"),
                             {"v": v["venta_id"]}).scalar()
    assert alerta["faltantes"][0]["unidades"] == 2
    # Con conexión, la misma cantidad no se vende
    r = post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 1}],
                                                         [{"metodo_pago_id": efectivo, "valor": 38500}]), c["cajero"])
    assert r.status_code == 409

    # El precio cambió mientras la caja estaba sin conexión: se respeta lo cobrado
    ficha = datos(post(c["client"], "/producto/get", {"producto_id": c["ibu"]["id"]}, token=c["regente"]))
    unidad = next(p for p in ficha["presentaciones"] if p["nombre"] == "Unidad")
    datos(post(c["client"], "/catalogo/precios", {"producto_id": c["ibu"]["id"], "precios": [{"presentacion_id": unidad["id"], "precio": 350}]},
               token=c["regente"]))
    try:
        linea = [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2, "precio_offline": 300}]
        en_linea = post_idem(c["client"], "/venta/finalizar", venta(c, linea, [{"metodo_pago_id": efectivo, "valor": 600}], total_esperado=600),
                             c["cajero"])
        assert en_linea.status_code == 409 and codigo(en_linea) == "precios_cambiaron"
        v = datos(post_idem(c["client"], "/venta/finalizar", sin_conexion(c, linea, [{"metodo_pago_id": efectivo, "valor": 600}], total_esperado=600),
                            c["cajero"]))
        assert v["total"] == 600
        with admin_engine.begin() as con:
            assert con.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'caja.venta.precio_sin_conexion' AND entidad_id = :v"),
                               {"v": v["venta_id"]}).scalar() == 1
    finally:
        datos(post(c["client"], "/catalogo/precios", {"producto_id": c["ibu"]["id"], "precios": [{"presentacion_id": unidad["id"], "precio": 300}]},
                   token=c["regente"]))
    # Un reloj descuadrado no pasa
    malo = sin_conexion(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}], [{"metodo_pago_id": efectivo, "valor": 300}], minutos=-60)
    assert "reloj" in error(post_idem(c["client"], "/venta/finalizar", malo, c["cajero"]), 409)


def test_contingencia_desde_la_hora_de_la_venta(caja):
    """ En POS electrónico el documento de una venta sin conexión cuenta las 48 h desde la venta """
    c = caja
    abrir(c)
    with admin_engine.begin() as con:
        empresa = con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()
        hay_rango = con.execute(text("SELECT count(*) FROM numeracion WHERE tipo = 'tiquete_pos' AND empresa_id = :e AND activo"), {"e": empresa}).scalar()
        if not hay_rango:
            sede = con.execute(text("SELECT sede_id FROM caja WHERE id = :c"), {"c": c["caja_id"]}).scalar()
            con.execute(text("INSERT INTO numeracion (id, empresa_id, sede_id, tipo, prefijo, desde, hasta, siguiente, resolucion_numero, resolucion_fecha, "
                             "vigente_hasta, activo) VALUES (:i, :e, :s, 'tiquete_pos', 'PSC', 1, 9000, 1, 'R-1', current_date, current_date + 300, true)"),
                        {"i": str(uuid.uuid4()), "e": empresa, "s": sede})
        con.execute(text("UPDATE config_facturacion SET modo = 'pos_electronico', conector = 'simulado' WHERE empresa_id = :e"), {"e": empresa})
    try:
        bloque = reservas(c, "tiquete_pos")
        assert bloque
        cuerpo = sin_conexion(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1, "precio_offline": 300}],
                              [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300}], minutos=30, total_esperado=300,
                              numero={"reserva_id": bloque[0]["reserva_id"], "numero": bloque[0]["libres"][0]})
        v = datos(post_idem(c["client"], "/venta/finalizar", cuerpo, c["cajero"]))
        d = doc(v["venta_id"])
        assert d["numero"] == bloque[0]["libres"][0] and d["estado"] == "pendiente"
        assert abs((d["en_contingencia_desde"] - datetime.fromisoformat(cuerpo["vendida_en"])).total_seconds()) < 1
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE config_facturacion SET modo = 'basico' WHERE empresa_id = :e"), {"e": empresa})


def test_el_bloque_sigue_entre_turnos(caja):
    """ Cerrar el turno no deja saltos: el bloque de la caja sigue y la numeración continúa en el turno siguiente """
    c = caja
    abrir(c)
    antes = reservas(c)[0]
    for v in datos(post(c["client"], "/venta/abiertas", token=c["cajero"])):
        datos(post(c["client"], "/venta/descartar", {"venta_id": v["id"]}, token=c["cajero"]))
    turno = datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]
    resumen = datos(post(c["client"], "/turno/resumen", {"turno_id": turno["id"]}, token=c["regente"]))
    conteos = [{"metodo_pago_id": m["metodo_pago_id"], "contado": m["esperado"]} for m in resumen["metodos"]]
    datos(post(c["client"], "/turno/cerrar", {"conteos": conteos}, token=c["cajero"]))
    with admin_engine.begin() as con:
        assert con.execute(text("SELECT liberada_en IS NULL FROM reserva_numeracion WHERE id = :r"), {"r": antes["reserva_id"]}).scalar()
    abrir(c)
    despues = reservas(c)[0]
    assert despues["reserva_id"] == antes["reserva_id"] and despues["libres"] == antes["libres"]
    v = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 1}],
                                                               [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 300}]), c["cajero"]))
    assert doc(v["venta_id"])["numero"] == antes["libres"][0]


def test_dos_cajas_la_ultima_unidad(caja):
    """ F2-01 §12 prueba 12: dos cajas cobran la última unidad a la vez; una finaliza y la otra recibe el mensaje de existencia """
    import threading
    from conftest import token_de
    c = caja
    abrir(c)
    sedes = datos(post(c["client"], "/sede/list", token=c["admin"]))
    caja2 = datos(post(c["client"], "/sede/save_caja", {"sede_id": sedes[0]["id"], "nombre": f"Caja carrera {uuid.uuid4().hex[:4]}"}, token=c["admin"]))
    caja2_id = caja2["id"] if isinstance(caja2, dict) and "id" in caja2 else next(
        x["id"] for s in datos(post(c["client"], "/sede/list", token=c["admin"])) for x in s["cajas"] if x["nombre"].startswith("Caja carrera"))
    creada = datos(post(c["client"], "/terminal/create", {"nombre": f"Terminal carrera {uuid.uuid4().hex[:4]}", "tipo": "pc", "caja_id": caja2_id},
                        token=c["admin"]))
    terminal = datos(post(c["client"], "/terminal/emparejar", {"codigo": creada["codigo"]}, token=c["admin"]))
    regente = token_de(c["client"], "regente@lasalud.demo")
    datos(post(c["client"], "/terminal/verificar", {"terminal_id": terminal["terminal_id"], "token": terminal["token"]}, token=regente))
    if not datos(post(c["client"], "/turno/actual", token=regente))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, regente))
    # Un producto con una sola unidad
    opciones = datos(post(c["client"], "/catalogo/opciones", token=c["regente"]))
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(c["client"], "/ubicacion/list", token=c["regente"]))["ubicaciones"]}
    producto = datos(post(c["client"], "/producto/save", {
        "nombre": f"Última unidad {uuid.uuid4().hex[:5]}", "categoria_id": next(x["id"] for x in opciones["categorias"] if x["grupo"] == "cuidado_personal"),
        "presentaciones": [{"nombre": "Unidad", "factor": 1, "precio": 5000, "es_compra": True}]}, token=c["regente"]))
    datos(post_idem(c["client"], "/inventario/carga_inicial", {"lineas": [
        {"producto_id": producto["id"], "ubicacion_id": ubicaciones["GEN"]["id"], "lote": "U-1", "vence_en": "2030-01-01", "cantidad": 1, "costo": 1000}]},
        c["regente"]))
    unidad = producto["presentaciones"][0]["id"]
    resultados = {}

    def cobrar(nombre, token):
        cuerpo = venta(c, [{"presentacion_id": unidad, "cantidad": 1}], [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 5000}])
        resultados[nombre] = post_idem(c["client"], "/venta/finalizar", cuerpo, token)
    hilos = [threading.Thread(target=cobrar, args=(n, t)) for n, t in (("caja1", c["cajero"]), ("caja2", regente))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    estados = sorted(r.status_code for r in resultados.values())
    assert estados == [201, 409], [r.text for r in resultados.values()]
    perdedor = next(r for r in resultados.values() if r.status_code == 409)
    assert codigo(perdedor) == "existencia_insuficiente" and "Ya no hay existencia" in perdedor.json()["message"]
