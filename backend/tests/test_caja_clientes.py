""" Fase 2 · bloque 3: cliente en la caja (F4, F2-01 §5), datos según el documento, lista de precios del cliente,
    venta perdida y "Código no encontrado" (F2-01 §2.4) """
import uuid
import pytest
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from Utils.nit import digito_verificacion
from Utils.clientes import faltantes
from test_caja import caja, datos, error, codigo, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)


def turno_abierto(c):
    if not datos(post(c["client"], "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(c["client"], "/turno/abrir", {"base": 0}, c["cajero"]))


def empresa_id(c):
    with admin_engine.begin() as con:
        return con.execute(text("SELECT empresa_id FROM metodo_pago WHERE id = :m"), {"m": c["metodos"]["Efectivo"]}).scalar()


def poner_modo(c, modo):
    conector = None if modo == "basico" else "simulado"
    with admin_engine.begin() as con:
        con.execute(text("UPDATE config_facturacion SET modo = :m, conector = :c WHERE empresa_id = :e"), {"m": modo, "c": conector, "e": empresa_id(c)})


def nit_nuevo():
    base = str(800000000 + uuid.uuid4().int % 99999999)
    return base, digito_verificacion(base)


# ---------- Regla de campos (la misma está en la caja) ----------

def test_campos_obligatorios_por_documento():
    persona = {"tipo_persona": "natural", "tipo_documento": "CC", "documento": "52381904", "nombre": "María"}
    assert faltantes(persona, "comprobante_interno") == [] and faltantes(persona, "tiquete_pos") == []
    assert faltantes(persona, "factura") == ["correo", "direccion", "municipio", "responsabilidad_fiscal"]
    empresa = {**persona, "tipo_persona": "juridica", "tipo_documento": "NIT", "documento": "900482117"}
    assert "dv" in faltantes(empresa, "factura")
    assert faltantes(None, "factura") == []


# ---------- Crear y buscar desde la caja ----------

def test_cliente_desde_la_caja_con_dv_y_autorizaciones(caja):
    c = caja
    nit, dv = nit_nuevo()
    base = {"tipo_persona": "juridica", "tipo_documento": "NIT", "documento": f"{nit[:3]}.{nit[3:6]}.{nit[6:]}", "nombre": "Clínica de Prueba S.A.S.",
            "correo": "Facturas@Clinica.co", "telefono": "604 448 2210", "autoriza_comprobante": True, "autoriza_promociones": False}
    # DV equivocado: se dice cuál es
    assert "dígito de verificación" in error(post(c["client"], "/cliente/save", {**base, "dv": (dv + 1) % 10}, token=c["cajero"]))
    # Sin DV: se calcula; el documento se guarda sin puntos y el correo en minúscula
    cliente = datos(post(c["client"], "/cliente/save", base, token=c["cajero"]))
    assert cliente["documento"] == nit and cliente["dv"] == dv and cliente["correo"] == "facturas@clinica.co" and cliente["telefono"] == "6044482210"
    assert cliente["autoriza_comprobante"] and not cliente["autoriza_promociones"]
    assert set(cliente["faltan_factura"]) == {"direccion", "municipio", "responsabilidad_fiscal"}
    # Mismo documento: no se duplica
    r = post(c["client"], "/cliente/save", base, token=c["cajero"])
    assert r.status_code == 409 and codigo(r) == "cliente_repetido"
    # Persona jurídica con cédula: no
    assert "NIT" in error(post(c["client"], "/cliente/save", {**base, "tipo_documento": "CC", "documento": "123456"}, token=c["cajero"]))
    # Cambiar una autorización crea una fila nueva y no borra la anterior (RN-CLI-02)
    datos(post(c["client"], "/cliente/save", {**base, "cliente_id": cliente["id"], "autoriza_promociones": True}, token=c["cajero"]))
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT finalidad, otorgada, canal, terminal_id IS NOT NULL FROM autorizacion_datos WHERE cliente_id = :c "
                                 "ORDER BY creado_en, id"), {"c": cliente["id"]}).all()
        assert [tuple(f) for f in filas] == [("comprobante", True, "caja", True), ("promociones", False, "caja", True),
                                             ("promociones", True, "caja", True)]
        # Evidencia inmutable
        with pytest.raises(Exception):
            con.execute(text("UPDATE autorizacion_datos SET otorgada = false WHERE cliente_id = :c"), {"c": cliente["id"]})
    # Buscar con puntos y espacios, como lo escribe el cajero
    hallados = datos(post(c["client"], "/cliente/buscar", {"documento": f"{nit[:3]} {nit[3:6]}.{nit[6:]}"}, token=c["cajero"]))["clientes"]
    assert [h["id"] for h in hallados] == [cliente["id"]] and hallados[0]["autoriza_promociones"]
    # Quedó en la auditoría
    with admin_engine.begin() as con:
        acciones = {f[0] for f in con.execute(text("SELECT accion FROM auditoria WHERE entidad_id = :c"), {"c": cliente["id"]}).all()}
    assert acciones >= {"cliente.crear", "cliente.editar"}


def test_cliente_demo_y_bodega_sin_permiso(caja):
    c = caja
    maria = datos(post(c["client"], "/cliente/buscar", {"documento": "52.381.904"}, token=c["cajero"]))["clientes"]
    assert maria and maria[0]["nombre"] == "María Rodríguez Pérez" and maria[0]["lista"] == "Adulto mayor"
    from conftest import token_de
    bodega = token_de(c["client"], "bodega@lasalud.demo")
    assert post(c["client"], "/cliente/buscar", {"documento": "52381904"}, token=bodega).status_code == 403
    # Otra droguería no ve los clientes de La Salud (RLS)
    otra = token_de(c["client"], "admin@sanjorge.demo")
    assert datos(post(c["client"], "/cliente/buscar", {"documento": "52381904"}, token=otra))["clientes"] == []


# ---------- La venta con cliente ----------

def test_lista_del_cliente_y_cliente_en_el_comprobante(caja):
    c = caja
    turno_abierto(c)
    maria = datos(post(c["client"], "/cliente/buscar", {"documento": "52381904"}, token=c["cajero"]))["clientes"][0]
    # Precio de la lista: el producto de la prueba no tiene precio en "Adulto mayor" → usa el precio base
    r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["pres"]["Unidad"], "cantidad": 2}],
                                                               [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 600}],
                                                               cliente_id=maria["id"], lista_precios_id=maria["lista_precios_id"]), c["cajero"]))
    comprobante = datos(post(c["client"], "/venta/comprobante", {"venta_id": r["venta_id"]}, token=c["cajero"]))
    assert comprobante["cliente"] == {"nombre": "María Rodríguez Pérez", "tipo_documento": "CC", "documento": "****1904"}
    assert "Cliente: María Rodríguez Pérez" in comprobante["texto"]
    ficha = datos(post(c["client"], "/cliente/get", {"cliente_id": maria["id"]}, token=c["cajero"]))
    assert ficha["ultima_compra"]["total"] == 600 and ficha["compras"] >= 1


def test_cruzar_el_tope_pos_exige_los_datos_del_cliente(caja):
    """ F2-01 §12 prueba 4 en el servidor: en modo POS, al pasar 5 UVT sale factura y se exigen los datos del adquirente """
    c = caja
    turno_abierto(c)
    poner_modo(c, "pos_electronico")
    try:
        grande = [{"presentacion_id": c["tubo"], "cantidad": 7}]  # 7 × 38.500 = 269.500 > 5 UVT (261.870)
        pago = [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 269500}]
        r = post_idem(c["client"], "/venta/finalizar", venta(c, grande, pago), c["cajero"])
        assert r.status_code == 409 and codigo(r) == "faltan_datos_cliente", r.text
        nit, dv = nit_nuevo()
        incompleto = datos(post(c["client"], "/cliente/save", {"tipo_persona": "juridica", "tipo_documento": "NIT", "documento": nit,
                                                               "nombre": "Hogar de Prueba S.A.S.", "direccion": "Cra 43 # 12-50"}, token=c["cajero"]))
        r = post_idem(c["client"], "/venta/finalizar", venta(c, grande, pago, cliente_id=incompleto["id"]), c["cajero"])
        assert r.status_code == 409 and "correo" in r.json()["message"] and "municipio" in r.json()["message"]
        # Nada se movió con los intentos fallidos
        completo = datos(post(c["client"], "/cliente/save", {**{k: incompleto[k] for k in ("tipo_persona", "tipo_documento", "documento", "nombre",
                                                                                          "direccion")},
                                                             "cliente_id": incompleto["id"], "correo": "compras@hogar.co", "municipio": "Medellín",
                                                             "responsabilidad_fiscal": "R-99-PN"}, token=c["cajero"]))
        assert completo["faltan_factura"] == []
        hecha = datos(post_idem(c["client"], "/venta/finalizar", venta(c, grande, pago, cliente_id=completo["id"]), c["cajero"]))
        assert hecha["documento"]["tipo"] == "factura"
        # Bajo el tope sale tiquete POS sin pedir nada
        chica = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 1}],
                                                                       [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 38500}]), c["cajero"]))
        assert chica["documento"]["tipo"] == "tiquete_pos"
        # Modo factura electrónica: sin cliente sale a consumidor final
        poner_modo(c, "factura_electronica")
        final = datos(post_idem(c["client"], "/venta/finalizar", venta(c, [{"presentacion_id": c["tubo"], "cantidad": 1}],
                                                                       [{"metodo_pago_id": c["metodos"]["Efectivo"], "valor": 38500}]), c["cajero"]))
        assert final["documento"]["tipo"] == "factura"
    finally:
        poner_modo(c, "basico")


# ---------- Venta perdida y código no encontrado ----------

def test_venta_perdida(caja):
    c = caja
    r = datos(post(c["client"], "/caja/venta_perdida", {"producto_id": c["ibu"]["id"], "presentacion_id": c["pres"]["Caja x50"], "cantidad": 2,
                                                        "resultado": "nada"}, token=c["cajero"]))
    assert r["unidades"] == 100
    assert "equivalente" in error(post(c["client"], "/caja/venta_perdida", {"producto_id": c["ibu"]["id"], "resultado": "equivalente"},
                                       token=c["cajero"]))
    datos(post(c["client"], "/caja/venta_perdida", {"producto_id": c["ibu"]["id"], "resultado": "equivalente", "equivalente_id": c["solar"]["id"]},
               token=c["cajero"]))
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT resultado, unidades FROM venta_perdida WHERE producto_id = :p ORDER BY creado_en"),
                            {"p": c["ibu"]["id"]}).all()
    assert [tuple(f) for f in filas] == [("nada", 100), ("equivalente", 1)]


def test_asignar_codigo_no_encontrado(caja):
    c = caja
    nuevo = "77" + str(uuid.uuid4().int)[:11]
    from Utils.codigos import clasificar
    nuevo = nuevo if not clasificar(nuevo)[1] else "INT-" + nuevo
    cuerpo = {"presentacion_id": c["pres"]["Blíster x10"], "codigo": nuevo}
    # El cajero no edita el catálogo
    assert post(c["client"], "/producto/agregar_codigo", cuerpo, token=c["cajero"]).status_code == 403
    r = datos(post(c["client"], "/producto/agregar_codigo", cuerpo, token=c["regente"]))
    assert r["presentacion_id"] == c["pres"]["Blíster x10"]
    resuelto = datos(post(c["client"], "/producto/resolver_codigo", {"codigo": r["codigo"]}, token=c["cajero"]))
    assert resuelto["origen"] == "propio" and resuelto["presentacion"]["id"] == c["pres"]["Blíster x10"]
    # Los códigos que ya tenía siguen activos y el nuevo llega a la caja
    cat = datos(post(c["client"], "/caja/catalogo", token=c["cajero"]))
    ibu = next(p for p in cat["productos"] if p["id"] == c["ibu"]["id"])
    blister = next(p for p in ibu["presentaciones"] if p["id"] == c["pres"]["Blíster x10"])
    assert r["codigo"] in blister["codigos"]
    assert "ya es de esta presentación" in error(post(c["client"], "/producto/agregar_codigo", cuerpo, token=c["regente"]))
