"""
Pruebas de carga de la fase 1 (F1-05 6.3): catálogo de 6.000 productos y 20.000 lotes; búsqueda por nombre < 200 ms en
el servidor. Fase 3 (F3-01 bloque 7): 90 días de ventas (≈150 por día) y el tablero con sus alertas en menos de 1 s. Fase 4
(F4-01 tarea 5.7): cada reporte con los 90 días de ventas en menos de 2 s (p95). Arma una base propia (DB_NAME_CARGA, por defecto cloudfarma_carga), la llena y mide las rutas más usadas
a través de la aplicación (middleware, sesión, RLS y serialización incluidos).

Uso:  env\\Scripts\\python pruebas_carga.py            (recrea la base y mide)
      env\\Scripts\\python pruebas_carga.py --medir    (solo mide sobre la base ya llena)
"""
import os
import random
import statistics
import sys
import time
import uuid
from datetime import date, timedelta
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")
os.environ["DB_NAME"] = os.environ.get("DB_NAME_CARGA", "cloudfarma_carga")
os.environ["APP_ENV"] = "development"
os.environ["LIMITE_PUBLICO"] = "100000"

PRODUCTOS = 6000
LOTES = 20000
REPETICIONES = 30
OBJETIVO_MS = 200
DIAS_VENTAS = 90
VENTAS_DIA = 150
OBJETIVO_TABLERO_MS = 1000  # [POR VERIFICAR con los pilotos] el tablero no está en la caja: no aplica el p95 de 300 ms
OBJETIVO_REPORTES_MS = 2000  # [POR VERIFICAR con los pilotos] un reporte de 90 días, de pantalla (no de caja)
REPETICIONES_REPORTES = 15

PRINCIPIOS = ["Acetaminofén", "Ibuprofeno", "Naproxeno", "Diclofenaco", "Loratadina", "Cetirizina", "Amoxicilina", "Azitromicina",
              "Cefalexina", "Ciprofloxacina", "Omeprazol", "Esomeprazol", "Ranitidina", "Metformina", "Glibenclamida", "Losartán",
              "Enalapril", "Amlodipino", "Atorvastatina", "Simvastatina", "Levotiroxina", "Salbutamol", "Prednisolona", "Dexametasona",
              "Clotrimazol", "Fluconazol", "Metronidazol", "Albendazol", "Ácido fólico", "Sulfato ferroso", "Vitamina C", "Complejo B",
              "Diosmina", "Meloxicam", "Tramadol", "Ketorolaco", "Bromhexina", "Ambroxol", "Dimenhidrinato", "Hioscina",
              "Sertralina", "Fluoxetina", "Clonazepam", "Alprazolam", "Insulina glargina", "Montelukast", "Hidroclorotiazida",
              "Furosemida", "Ácido acetilsalicílico", "Warfarina"]
FORMAS = ["tableta", "tableta recubierta", "cápsula", "jarabe", "suspensión", "crema", "gotas oftálmicas", "solución inyectable"]
LABORATORIOS = [f"Laboratorio {n}" for n in ("Andes", "Sur", "Norte", "Pacífico", "Caribe", "Llanos", "Sabana", "Valle", "Montaña", "Río")]
CONCENTRACIONES = [5, 10, 20, 25, 40, 50, 100, 200, 250, 400, 500, 750, 850, 1000]


def recrear_base():
    import psycopg
    with psycopg.connect(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")), user=os.environ["DB_USER"],
                         password=os.environ["DB_PASS"], dbname="postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{os.environ["DB_NAME"]}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{os.environ["DB_NAME"]}" ENCODING \'UTF8\' TEMPLATE template0')
    from seed import preparar
    preparar(con_demo=True)


def llenar():
    """ Inserción masiva con el dueño de las tablas (la base es solo para medir) """
    from sqlalchemy import text
    from Config.db import admin_engine
    from Utils.codigos import digito_control
    from Utils.equivalencia import firma
    azar = random.Random(7)
    with admin_engine.begin() as c:
        empresa = c.execute(text("SELECT empresa_id FROM ingreso_empresas('admin@lasalud.demo')")).scalar()
        usuario = c.execute(text("SELECT usuario_id FROM ingreso_empresas('admin@lasalud.demo')")).scalar()
        sede = c.execute(text("SELECT id FROM sede WHERE empresa_id = :e"), {"e": empresa}).scalar()
        categorias = [r[0] for r in c.execute(text("SELECT id FROM categoria WHERE empresa_id = :e AND grupo IN ('etico','popular')"), {"e": empresa})]
        hojas = [r[0] for r in c.execute(text("SELECT id FROM ubicacion u WHERE empresa_id = :e AND vendible AND NOT EXISTS "
                                              "(SELECT 1 FROM ubicacion h WHERE h.padre_id = u.id) AND condicion = 'ambiente'"), {"e": empresa})]
        labs = []
        for nombre in LABORATORIOS:
            labs.append(uuid.uuid7())
            c.execute(text("INSERT INTO laboratorio (id, empresa_id, nombre, activo) VALUES (:i, :e, :n, true)"), {"i": labs[-1], "e": empresa, "n": nombre})
        principios = {}
        for nombre in PRINCIPIOS:
            c.execute(text("INSERT INTO principio_activo (id, empresa_id, nombre) VALUES (:i, :e, :n) ON CONFLICT DO NOTHING"),
                      {"i": uuid.uuid7(), "e": empresa, "n": nombre})
            principios[nombre] = c.execute(text("SELECT id FROM principio_activo WHERE empresa_id = :e AND nombre_normalizado = lower(:n)"),
                                           {"e": empresa, "n": nombre}).scalar()
        ajuste = uuid.uuid7()
        c.execute(text("INSERT INTO ajuste (id, empresa_id, sede_id, tipo, motivo_codigo, usuario_id, confirmado_en) "
                       "VALUES (:i, :e, :s, 'carga_inicial', 'carga_inicial', :u, now())"), {"i": ajuste, "e": empresa, "s": sede, "u": usuario})
        productos, presentaciones, codigos, prod_principios, lotes, existencias, movimientos = [], [], [], [], [], [], []
        hoy = date.today()
        for n in range(PRODUCTOS):
            principio = PRINCIPIOS[n % len(PRINCIPIOS)]
            concentracion = CONCENTRACIONES[(n // len(PRINCIPIOS)) % len(CONCENTRACIONES)]
            forma = FORMAS[(n // 7) % len(FORMAS)]
            lab = n % len(labs)
            pid = uuid.uuid7()
            nombre = f"{principio} {concentracion} mg {forma} {LABORATORIOS[lab].split()[-1]} {n:04d}"
            productos.append({"id": pid, "e": empresa, "n": nombre, "c": categorias[n % len(categorias)], "l": labs[lab], "f": forma,
                              "inv": f"INVIMA 20{n % 25:02d}M-{n:06d}", "firma": firma([(principio, concentracion, "mg")], forma)})
            prod_principios.append({"e": empresa, "p": pid, "a": principios[principio], "v": concentracion})
            for factor, nombre_p, precio in ((30, "Caja x30", 1000 + n), (10, "Blíster x10", 400 + n // 3)):
                prid = uuid.uuid7()
                presentaciones.append({"id": prid, "e": empresa, "p": pid, "n": nombre_p, "f": factor, "pr": precio * 10})
                cuerpo = f"77{n:06d}{factor:02d}00"[:12]
                codigos.append({"id": uuid.uuid7(), "e": empresa, "pr": prid, "c": cuerpo + str(digito_control(cuerpo))})
        for n in range(LOTES):
            producto = productos[n % PRODUCTOS]
            lid = uuid.uuid7()
            vence = hoy + timedelta(days=azar.randint(-20, 900))
            lotes.append({"id": lid, "e": empresa, "p": producto["id"], "n": f"L{n:06d}", "v": vence})
            unidades = azar.randint(1, 300)
            ubicacion = hojas[n % len(hojas)]
            existencias.append({"e": empresa, "l": lid, "u": ubicacion, "p": producto["id"], "s": sede, "q": unidades})
            movimientos.append({"id": uuid.uuid7(), "e": empresa, "s": sede, "p": producto["id"], "l": lid, "u": ubicacion, "q": unidades,
                                "d": ajuste, "us": usuario})
        c.execute(text("""INSERT INTO producto (id, empresa_id, nombre, tipo, categoria_id, laboratorio_id, forma_farmaceutica, tipo_venta,
                   refrigerado, maneja_lote, fraccionable, unidad_minima, precio_incluye_impuesto, registro_invima, firma_equivalencia, activo, creado_en)
                   VALUES (:id, :e, :n, 'producto', :c, :l, :f, 'libre', false, true, false, 'unidad', true, :inv, :firma, true, now())"""), productos)
        c.execute(text("INSERT INTO producto_principio (empresa_id, producto_id, principio_activo_id, concentracion_valor, concentracion_unidad) "
                       "VALUES (:e, :p, :a, :v, 'mg')"), prod_principios)
        c.execute(text("INSERT INTO presentacion (id, empresa_id, producto_id, nombre, factor_unidades, es_venta, es_compra, precio_base, activo) "
                       "VALUES (:id, :e, :p, :n, :f, true, false, :pr, true)"), presentaciones)
        c.execute(text("INSERT INTO codigo_barras (id, empresa_id, presentacion_id, codigo, tipo, principal, activo) VALUES (:id, :e, :pr, :c, 'ean13', true, true)"), codigos)
        c.execute(text("INSERT INTO lote (id, empresa_id, producto_id, numero, vence_en, creado_en) VALUES (:id, :e, :p, :n, :v, now())"), lotes)
        c.execute(text("INSERT INTO existencia (empresa_id, lote_id, ubicacion_id, producto_id, sede_id, unidades, unidades_caja_abierta, version, actualizado_en) "
                       "VALUES (:e, :l, :u, :p, :s, :q, 0, 1, now())"), existencias)
        c.execute(text("INSERT INTO movimiento_inventario (id, empresa_id, sede_id, producto_id, lote_id, ubicacion_id, tipo, unidades, delta_caja_abierta, "
                       "documento_tipo, documento_id, usuario_id, sin_conexion, ocurrido_en, creado_en) VALUES (:id, :e, :s, :p, :l, :u, 'carga_inicial', :q, 0, "
                       "'ajuste', :d, :us, false, now(), now())"), movimientos)
        llenar_ventas(c, azar, empresa, sede, usuario, productos, presentaciones, lotes, existencias)
        c.execute(text("ANALYZE"))
    return codigos[1234]["c"]


def llenar_ventas(c, azar, empresa, sede, usuario, productos, presentaciones, lotes, existencias):
    """ 90 días de ventas finalizadas entre las 7 a. m. y las 9 p. m., cada línea con su lote y costo (utilidad del tablero y margen
        de los reportes), y ventas perdidas para "Para revisar esta semana" """
    from datetime import datetime, timezone
    from sqlalchemy import text
    caja = c.execute(text("SELECT id FROM caja WHERE sede_id = :s LIMIT 1"), {"s": sede}).scalar()
    blister = {x["p"]: x for x in presentaciones if x["f"] == 10}
    lote_de = {}
    for lote, existencia in zip(lotes, existencias):
        lote_de.setdefault(lote["p"], (lote["id"], existencia["u"]))
    ahora = datetime.now(timezone.utc)
    ventas, lineas, lineas_lote, movimientos, perdidas = [], [], [], [], []
    for dia in range(DIAS_VENTAS, -1, -1):
        for _ in range(VENTAS_DIA if dia else VENTAS_DIA // 2):
            # Hora de Colombia (UTC−5) entre las 7 y las 21; hoy, solo lo que ya pasó
            momento = (ahora - timedelta(days=dia)).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(minutes=azar.randint(0, 14 * 60 - 1))
            if momento > ahora:
                momento = ahora - timedelta(minutes=azar.randint(1, 600))
            vid = uuid.uuid7()
            total = 0
            for numero in range(1, azar.randint(1, 3) + 1):
                producto = productos[int(azar.paretovariate(1.2) * 37) % PRODUCTOS]
                pres = blister[producto["id"]]
                cantidad = azar.randint(1, 3)
                valor = pres["pr"] * cantidad
                total += valor
                lid = uuid.uuid7()
                lineas.append({"id": lid, "e": empresa, "v": vid, "n": numero, "p": producto["id"], "pr": pres["id"], "d": producto["n"], "c": cantidad,
                               "u": cantidad * 10, "pu": pres["pr"], "t": valor, "m": momento})
                if producto["id"] in lote_de:
                    mid = uuid.uuid7()
                    lote, ubicacion = lote_de[producto["id"]]
                    movimientos.append({"id": mid, "e": empresa, "s": sede, "p": producto["id"], "l": lote, "u": ubicacion, "q": -cantidad * 10,
                                        "d": vid, "us": usuario, "m": momento})
                    lineas_lote.append({"id": uuid.uuid7(), "e": empresa, "vl": lid, "l": lote, "u": ubicacion, "q": cantidad * 10,
                                        "c": pres["pr"] * 60, "mv": mid})
            ventas.append({"id": vid, "e": empresa, "s": sede, "c": caja, "u": usuario, "t": total, "m": momento})
        for _ in range(azar.randint(2, 8)):
            perdidas.append({"id": uuid.uuid7(), "e": empresa, "s": sede, "p": productos[azar.randint(0, 200)]["id"], "u": usuario,
                             "m": ahora - timedelta(days=dia, minutes=azar.randint(0, 600))})
    c.execute(text("""INSERT INTO venta (id, empresa_id, sede_id, caja_id, usuario_id, estado, subtotal, descuentos, impuestos, total,
                      finalizada_en, creado_en, actualizado_en) VALUES (:id, :e, :s, :c, :u, 'finalizada', :t, 0, 0, :t, :m, :m, :m)"""), ventas)
    c.execute(text("""INSERT INTO venta_linea (id, empresa_id, venta_id, numero, producto_id, presentacion_id, descripcion, cantidad, unidades,
                      precio_unitario, bruto, total, creado_en) VALUES (:id, :e, :v, :n, :p, :pr, :d, :c, :u, :pu, :t, :t, :m)"""), lineas)
    if movimientos:
        c.execute(text("INSERT INTO movimiento_inventario (id, empresa_id, sede_id, producto_id, lote_id, ubicacion_id, tipo, unidades, delta_caja_abierta, "
                       "documento_tipo, documento_id, usuario_id, sin_conexion, ocurrido_en, creado_en) VALUES (:id, :e, :s, :p, :l, :u, 'venta', :q, 0, "
                       "'venta', :d, :us, false, :m, :m)"), movimientos)
        c.execute(text("INSERT INTO venta_linea_lote (id, empresa_id, venta_linea_id, lote_id, ubicacion_id, unidades, costo_unitario_milesimas, movimiento_id) "
                       "VALUES (:id, :e, :vl, :l, :u, :q, :c, :mv)"), lineas_lote)
    c.execute(text("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id, creado_en)
                      VALUES (:id, :e, :s, :p, 1, 'nada', :u, :m)"""), perdidas)
    print(f"{len(ventas)} ventas con {len(lineas)} líneas en {DIAS_VENTAS} días")


def medir(codigo_muestra=None):
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    respuesta = client.post("/auth/ingresar", json={"correo": "regente@lasalud.demo", "clave": "farmacia2026"}, headers={"accept": "application/json"})
    token = respuesta.json()["data"]["token"]
    if not codigo_muestra:
        from sqlalchemy import text
        from Config.db import admin_engine
        with admin_engine.connect() as c:
            codigo_muestra = c.execute(text("SELECT codigo FROM codigo_barras ORDER BY codigo OFFSET 1234 LIMIT 1")).scalar()
    casos = [
        ("Buscar por nombre «ibupro»", "/producto/list", {"q": "ibupro"}),
        ("Buscar por nombre «amox 500»", "/producto/list", {"q": "amoxicilina 500"}),
        ("Buscar por principio «losartán»", "/producto/list", {"q": "losartán"}),
        ("Buscar por código de barras", "/producto/list", {"q": codigo_muestra}),
        ("Escanear código (resolver)", "/producto/resolver_codigo", {"codigo": codigo_muestra}),
        ("Lista de productos, página 2", "/producto/list", {"desde": 50}),
        ("Filtro «Sin INVIMA»", "/producto/list", {"filtro": "sin_invima"}),
        ("Lotes y vencimientos (20.000 lotes)", "/inventario/lotes", {}),
        ("Lotes por vencer", "/inventario/lotes", {"filtro": "por_vencer"}),
        # Fase 2: lo que descarga la caja al abrir (09-caja §9.16: abrir con 6.000 productos en menos de 3 s)
        ("Catálogo de la caja (6.000 productos)", "/caja/catalogo", {}),
        # Fase 3: el tablero con 90 días de ventas; «recalculando» incluye las alertas inteligentes (5 semanas de ventas)
        ("Tablero", "/tablero/resumen", {}),
        ("Tablero recalculando alertas", "/tablero/resumen", {"recalcular": True}),
    ]
    # Fase 4: cada reporte del motor con el rango más largo de ventas sembradas (90 días)
    from Utils.reportes import REPORTES
    desde = (date.today() - timedelta(days=DIAS_VENTAS - 1)).isoformat()
    for clave, reporte in REPORTES.items():
        if "ruta" not in reporte:
            cuerpo = {"clave": clave, **({"desde": desde} if "fechas" in reporte["filtros"] else {})}
            casos.append((f"Reporte: {reporte['nombre'][:31]}", "/reportes/ejecutar", cuerpo))
    filas = []
    for nombre, ruta, cuerpo in casos:
        tiempos = []
        for _ in range(REPETICIONES_REPORTES if ruta.startswith("/reportes") else REPETICIONES):
            inicio = time.perf_counter()
            r = client.post(ruta, json=cuerpo, headers={"accept": "application/json", "Authorization": f"Bearer {token}"})
            tiempos.append((time.perf_counter() - inicio) * 1000)
            assert r.status_code == 200, (ruta, r.text[:200])
        tiempos.sort()
        filas.append((nombre, statistics.median(tiempos), tiempos[int(len(tiempos) * 0.95) - 1]))
    print(f"\n{'Caso':40} {'mediana':>10} {'p95':>10}")
    for nombre, mediana, p95 in filas:
        marca = "" if p95 < OBJETIVO_MS or any(x in nombre for x in ("Lotes", "Catálogo", "Tablero", "Reporte")) else "  ← sobre 200 ms"
        marca = "  ← sobre 2 s" if nombre.startswith("Reporte") and p95 >= OBJETIVO_REPORTES_MS else marca
        print(f"{nombre:40} {mediana:8.0f} ms {p95:8.0f} ms{marca}")
    busquedas = [f for f in filas if f[0].startswith(("Buscar", "Escanear"))]
    ok = all(p95 < OBJETIVO_MS for _, _, p95 in busquedas)
    print("\nBúsqueda < 200 ms (p95):", "SÍ" if ok else "NO")
    catalogo = next((f for f in filas if f[0].startswith("Catálogo")), None)
    if catalogo:
        print("Catálogo de la caja < 3 s (p95):", "SÍ" if catalogo[2] < 3000 else "NO")
        ok = ok and catalogo[2] < 3000
    tablero = [f for f in filas if f[0].startswith("Tablero")]
    if tablero:
        bien = all(p95 < OBJETIVO_TABLERO_MS for _, _, p95 in tablero)
        print(f"Tablero < {OBJETIVO_TABLERO_MS} ms (p95):", "SÍ" if bien else "NO")
        ok = ok and bien
    reportes = [f for f in filas if f[0].startswith("Reporte")]
    if reportes:
        bien = all(p95 < OBJETIVO_REPORTES_MS for _, _, p95 in reportes)
        print(f"Reportes de 90 días < {OBJETIVO_REPORTES_MS} ms (p95):", "SÍ" if bien else "NO", f"(el más lento: {max(p for _, _, p in reportes):.0f} ms)")
        ok = ok and bien
    return ok


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    codigo = None
    if "--medir" not in sys.argv:
        print("Creando la base de carga…")
        recrear_base()
        inicio = time.time()
        codigo = llenar()
        print(f"{PRODUCTOS} productos y {LOTES} lotes cargados en {time.time() - inicio:.0f} s")
    sys.exit(0 if medir(codigo) else 1)
