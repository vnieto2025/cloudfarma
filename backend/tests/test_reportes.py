""" Fase 4, bloque 5 (F4-01): reportes esenciales (11-13, boceto 23) con datos sembrados conocidos """
import io
import uuid
from datetime import timedelta
import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from conftest import post, token_de, empresa_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils.reportes import REPORTES
from Class.Reportes import formato
from test_caja import caja, datos, error, post_idem, autorizar, venta  # noqa: F401 (fixture compartida)
from test_caja_formulas import pago

HOY = fecha_local()
# Un día sin otras ventas: las cifras del reporte son exactamente las sembradas aquí
DIA = HOY - timedelta(days=200)


def st(r):
    return r.status_code


@pytest.fixture(scope="module")
def rp(caja):
    c = caja
    client, regente = c["client"], c["regente"]
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {x["grupo"]: x["id"] for x in opciones["categorias"]}
    excluido = next(i["id"] for i in opciones["impuestos"] if i["nombre"] == "Excluido")
    ubicaciones = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}

    def producto(nombre, presentaciones, **extra):
        return datos(post(client, "/producto/save", {
            "nombre": f"{nombre} {uuid.uuid4().hex[:5]}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta",
            "registro_invima": "INVIMA REP", "impuesto_id": excluido,
            "principios": [{"nombre": nombre.split()[0], "valor": 500, "unidad": "mg"}], "unidad_minima": "tableta", "presentaciones": presentaciones,
            **extra}, token=regente))

    aceta = producto("Acetaminofén reportes", [{"nombre": "Caja x10", "factor": 10, "precio": 10000, "es_compra": True, "cerrada": True},
                                               {"nombre": "Unidad", "factor": 1, "precio": 1200}], fraccionable=True)
    vence = producto("Sales de rehidratación reportes", [{"nombre": "Sobre", "factor": 1, "precio": 900, "es_compra": True}])
    pres = lambda p, n: next(x["id"] for x in p["presentaciones"] if x["nombre"] == n)  # noqa: E731
    gen = ubicaciones["GEN"]["id"]
    # 100 tabletas a $5.000 la caja x10: $500 por tableta. 7 sobres a $300 que vencen en 10 días
    datos(post_idem(client, "/inventario/carga_inicial", {"lineas": [
        {"producto_id": aceta["id"], "ubicacion_id": gen, "lote": "RP-1", "vence_en": str(HOY + timedelta(days=400)), "cantidad": 100,
         "costo": 5000, "costo_presentacion_id": pres(aceta, "Caja x10")},
        {"producto_id": vence["id"], "ubicacion_id": gen, "lote": "RP-V", "vence_en": str(HOY + timedelta(days=10)), "cantidad": 7, "costo": 300},
    ]}, regente))
    if not datos(post(client, "/turno/actual", token=c["cajero"]))["turno"]:
        datos(post_idem(client, "/turno/abrir", {"base": 0}, c["cajero"]))

    def vender(lineas):
        cot = datos(post(client, "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
        return datos(post_idem(client, "/venta/finalizar", venta(c, lineas, pago(c, cot["total"])), c["cajero"]))

    v1 = vender([{"presentacion_id": pres(aceta, "Caja x10"), "cantidad": 2}])
    v2 = vender([{"presentacion_id": pres(aceta, "Unidad"), "cantidad": 3}])
    v3 = vender([{"presentacion_id": pres(aceta, "Caja x10"), "cantidad": 1}])
    # Se devuelve una tableta de la segunda venta, no apta: entra y sale como merma
    linea = datos(post(client, "/devolucion/buscar", {"venta_id": v2["venta_id"]}, token=c["cajero"]))["lineas"][0]
    cuerpo = {"venta_id": v2["venta_id"], "motivo": "desistio", "lineas": [{"venta_linea_id": linea["id"], "unidades": 1, "apto": False}]}
    token = autorizar(client, c["cajero"], "caja.devolucion", "venta", v2["venta_id"])
    devolucion = datos(post_idem(client, "/devolucion/confirmar", cuerpo, c["cajero"], autorizacion=token))
    with admin_engine.begin() as cx:
        cx.execute(text("UPDATE venta SET finalizada_en = CAST(:f AS timestamptz) WHERE id = ANY(CAST(:ids AS uuid[]))"),
                   {"f": f"{DIA} 10:15-05", "ids": [v1["venta_id"], v2["venta_id"]]})
        cx.execute(text("UPDATE venta SET finalizada_en = CAST(:f AS timestamptz) WHERE id = :v"), {"f": f"{DIA} 15:40-05", "v": v3["venta_id"]})
        cx.execute(text("ALTER TABLE devolucion DISABLE TRIGGER USER"))
        cx.execute(text("UPDATE devolucion SET creado_en = CAST(:f AS timestamptz) WHERE id = :d"),
                   {"f": f"{DIA} 11:00-05", "d": devolucion["devolucion_id"]})
        cx.execute(text("ALTER TABLE devolucion ENABLE TRIGGER USER"))
    return {**c, "aceta": aceta, "vence": vence, "pres": pres}


def correr(c, clave, token=None, **filtros):
    return datos(post(c["client"], "/reportes/ejecutar", {"clave": clave, **filtros}, token=token or c["regente"]))


def del_dia(c, clave, token=None, **filtros):
    return correr(c, clave, token, desde=str(DIA), hasta=str(DIA), **filtros)


@pytest.fixture
def cajero_con_reportes(rp):
    """ El cajero con reportes.ver y reportes.exportar en su rol (sin ver.costos ni reportes.todos) """
    with admin_engine.begin() as cx:
        roles = cx.execute(text("""SELECT r.id, r.empresa_id FROM rol r JOIN usuario_rol ur ON ur.rol_id = r.id JOIN usuario u ON u.id = ur.usuario_id
                                   WHERE u.correo = 'cajero@lasalud.demo'""")).all()
        for rol_id, empresa_id in roles:
            for permiso in ("reportes.ver", "reportes.exportar"):
                cx.execute(text("INSERT INTO rol_permiso (empresa_id, rol_id, permiso, modo) VALUES (:e, :r, :p, 'directo') ON CONFLICT DO NOTHING"),
                           {"e": empresa_id, "r": rol_id, "p": permiso})
    yield rp
    with admin_engine.begin() as cx:
        for rol_id, _ in roles:
            cx.execute(text("DELETE FROM rol_permiso WHERE rol_id = :r AND permiso IN ('reportes.ver', 'reportes.exportar')"), {"r": rol_id})


def test_formato_de_celdas():
    assert formato(1234567, "dinero") == "$ 1.234.567" and formato(-500, "dinero") == "-$ 500"
    assert formato(262.5, "dinero") == "$ 262,50" and formato(37.2, "porcentaje") == "37,2 %" and formato(None, "dinero") == ""
    # Todo reporte del motor tiene columnas; los enlaces llevan una ruta
    assert all(r.get("columnas") or r.get("ruta") for r in REPORTES.values())


def test_ventas_por_producto_periodo_hora_y_pago_cuadran(rp):
    c = rp
    prod = del_dia(c, "ventas_producto", producto_id=c["aceta"]["id"])
    assert len(prod["filas"]) == 1
    fila = prod["filas"][0]
    # 20 + 3 + 10 tabletas menos la devuelta; $20.000 + $3.600 + $10.000 menos $1.200
    assert fila["ventas"] == 3 and fila["unidades"] == 32 and fila["neto"] == 32400 and fila["participacion"] == 100.0
    assert prod["totales"]["neto"] == 32400 and prod["totales"]["nombre"] == "Total"
    periodo = del_dia(c, "ventas_periodo")
    assert [(f["ventas"], f["vendido"], f["devuelto"], f["neto"]) for f in periodo["filas"]] == [(3, 33600, 1200, 32400)]
    assert periodo["filas"][0]["ticket"] == 11200 and periodo["resumen"][0]["valor"] == 32400
    hora = del_dia(c, "ventas_hora")
    assert [(f["hora"], f["ventas"], f["vendido"]) for f in hora["filas"]] == [("10:00 a 10:59", 2, 23600), ("15:00 a 15:59", 1, 10000)]
    pagos = del_dia(c, "ventas_forma_pago")
    efectivo = next(f for f in pagos["filas"] if f["metodo"] == "Efectivo")
    assert efectivo["recibido"] == 33600 and efectivo["devuelto"] == 1200 and efectivo["neto"] == 32400
    dev = del_dia(c, "devoluciones")
    assert [(f["tipo"], f["total"], f["motivo"]) for f in dev["filas"]] == [("Devolución", 1200, "Cliente desistió")]
    cajeros = del_dia(c, "ventas_cajero")
    assert [(f["ventas"], f["vendido"], f["devuelto"], f["neto"]) for f in cajeros["filas"]] == [(3, 33600, 1200, 32400)]
    mas = del_dia(c, "mas_vendidos", orden="unidades")
    assert mas["filas"][0]["posicion"] == 1 and mas["filas"][0]["unidades"] == 32


def test_margen_inventario_y_vencimientos(rp):
    c = rp
    margen = del_dia(c, "margen", producto_id=c["aceta"]["id"])
    fila = margen["filas"][0]
    # Costo de lo que quedó vendido: 32 tabletas a $500
    assert fila["neto"] == 32400 and fila["costo"] == 16000 and fila["utilidad"] == 16400 and fila["margen"] == 50.6 and fila["sin_costo"] == 0
    resultados = {f["concepto"]: f["valor"] for f in del_dia(c, "resultados")["filas"]}
    assert resultados["Ventas sin IVA (menos devoluciones)"] == 32400 and resultados["Utilidad bruta"] == 16400
    existencias = correr(c, "existencias", producto_id=c["aceta"]["id"])["filas"]
    # 100 − 33 vendidas; la devuelta no apta entró y salió como merma
    assert [(f["unidades"], f["costo_unitario"], f["valor_costo"]) for f in existencias] == [(67, 500.0, 33500)]
    mermas = correr(c, "mermas", producto_id=c["aceta"]["id"])["filas"]
    assert [(f["tipo"], f["unidades"], f["costo_total"]) for f in mermas] == [("Merma", 1, 500)]
    vencen = correr(c, "vencimientos", dias=30, producto_id=c["vence"]["id"])["filas"]
    assert [(f["lote"], f["dias"], f["unidades"], f["valor_costo"]) for f in vencen] == [("RP-V", 10, 7, 2100)]
    assert vencen[0]["estado"].startswith("Vence en")
    rotacion = correr(c, "rotacion", desde=str(DIA), hasta=str(DIA), producto_id=c["aceta"]["id"])["filas"]
    assert rotacion[0]["vendidas"] == 32 and rotacion[0]["existencia"] == 67 and rotacion[0]["promedio_diario"] == 32.0


def test_ventas_perdidas_con_equivalencia(rp):
    c = rp
    for resultado, extra in (("nada", {}), ("equivalente", {"equivalente_id": c["vence"]["id"]}), ("equivalente", {"equivalente_id": c["vence"]["id"]})):
        datos(post(c["client"], "/caja/venta_perdida", {"producto_id": c["aceta"]["id"], "resultado": resultado, **extra}, token=c["cajero"]))
    fila = correr(c, "ventas_perdidas", producto_id=c["aceta"]["id"])["filas"][0]
    assert (fila["registros"], fila["equivalente"], fila["nada"], fila["recuperado"]) == (3, 2, 1, 66.7)
    assert fila["equivalente_frecuente"] == c["vence"]["nombre"] and fila["existencia"] == 67


def test_sin_ver_costos_no_llegan_costos_ni_en_el_excel(cajero_con_reportes):
    c = cajero_con_reportes
    catalogo = datos(post(c["client"], "/reportes/catalogo", token=c["cajero"]))
    claves = {r["clave"] for r in catalogo["reportes"]}
    assert "existencias" in claves and "margen" not in claves and "resultados" not in claves and "evolucion_costos" not in claves
    assert not catalogo["todos_los_usuarios"] and [u["nombre"] for u in catalogo["usuarios"]] == [catalogo["usuarios"][0]["nombre"]]
    existencias = correr(c, "existencias", token=c["cajero"], producto_id=c["aceta"]["id"])
    assert {col["clave"] for col in existencias["columnas"]}.isdisjoint({"costo_unitario", "valor_costo"})
    assert all("valor_costo" not in f for f in existencias["filas"])
    r = post(c["client"], "/reportes/exportar", {"clave": "existencias", "formato": "xlsx", "producto_id": c["aceta"]["id"]}, token=c["cajero"])
    assert st(r) == 200
    hoja = load_workbook(io.BytesIO(r.content)).active
    titulos = [celda.value for celda in hoja[1]]
    assert "Producto" in titulos and "Valor a costo" not in titulos and "Costo unitario" not in titulos
    assert st(post(c["client"], "/reportes/ejecutar", {"clave": "margen"}, token=c["cajero"])) == 403


def test_el_cajero_no_abre_reportes_de_otros_cajeros(cajero_con_reportes):
    c = cajero_con_reportes
    yo = datos(post(c["client"], "/reportes/catalogo", token=c["cajero"]))["usuarios"][0]["id"]
    otro = next(u["id"] for u in datos(post(c["client"], "/reportes/catalogo", token=c["regente"]))["usuarios"] if u["id"] != yo)
    r = post(c["client"], "/reportes/ejecutar", {"clave": "ventas_cajero", "usuario_id": otro}, token=c["cajero"])
    assert st(r) == 403 and "propias" in error(r, 403)
    propias = del_dia(c, "ventas_cajero", token=c["cajero"])
    assert len(propias["filas"]) == 1 and propias["filas"][0]["ventas"] == 3
    # Los cierres también: solo los suyos aunque no mande el filtro
    assert "Usuario:" in correr(c, "cierres", token=c["cajero"])["descripcion"]


def test_excel_y_pdf_tienen_las_filas_de_la_pantalla(rp):
    c = rp
    filtros = {"clave": "ventas_producto", "desde": str(DIA), "hasta": str(HOY)}
    pantalla = datos(post(c["client"], "/reportes/ejecutar", filtros, token=c["regente"]))
    r = post(c["client"], "/reportes/exportar", {**filtros, "formato": "xlsx"}, token=c["regente"])
    hoja = load_workbook(io.BytesIO(r.content)).active
    filas = list(hoja.iter_rows(values_only=True))
    # Títulos, las filas y el total
    assert len(filas) == len(pantalla["filas"]) + 2 and filas[-1][0] == "Total"
    assert [f[0] for f in filas[1:-1]] == [f["nombre"] for f in pantalla["filas"]]
    pdf = post(c["client"], "/reportes/exportar", {**filtros, "formato": "pdf"}, token=c["regente"])
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert c["aceta"]["nombre"].encode("cp1252") in pdf.content and b"Total" in pdf.content
    with admin_engine.begin() as cx:
        assert cx.execute(text("SELECT count(*) FROM auditoria WHERE accion = 'reportes.exportar'")).scalar() >= 2


def test_el_contador_ve_lo_de_su_permiso(rp):
    c = rp
    empresa = empresa_de("admin@lasalud.demo")[0]
    contador = token_de(c["client"], "contador@demo.co", empresa_id=empresa)
    catalogo = datos(post(c["client"], "/reportes/catalogo", token=contador))
    claves = {r["clave"] for r in catalogo["reportes"]}
    # Sin datos de pacientes (libro de controlados) ni auditoría; sí costos y márgenes
    assert {"margen", "ventas_cajero", "sismed", "temperatura"} <= claves and not {"libro_controlados", "auditoria"} & claves
    assert catalogo["todos_los_usuarios"]
    assert del_dia(c, "ventas_cajero", token=contador)["filas"][0]["neto"] == 32400


def test_filtros_y_favoritos(rp):
    c = rp
    cliente, regente = c["client"], c["regente"]
    assert "posterior" in error(post(cliente, "/reportes/ejecutar", {"clave": "ventas_hora", "desde": str(HOY), "hasta": str(DIA)}, token=regente))
    assert "366" in error(post(cliente, "/reportes/ejecutar", {"clave": "ventas_hora", "desde": str(HOY - timedelta(days=400))}, token=regente))
    assert "Opción" in error(post(cliente, "/reportes/ejecutar", {"clave": "ventas_periodo", "agrupar": "año"}, token=regente))
    assert st(post(cliente, "/reportes/ejecutar", {"clave": "ventas_hora", "sede_id": str(uuid.uuid4())}, token=regente)) == 403
    assert st(post(cliente, "/reportes/ejecutar", {"clave": "kardex"}, token=regente)) == 404
    assert st(post(cliente, "/reportes/catalogo", token=c["cajero"])) == 403
    semana = correr(c, "ventas_periodo", desde=str(DIA - timedelta(days=6)), hasta=str(DIA), agrupar="semana")
    assert sum(f["neto"] for f in semana["filas"]) == 32400 and semana["filas"][-1]["periodo"].startswith("Semana del")
    assert datos(post(cliente, "/reportes/favorito", {"clave": "margen", "favorito": True}, token=regente))["favoritos"] == ["margen"]
    assert datos(post(cliente, "/reportes/favorito", {"clave": "margen", "favorito": True}, token=regente))["favoritos"] == ["margen"]
    assert "margen" in datos(post(cliente, "/reportes/catalogo", token=regente))["favoritos"]
    assert datos(post(cliente, "/reportes/favorito", {"clave": "margen", "favorito": False}, token=regente))["favoritos"] == []


def test_medicion_del_piloto_por_semana(rp):
    c = rp
    empresa, sede = empresa_de("regente@lasalud.demo")[0], None
    with admin_engine.begin() as cx:
        ventas = cx.execute(text("SELECT id, sede_id FROM venta WHERE empresa_id = :e AND (finalizada_en AT TIME ZONE 'America/Bogota')::date = :d "
                                 "ORDER BY finalizada_en, id"), {"e": empresa, "d": DIA}).all()
        sede = ventas[0][1]
        for (venta_id, _), segundos in zip(ventas, (20, 40, None)):
            cx.execute(text("UPDATE venta SET segundos_atencion = :s WHERE id = :v"), {"s": segundos, "v": venta_id})
        for resultado in ("nada", "equivalente", "equivalente", "parcial"):
            cx.execute(text("INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id, creado_en) SELECT gen_random_uuid(), "
                            ":e, :s, :p, 1, :r, usuario_id, finalizada_en FROM venta WHERE id = :v"),
                       {"e": empresa, "s": sede, "p": c["aceta"]["id"], "r": resultado, "v": ventas[0][0]})
    admin = token_de(c["client"], "admin@lasalud.demo")
    r = del_dia(c, "medicion_piloto", token=admin)
    assert len(r["filas"]) == 1
    fila = r["filas"][0]
    assert (fila["ventas"], fila["segundos"], fila["perdidas"], fila["recuperadas"], fila["recuperado"]) == (3, 30, 4, 3, 75.0)
    # Una de las tres líneas se vendió por tableta
    assert fila["fraccionadas"] == 1 and fila["fraccion"] == 33.3 and fila["liquidadas"] == 0
    assert r["totales"]["segundos"] == 30 and r["totales"]["perdidas"] == 4 and r["totales"]["recuperado"] == 75.0
    lunes = DIA - timedelta(days=DIA.weekday())
    assert fila["semana"].startswith(f"{lunes.day} de ") and fila["semana"].endswith(str(lunes.year))
    assert st(post(c["client"], "/reportes/ejecutar", {"clave": "medicion_piloto"}, token=c["cajero"])) == 403


def test_la_caja_manda_cuanto_tardo_la_atencion(rp):
    c = rp
    lineas = [{"presentacion_id": c["pres"](c["aceta"], "Unidad"), "cantidad": 1}]

    def vender(**extra):
        total = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))["total"]
        v = datos(post_idem(c["client"], "/venta/finalizar", {**venta(c, lineas, pago(c, total)), **extra}, c["cajero"]))
        with admin_engine.connect() as cx:
            return cx.execute(text("SELECT segundos_atencion FROM venta WHERE id = :v"), {"v": v["venta_id"]}).scalar()
    # Más de una hora no es una atención: era una venta olvidada
    assert [vender(segundos_atencion=25), vender(), vender(segundos_atencion=9000)] == [25, None, None]
