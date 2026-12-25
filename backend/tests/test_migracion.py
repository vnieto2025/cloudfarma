""" Fase 4, bloque 8 (F4-01): migración asistida, puesta en marcha y medición del piloto """
import base64
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import text
from conftest import post, token_de, ingresar, segundo_paso, empresa_de, enlace_en
from Config.db import admin_engine
from Utils import nit as nits
from Utils.archivos import leer_pesos, pesos_enteros
from Utils.tools import fecha_local
from test_caja import datos, error, post_idem
from test_importacion import ean

HOY = fecha_local()
NIT_PROVEEDOR = "830045119"


def libro(**hojas) -> str:
    """ Con los títulos de la plantilla. Cada hoja: lista de filas """
    from Class.Migracion import CAMPOS, HOJAS
    archivo = Workbook()
    archivo.remove(archivo.active)
    for clave, filas in hojas.items():
        hoja = archivo.create_sheet(HOJAS[clave][0])
        titulos = [t for t, _, _ in CAMPOS[clave].values()]
        hoja.append([f"{t} *" if o else t for t, o, _ in CAMPOS[clave].values()])
        for fila in filas:
            hoja.append([fila.get(c) for c in CAMPOS[clave]])
        assert len(titulos) == len(CAMPOS[clave])
    salida = io.BytesIO()
    archivo.save(salida)
    return base64.b64encode(salida.getvalue()).decode()


def drogueria_completa() -> dict:
    """ Lo que exportaría una droguería pequeña: con decimales, NIT con dígito y ubicaciones en blanco """
    return {
        "proveedores": [{"nit": f"830.045.119-{nits.digito_verificacion(NIT_PROVEEDOR)}", "nombre": "Distribuidora Piloto S.A.S.", "plazo": 30}],
        "clientes": [{"tipo_documento": "CC", "documento": 43111222, "nombre": "Rosa Piloto", "telefono": "3015550101", "cupo": 500000},
                     {"tipo_documento": "NIT", "documento": "811022333", "nombre": "Hogar Piloto S.A.S."}],
        "productos": [
            {"codigo": ean(91001), "nombre": "Naproxeno piloto 250 mg", "principios": "Naproxeno 250 mg", "forma": "tableta", "laboratorio": "Lab Piloto",
             "categoria": "Analgésicos piloto", "tipo_venta": "fórmula", "registro_invima": "INVIMA 2024M-1", "presentacion": "Caja x30", "factor": 30,
             "precio": 27000, "impuesto": "Excluido", "cum": "20012345-1"},
            {"nombre": "Naproxeno piloto 250 mg", "laboratorio": "Lab Piloto", "presentacion": "Tableta", "factor": 1, "precio": 1000},
            {"codigo": ean(91002), "nombre": "Vacuna piloto", "laboratorio": "Lab Piloto", "presentacion": "Ampolla", "factor": 1, "precio": "45.000",
             "refrigerado": "Sí", "temp_min": 2, "temp_max": 8},
            {"codigo": ean(91003), "nombre": "Jabón piloto", "presentacion": "Unidad", "factor": 1, "precio": 8900.5}],
        "inventario": [
            {"codigo": ean(91001), "lote": "np01", "vence": "2028-05-31", "cantidad": "2 cajas + 7 u", "costo": 18000.5},
            {"codigo": ean(91002), "lote": "VC01", "vence": "06/2027", "cantidad": 12, "costo": 30000},
            {"producto": "Jabón piloto", "lote": "JB1", "vence": "31/12/2029", "cantidad": 20, "costo": "5.200"}],
        "por_cobrar": [{"documento": "43.111.222", "numero": "FV-88", "fecha": (HOY - timedelta(days=60)).isoformat(),
                        "vence": (HOY - timedelta(days=30)).isoformat(), "saldo": 120000},
                       {"documento": f"811022333-{nits.digito_verificacion('811022333')}", "numero": "FV-91", "vence": (HOY + timedelta(days=20)).isoformat(),
                        "saldo": "$ 350.000"}],
        "por_pagar": [{"nit": NIT_PROVEEDOR, "factura": "DP-1001", "fecha": HOY - timedelta(days=10), "vence": HOY + timedelta(days=20), "saldo": 1250000}],
        "bancos": [{"nombre": "Ahorros piloto", "banco": "Banco Ejemplo", "tipo": "Ahorros", "numero": "4455", "saldo": 3200000}],
    }


UNIDADES = 67 + 12 + 20
COSTO = round(67 * Decimal("18000.5") / 30) + 12 * 30000 + 20 * 5200


@pytest.fixture(scope="module")
def nueva():
    """ Una droguería recién registrada, como las del piloto: la migración no choca con los datos de ejemplo """
    from fastapi.testclient import TestClient
    from main import app
    from Utils import correo
    client, enviados = TestClient(app), []
    original = correo.enviar
    correo.enviar = lambda para, asunto, texto, *a, **k: enviados.append(texto)
    try:
        numero = "900777" + str(uuid.uuid4().int % 900 + 100)
        admin = f"duena-{numero}@piloto.demo"
        datos(post(client, "/registro/solicitar", {
            "nit": numero, "dv": nits.digito_verificacion(numero), "razon_social": "Droguería Piloto S.A.S.", "nombre_comercial": "Droguería Piloto",
            "sede_nombre": "Sede Única", "admin_nombre": "Dueña Piloto", "admin_correo": admin, "telefono": "3001112233", "acepta_terminos": True}))
        r = datos(post(client, "/registro/completar", {"token": enlace_en(enviados[-1]), "clave": "clave-larga-del-piloto-27"}))
        token = segundo_paso(client, admin, r)["token"]
    finally:
        correo.enviar = original
    return {"client": client, "token": token, "correo": admin, "empresa": empresa_de(admin)[0]}


def revisar(n, hojas, **extra):
    return post(n["client"], "/migracion/revisar", {"archivo": libro(**hojas), "nombre_archivo": "vieja.xlsx", "segundo_plano": False, **extra}, token=n["token"])


def aplicar(n, revision, **extra):
    return post(n["client"], "/migracion/aplicar", {"importacion_id": revision["importacion_id"], "segundo_plano": False, **extra}, token=n["token"])


def uno(sql, **p):
    with admin_engine.connect() as c:
        return c.execute(text(sql), p).first()


def hoja(resultado, clave):
    return next(h for h in resultado["hojas"] if h["clave"] == clave)


def motivos(resultado):
    return {(d["hoja"], d["fila"]): d["motivo"] for d in resultado["detalle"] if d["tipo"] == "Error"}


def crear_nevera(n):
    sede = str(uno("SELECT id FROM sede WHERE empresa_id = :e", e=n["empresa"])[0])
    if not uno("SELECT 1 FROM ubicacion WHERE empresa_id = :e AND condicion = 'refrigerado'", e=n["empresa"]):
        datos(post(n["client"], "/ubicacion/save", {"sede_id": sede, "nombre": "Nevera", "condicion": "refrigerado", "vendible": True,
                                                    "temp_min": 2, "temp_max": 8}, token=n["token"]))


# ---------- Lectura de valores ----------

@pytest.mark.parametrize("escrito, valor", [
    ("1.850.000", 1850000), ("$ 1.850.000", 1850000), ("1850000", 1850000), ("8.900,50", Decimal("8900.50")), ("8900.5", Decimal("8900.5")),
    ("8,900.50", Decimal("8900.50")), ("8900,5", Decimal("8900.5")), ("12.500", 12500), ("-3.000", -3000), ("doce", None), ("", None), ("1.2.3", None), (None, None)])
def test_pesos_con_miles_y_decimales(escrito, valor):
    assert leer_pesos(escrito) == valor


def test_un_decimal_de_excel_no_se_multiplica_por_diez():
    from Class.Importacion import texto
    assert pesos_enteros(texto(8900.5)) == 8901 and pesos_enteros(texto(8900.0)) == 8900 and leer_pesos(texto(1234.567)) == Decimal("1234.57")


# ---------- Migración ----------

def test_plantilla_con_todas_las_hojas_y_vacia_no_carga(nueva):
    r = post(nueva["client"], "/migracion/plantilla", token=nueva["token"])
    contenido = load_workbook(io.BytesIO(r.content))
    assert contenido.sheetnames == ["Léeme", "Proveedores", "Clientes", "Productos", "Inventario", "Por cobrar", "Por pagar", "Bancos", "Totales"]
    vacia = post(nueva["client"], "/migracion/revisar", {"archivo": base64.b64encode(r.content).decode(), "nombre_archivo": "p.xlsx"}, token=nueva["token"])
    assert vacia.status_code == 400 and "no tiene datos" in error(vacia)


def test_revisar_dice_los_errores_de_todas_las_hojas_y_no_guarda_nada(nueva):
    hojas = drogueria_completa()
    hojas["productos"][3]["precio"] = "caro"
    hojas["inventario"][2]["cantidad"] = "muchos"
    hojas["por_cobrar"][0]["documento"] = "999"
    hojas["por_pagar"][0]["vence"] = HOY - timedelta(days=11)
    hojas["proveedores"].append({"nit": f"860001022-{(nits.digito_verificacion('860001022') + 1) % 10}", "nombre": "Dígito malo"})
    antes = uno("SELECT (SELECT count(*) FROM producto WHERE empresa_id = :e), (SELECT count(*) FROM auditoria WHERE empresa_id = :e)", e=nueva["empresa"])
    r = datos(revisar(nueva, hojas))
    m = motivos(r)
    assert "no es un número" in m[("Productos", 5)] and "999" in m[("Por cobrar", 2)] and "Vence antes" in m[("Por pagar", 2)]
    assert "dígito de verificación" in m[("Proveedores", 3)]
    # La nevera aún no existe: el refrigerado no cae en cualquier parte
    assert "No hay una ubicación" in m[("Inventario", 3)]
    # El jabón no entró, así que su lote tampoco
    assert ("Inventario", 4) in m
    assert hoja(r, "inventario")["nuevas"] == 1 and r["con_error"] == 6
    assert uno("SELECT (SELECT count(*) FROM producto WHERE empresa_id = :e), (SELECT count(*) FROM auditoria WHERE empresa_id = :e)", e=nueva["empresa"]) == antes

    reporte = post(nueva["client"], "/migracion/errores", {"importacion_id": r["importacion_id"]}, token=nueva["token"])
    filas = list(load_workbook(io.BytesIO(reporte.content)).active.iter_rows(values_only=True))
    assert filas[0] == ("Hoja", "Fila", "Columna", "Motivo", "Tipo") and {f[0] for f in filas[1:]} >= {"Proveedores", "Productos", "Inventario", "Por cobrar", "Por pagar"}
    # Con errores hay que confirmarlo
    sin_confirmar = aplicar(nueva, r)
    assert sin_confirmar.status_code == 409 and sin_confirmar.json()["data"]["codigo"] == "hay_errores"


def test_migrar_una_drogueria_deja_inventario_cartera_y_bancos_cuadrados(nueva):
    crear_nevera(nueva)
    n, e = nueva, nueva["empresa"]
    hojas = drogueria_completa()
    hojas["totales"] = [{"concepto": "Unidades de inventario", "valor": UNIDADES}, {"concepto": "Inventario a costo", "valor": COSTO},
                        {"concepto": "Por cobrar a clientes", "valor": 470000}, {"concepto": "Por pagar a proveedores", "valor": 1250000},
                        {"concepto": "Saldo en bancos", "valor": "3.200.000"}]
    revision = datos(revisar(n, hojas))
    assert revision["con_error"] == 0, revision["detalle"]
    assert all(c["cuadra"] and c["contra"] == "Sistema anterior" for c in revision["cuadre"]) and len(revision["cuadre"]) == 5, revision["cuadre"]
    assert uno("SELECT count(*) FROM producto WHERE empresa_id = :e", e=e)[0] == 0
    r = datos(aplicar(n, revision))
    assert r["aplicada"] and r["nuevas"] == revision["nuevas"] == 14 and r["cuadre"] == revision["cuadre"]

    # Una fila por presentación: un solo producto que se abre por unidad, y el precio sin el error de los decimales
    assert uno("SELECT p.fraccionable, p.cum, c.factor_unidades, (SELECT count(*) FROM presentacion x WHERE x.producto_id = p.id) FROM producto p "
               "JOIN presentacion c ON c.id = p.presentacion_cerrada_id WHERE p.empresa_id = :e AND p.nombre LIKE 'Naproxeno%'", e=e) == (True, "20012345-1", 30, 2)
    assert uno("SELECT x.precio_base FROM presentacion x JOIN producto p ON p.id = x.producto_id WHERE p.empresa_id = :e AND p.nombre = 'Jabón piloto'", e=e)[0] == 8901
    assert uno("SELECT sum(unidades) FROM existencia WHERE empresa_id = :e", e=e)[0] == UNIDADES
    assert uno("SELECT u.condicion, x.unidades FROM existencia x JOIN ubicacion u ON u.id = x.ubicacion_id JOIN producto p ON p.id = x.producto_id "
               "WHERE p.empresa_id = :e AND p.nombre = 'Vacuna piloto'", e=e) == ("refrigerado", 12)

    creditos = datos(post(n["client"], "/credito/list", token=n["token"]))
    rosa = next(c for c in creditos["creditos"] if c["cliente"] == "Rosa Piloto")
    assert creditos["indicadores"]["cartera"] == 470000 and rosa["estado"] == "en_mora" and rosa["dias_mora"] == 30
    assert rosa["venta"] == "Saldo inicial · FV-88" and rosa["fecha"][:10] == (HOY - timedelta(days=60)).isoformat()
    pagar = datos(post(n["client"], "/cartera/por_pagar", token=n["token"]))
    assert pagar["indicadores"]["por_pagar"] == 1250000 and pagar["indicadores"]["bancos"] == 3200000
    assert pagar["cuentas"][0]["factura"] == "DP-1001" and pagar["cuentas"][0]["saldo_inicial"] and pagar["cuentas"][0]["compra_id"] is None

    # Aplicar dos veces no se puede, y subir el mismo archivo otra vez no repite nada
    assert aplicar(n, revision).status_code == 409
    otra = datos(revisar(n, hojas))
    assert otra["nuevas"] == 0 and otra["con_error"] == 0 and all(c["cuadra"] for c in otra["cuadre"])
    assert sum(h["omitidas"] for h in otra["hojas"]) == 14


def test_los_saldos_iniciales_se_abonan_y_se_pagan(nueva):
    n = nueva
    metodo = next(m for m in datos(post(n["client"], "/metodo_pago/list", token=n["token"])) if m["tipo"] == "transferencia" or m["nombre"] == "Nequi")
    credito = next(c for c in datos(post(n["client"], "/credito/list", {"q": "FV-88"}, token=n["token"]))["creditos"])
    r = datos(post_idem(n["client"], "/credito/abonar", {"credito_id": credito["id"], "valor": 20000, "metodo_pago_id": metodo["id"], "referencia": "123"}, n["token"]))
    assert r["saldo"] == 100000 and "Saldo inicial · FV-88" in r["comprobante"]["texto"]
    detalle = datos(post(n["client"], "/credito/get", {"credito_id": credito["id"]}, token=n["token"]))
    assert detalle["venta"]["id"] is None and detalle["venta"]["numero"] == "Saldo inicial · FV-88" and detalle["saldo"] == 100000
    cuenta = datos(post(n["client"], "/cartera/por_pagar", {"q": "DP-1001"}, token=n["token"]))["cuentas"][0]
    banco = datos(post(n["client"], "/cartera/bancos", token=n["token"]))["cuentas"][0]
    soporte = {"archivo": base64.b64encode(b"%PDF-1.4 prueba").decode()}
    pago = datos(post_idem(n["client"], "/cartera/pagar", {"cuenta_id": cuenta["id"], "cuenta_bancaria_id": banco["id"], "valor": 250000, "soporte": soporte}, n["token"]))
    assert pago["saldo"] == 1000000 and pago["saldo_banco"] == 2950000
    assert datos(post(n["client"], "/cartera/cuenta", {"cuenta_id": cuenta["id"]}, token=n["token"]))["factura"] == "DP-1001"
    # El tablero los muestra entre los próximos cobros sin tropezar con la venta que no existe
    tablero = datos(post(n["client"], "/tablero/resumen", {"recalcular": True}, token=n["token"]))
    assert any(p["tipo"] == "cobro" and "Rosa Piloto" in p["titulo"] for p in tablero["proximos"])


def test_corregir_y_volver_a_subir_carga_solo_lo_que_falta(nueva):
    n = nueva
    producto = {"codigo": ean(91010), "nombre": "Crema piloto", "presentacion": "Tubo", "factor": 1, "precio": 12000}
    malo = {"codigo": ean(91011), "nombre": "Gel piloto", "presentacion": "Tubo", "factor": "dos", "precio": 9000}
    hojas = {"productos": [producto, malo, {**producto, "codigo": None, "presentacion": "Caja x12", "factor": "x"}],
             "inventario": [{"codigo": ean(91010), "lote": "C1", "vence": "2028-01-31", "cantidad": 5}]}
    r = datos(revisar(n, hojas))
    # Una presentación mala detiene el producto completo: no queda a medias
    assert "otra presentación" in motivos(r)[("Productos", 2)] and r["nuevas"] == 0
    hojas["productos"][2]["factor"] = 12
    revision = datos(revisar(n, hojas))
    r = datos(aplicar(n, revision, con_errores=True))
    assert hoja(r, "productos") | {"avisos": 0} == {"clave": "productos", "nombre": "Productos", "filas": 3, "nuevas": 2, "omitidas": 0, "con_error": 1, "avisos": 0}
    hojas["productos"][1]["factor"] = 1
    hojas["inventario"].append({"codigo": ean(91011), "lote": "G1", "vence": "2028-01-31", "cantidad": 3})
    r = datos(aplicar(n, datos(revisar(n, hojas))))
    assert (hoja(r, "productos")["nuevas"], hoja(r, "productos")["omitidas"]) == (1, 2)
    assert (hoja(r, "inventario")["nuevas"], hoja(r, "inventario")["omitidas"]) == (1, 1)


def test_cuadre_avisa_la_diferencia_con_el_sistema_anterior(nueva):
    r = datos(revisar(nueva, {"bancos": [{"nombre": "Corriente piloto", "tipo": "corriente", "saldo": 100000}],
                              "totales": [{"concepto": "Saldo en bancos", "valor": 3500000}]}))
    fila = next(c for c in r["cuadre"] if c["clave"] == "bancos")
    assert (fila["esperado"], fila["cargado"], fila["diferencia"], fila["cuadra"]) == (3500000, 3300000, -200000, False)


def test_una_falla_inesperada_no_deja_nada(nueva, monkeypatch):
    from Class.Migracion import Carga
    n = nueva
    revision = datos(revisar(n, {"clientes": [{"documento": "71999888", "nombre": "No Debe Quedar"}], "bancos": [{"nombre": "Otra", "saldo": 5}]}))
    monkeypatch.setattr(Carga, "bancos", lambda *a: 1 / 0)
    assert aplicar(n, revision).status_code == 500
    assert not uno("SELECT 1 FROM cliente WHERE empresa_id = :e AND documento = '71999888'", e=n["empresa"])
    monkeypatch.undo()
    assert datos(aplicar(n, revision))["nuevas"] == 2


def test_migracion_en_segundo_plano_y_archivo_cifrado(nueva):
    import time
    from Utils.formulas import PRIVADO_DIR
    n = nueva
    r = post(n["client"], "/migracion/revisar", {"archivo": libro(clientes=[{"documento": "71999777", "nombre": "Cliente Hilo"}]), "nombre_archivo": "h.xlsx"}, token=n["token"])
    assert r.status_code == 202
    for _ in range(100):
        estado = datos(post(n["client"], "/migracion/estado", {"importacion_id": r.json()["data"]["importacion_id"]}, token=n["token"]))
        if not estado["trabajo"]:
            break
        time.sleep(0.1)
    assert estado["resultado"]["code"] == 200 and estado["resultado"]["data"]["nuevas"] == 1
    ruta = uno("SELECT archivo_url FROM importacion WHERE id = :i", i=r.json()["data"]["importacion_id"])[0]
    assert b"PK" != (PRIVADO_DIR / ruta).read_bytes()[:2]
    assert n["client"].get(f"/media/{ruta}").status_code == 404


def test_solo_el_administrador_migra(client):
    regente = token_de(client, "regente@lasalud.demo")
    for ruta in ("/migracion/plantilla", "/migracion/list", "/puesta_en_marcha/estado"):
        assert post(client, ruta, token=regente).status_code == 403


# ---------- Puesta en marcha ----------

def test_puesta_en_marcha_se_revisa_contra_los_datos(nueva):
    n = nueva

    def estado():
        return datos(post(n["client"], "/puesta_en_marcha/estado", token=n["token"]))
    inicial = estado()
    pasos = {p["clave"]: p for p in inicial["pasos"]}
    assert pasos["catalogo"]["listo"] and pasos["inventario"]["listo"] and pasos["dos_pasos"]["listo"] and pasos["clientes"]["listo"]
    assert not pasos["usuarios"]["listo"] and not pasos["terminales"]["listo"] and not pasos["sedes"]["listo"]
    r = post(n["client"], "/puesta_en_marcha/iniciar", token=n["token"])
    assert "Usuarios y roles" in error(r, 409)
    # Lo obligatorio no se omite; lo opcional sí, y se puede devolver
    assert post(n["client"], "/puesta_en_marcha/marcar", {"clave": "usuarios", "no_aplica": True}, token=n["token"]).status_code == 400
    con = datos(post(n["client"], "/puesta_en_marcha/marcar", {"clave": "temperatura", "no_aplica": True}, token=n["token"]))
    assert con["listos"] == inicial["listos"] + 1
    assert datos(post(n["client"], "/puesta_en_marcha/marcar", {"clave": "temperatura", "no_aplica": False}, token=n["token"]))["listos"] == inicial["listos"]


def test_el_proveedor_simulado_no_sirve_para_arrancar(client):
    admin = token_de(client, "admin@lasalud.demo")
    empresa = empresa_de("admin@lasalud.demo")[0]
    antes = uno("SELECT modo, conector FROM config_facturacion WHERE empresa_id = :e", e=empresa)
    with admin_engine.begin() as c:
        c.execute(text("UPDATE config_facturacion SET modo = 'pos_electronico', conector = 'simulado' WHERE empresa_id = :e"), {"e": empresa})
    try:
        pasos = {p["clave"]: p for p in datos(post(client, "/puesta_en_marcha/estado", token=admin))["pasos"]}
        assert not pasos["facturacion"]["listo"] and "simulado" in pasos["facturacion"]["detalle"]
    finally:
        with admin_engine.begin() as c:
            c.execute(text("UPDATE config_facturacion SET modo = :m, conector = :k WHERE empresa_id = :e"), {"m": antes[0], "k": antes[1], "e": empresa})
