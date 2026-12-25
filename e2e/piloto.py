"""Recorrido de puesta en marcha (F4-01 bloque 8): una droguería nueva se registra, sube el Excel de su sistema anterior con errores,
los ve por hoja, sube el archivo corregido, comprueba que los saldos cuadran y carga. Completa la lista (sede, declaración, usuarios,
equipo de caja), arranca, el cajero hace la primera venta y cierra el turno sin diferencia; la dueña ve los saldos traídos y la
medición del piloto."""
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright, expect
from comun import APP, contexto, shot, abrir_navegador, segundo_paso, ultimo_correo, enlace, terminar, digito_nit, consulta, revisar_accesibilidad

HOY = date.today()
NIT, DUENA, CLAVE_NUEVA = "901555321", "ines@elpiloto.demo", "la botica de la esquina"
CODIGOS = ("7702999000017", "7702999000024")


def digito_ean(doce):
    return str(-sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(doce)) % 10)


CODIGOS = tuple(c[:12] + digito_ean(c[:12]) for c in CODIGOS)


def archivo(plantilla, destino, correcto):
    """ Llena la plantilla que se descargó, como lo haría la droguería """
    libro = load_workbook(plantilla)

    def llenar(hoja, *filas):
        titulos = [str(c.value).rstrip(" *").lower() for c in libro[hoja][1]]
        for n, fila in enumerate(filas, start=2):
            for titulo, valor in fila.items():
                columnas = [i for i, t in enumerate(titulos) if t.startswith(titulo.lower())]
                assert columnas, (hoja, titulo, titulos)
                libro[hoja].cell(row=n, column=columnas[0] + 1, value=valor)
    llenar("Proveedores", {"NIT": f"830045119-{digito_nit('830045119')}", "Nombre": "Distribuidora del Piloto S.A.S."})
    llenar("Clientes", {"Documento": "43111222", "Nombre": "Rosa Mejía", "Teléfono": "3015550101"})
    llenar("Productos",
           {"Código": CODIGOS[0], "Nombre": "Naproxeno 250 mg", "Presentación": "Caja x30", "Unidades por": 30, "Precio de venta": 27000, "Laboratorio": "Lab Piloto"},
           {"Nombre": "Naproxeno 250 mg", "Presentación": "Tableta", "Unidades por": 1, "Precio de venta": 1000, "Laboratorio": "Lab Piloto"},
           {"Código": CODIGOS[1], "Nombre": "Jabón neutro", "Presentación": "Unidad", "Unidades por": 1, "Precio de venta": 8900 if correcto else "por definir"})
    llenar("Inventario",
           {"Código": CODIGOS[0], "Lote": "NP01", "Vencimiento": "2029-05-31", "Cantidad": "2 cajas + 7 u", "Costo": 18000},
           {"Código": CODIGOS[1], "Lote": "JB1", "Vencimiento": "2029-12-31", "Cantidad": 20, "Costo": 5200})
    llenar("Por cobrar", {"Documento": "43111222", "Factura": "FV-88", "Vence": (HOY + timedelta(days=15)).isoformat(), "Saldo": 120000})
    llenar("Por pagar", {"NIT": "830045119", "Factura": "DP-1001", "Fecha": (HOY - timedelta(days=5)).isoformat(),
                         "Vence": (HOY + timedelta(days=25)).isoformat() if correcto else (HOY - timedelta(days=9)).isoformat(), "Saldo": 1250000})
    llenar("Bancos", {"Cuenta": "Ahorros", "Saldo": 3200000})
    totales = libro["Totales"]
    for fila in totales.iter_rows(min_row=2):
        cifras = {"unidades": 87, "costo": 67 * 600 + 20 * 5200, "cobrar": 120000, "pagar": 1250000, "bancos": 3200000}
        clave = next((k for k in cifras if k in str(fila[0].value).lower()), None)
        if clave:
            fila[1].value = cifras[clave]
    libro.save(destino)


def crear_usuario(page, nombre, correo, rol):
    page.get_by_role("button", name="+ Nuevo usuario").click()
    dialogo = page.get_by_role("dialog")
    dialogo.get_by_label("Nombre").fill(nombre)
    dialogo.get_by_label("Correo").fill(correo)
    dialogo.get_by_label(rol, exact=True).check()
    dialogo.get_by_role("button", name="Crear usuario").click()
    listo = page.get_by_role("dialog", name="Enlace para definir la clave")
    url = listo.locator(".enlace-texto").inner_text()
    listo.get_by_role("button", name="Listo").click()
    return url.replace("http://localhost:5173", APP)


def paso(page, titulo):
    return page.get_by_role("listitem").filter(has=page.get_by_role("link", name=titulo, exact=True))


with sync_playwright() as p, tempfile.TemporaryDirectory() as carpeta:
    carpeta = Path(carpeta)
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))

    # ---------- Registro ----------
    page.goto(f"{APP}/registro")
    page.get_by_label("NIT").fill(NIT)
    page.get_by_label("DV").fill(str(digito_nit(NIT)))
    page.get_by_label("Razón social").fill("Droguería El Piloto S.A.S.")
    page.get_by_label("Nombre comercial").fill("Droguería El Piloto")
    page.get_by_label("Nombre de la primera sede").fill("Sede Única")
    page.get_by_label("Nombre", exact=True).fill("Inés Piloto")
    page.get_by_label("Correo").fill(DUENA)
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Registrar").click()
    expect(page.get_by_role("heading", name="Revisa tu correo")).to_be_visible()
    page.goto(enlace(ultimo_correo(DUENA)))
    page.get_by_label("Clave", exact=True).fill(CLAVE_NUEVA)
    page.get_by_label("Repite la clave").fill(CLAVE_NUEVA)
    page.get_by_role("button", name="Crear la droguería").click()
    segundo_paso(page, DUENA)

    # ---------- Del tablero vacío a la lista ----------
    page.get_by_role("link", name="Ver la puesta en marcha").click()
    expect(page.get_by_role("heading", name="Qué falta para vender")).to_be_visible()
    expect(page.get_by_role("button", name="Empezar a vender")).to_be_disabled()
    expect(paso(page, "Productos con precio")).to_contain_text("Falta")
    revisar_accesibilidad(page, "puesta en marcha")

    # ---------- Migración con errores ----------
    with page.expect_download() as d:
        page.get_by_role("button", name="Descargar plantilla").click()
    plantilla = carpeta / "plantilla.xlsx"
    d.value.save_as(plantilla)
    archivo(plantilla, carpeta / "con errores.xlsx", correcto=False)
    archivo(plantilla, carpeta / "corregido.xlsx", correcto=True)
    subir = page.locator("input[type=file]")
    subir.set_input_files(carpeta / "con errores.xlsx")
    expect(page.get_by_role("status").filter(has_text="Revisión")).to_be_visible(timeout=30000)
    detalle = page.get_by_role("region", name="Errores y avisos")
    expect(detalle).to_contain_text("no es un número")
    expect(detalle).to_contain_text("Vence antes")
    expect(page.get_by_role("alert").filter(has_text="no cuadra")).to_be_visible()
    cargar = page.get_by_role("button", name=re.compile(r"^Cargar \d+ filas"))
    expect(cargar).to_be_disabled()
    with page.expect_download() as d:
        page.get_by_role("button", name="Descargar en Excel").click()
    d.value.save_as(carpeta / "errores.xlsx")
    hojas = {f[0] for f in load_workbook(carpeta / "errores.xlsx").active.iter_rows(min_row=2, values_only=True)}
    assert {"Productos", "Inventario", "Por pagar"} <= hojas, hojas
    assert consulta(f"SELECT count(*) FROM producto p JOIN empresa e ON e.id = p.empresa_id WHERE e.nit = '{NIT}'") == [["0"]]
    shot(page, "pi01-migracion-con-errores")

    # ---------- Archivo corregido ----------
    subir.set_input_files(carpeta / "corregido.xlsx")
    cuadre = page.get_by_role("table", name="Cuadre de saldos")
    expect(cuadre.get_by_text("Cuadra", exact=True)).to_have_count(5, timeout=30000)
    expect(cargar).to_be_enabled()
    revisar_accesibilidad(page, "revisión de la migración")
    cargar.click()
    expect(page.get_by_role("status").filter(has_text="Datos cargados")).to_be_visible(timeout=30000)
    expect(cuadre.get_by_text("Cuadra", exact=True)).to_have_count(5)
    expect(paso(page, "Productos con precio")).to_contain_text("2 productos con precio.")
    expect(paso(page, "Inventario inicial")).to_contain_text("Listo")
    shot(page, "pi02-migracion-cargada")
    # Lo que no lleva se marca y se puede devolver
    page.get_by_role("button", name="No aplica: Temperatura y humedad").click()
    expect(page.get_by_role("button", name="Volver a pedir: Temperatura y humedad")).to_be_visible()

    # ---------- Lo que falta ----------
    paso(page, "Sedes y cajas").get_by_role("link").click()
    page.get_by_role("button", name="Editar").click()
    page.get_by_role("dialog").get_by_label("Municipio").fill("Envigado")
    page.get_by_role("dialog").get_by_label("Dirección").fill("Calle 10 # 20-30")
    page.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(page.get_by_text("Calle 10 # 20-30 · Envigado")).to_be_visible()
    page.get_by_role("link", name="Facturación", exact=True).last.click()
    page.get_by_role("button", name=re.compile("Renovar la declaración")).click()
    expect(page.get_by_text("Declaración registrada.")).to_be_visible()
    page.get_by_role("link", name="Usuarios y roles").click()
    crear_usuario(page, "Rita Regente", "rita@elpiloto.demo", "Regente")
    enlace_cajero = crear_usuario(page, "Carlos Caja", "carlos@elpiloto.demo", "Cajero")
    page.get_by_role("link", name="Terminales").click()
    page.get_by_role("button", name="+ Nueva terminal").click()
    page.get_by_role("dialog").get_by_label("Nombre").fill("Mostrador")
    page.get_by_role("dialog").get_by_label("Caja").select_option(label="Sede Única · Caja 1")
    page.get_by_role("dialog").get_by_role("button", name="Crear y generar código").click()
    codigo = page.get_by_role("dialog", name="Código para Mostrador").locator(".codigo-grande").inner_text()
    page.get_by_role("button", name="Listo").click()

    caja = contexto(b)
    caja.on("pageerror", lambda e: print("PAGEERROR", e))
    page.get_by_label("Código de emparejamiento").fill(codigo)
    page.get_by_role("button", name="Emparejar este equipo").click()
    expect(page.get_by_text("Este navegador está emparejado como")).to_be_visible()
    page.get_by_role("link", name="Puesta en marcha").click()
    iniciar = page.get_by_role("button", name="Empezar a vender")
    expect(iniciar).to_be_enabled()
    shot(page, "pi03-lista-completa")
    iniciar.click()
    expect(page.get_by_text(re.compile("En marcha desde el"))).to_be_visible()

    # ---------- Los saldos traídos ----------
    page.goto(f"{APP}/creditos")
    expect(page.get_by_role("row", name=re.compile("Rosa Mejía"))).to_contain_text("Saldo inicial · FV-88")
    page.goto(f"{APP}/cartera")
    expect(page.get_by_role("row", name=re.compile("DP-1001"))).to_contain_text("Saldo inicial")
    page.get_by_role("button", name="Salir", exact=True).click()

    # ---------- Primera venta y cierre (en este mismo equipo, ya emparejado) ----------
    page.goto(enlace_cajero)
    page.get_by_label("Clave nueva").fill("vender con calma 2026")
    page.get_by_label("Repite la clave").fill("vender con calma 2026")
    page.get_by_role("button", name="Guardar clave y entrar").click()
    page.get_by_role("button", name="Abrir turno").click()
    page.get_by_role("dialog", name="Abrir turno").get_by_role("button", name="Abrir turno").click()
    expect(page.get_by_text("Turno de ")).to_be_visible()
    page.keyboard.type(CODIGOS[0], delay=4)
    page.keyboard.press("Enter")
    expect(page.get_by_text("Naproxeno 250 mg").first).to_be_visible()
    page.wait_for_timeout(1200)  # la atención dura al menos un segundo
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    total, segundos = consulta(f"SELECT v.total::bigint, v.segundos_atencion FROM venta v JOIN empresa e ON e.id = v.empresa_id WHERE e.nit = '{NIT}' AND v.estado = 'finalizada'")[0]
    assert total == "27000" and segundos != "None" and 1 <= int(segundos) < 120, (total, segundos)
    base = int(consulta(f"SELECT t.base::bigint FROM turno t JOIN empresa e ON e.id = t.empresa_id WHERE e.nit = '{NIT}'")[0][0])
    page.get_by_role("button", name="Cerrar turno").click()
    cierre = page.get_by_role("dialog", name="Cerrar mi turno")
    cierre.get_by_text("Contador de billetes (efectivo)").click()
    cierre.get_by_label("Monedas y billetes menores").fill(str(base + 27000))
    cierre.get_by_role("button", name="Cerrar turno").click()
    page.get_by_role("dialog", name="Turno cerrado").get_by_role("button", name="Listo").click()
    assert consulta("SELECT a.diferencia::bigint FROM arqueo a JOIN metodo_pago m ON m.id = a.metodo_pago_id JOIN empresa e ON e.id = m.empresa_id "
                    f"WHERE e.nit = '{NIT}' AND m.tipo = 'efectivo'") == [["0"]]
    assert consulta(f"SELECT sum(x.unidades)::bigint FROM existencia x JOIN empresa e ON e.id = x.empresa_id WHERE e.nit = '{NIT}'") == [["57"]]
    page.context.close()

    # ---------- Medición del piloto y celular ----------
    cel = caja
    cel.set_viewport_size({"width": 390, "height": 844})
    cel.goto(f"{APP}/ingresar")
    cel.get_by_label("Correo").fill(DUENA)
    cel.get_by_label("Clave").fill(CLAVE_NUEVA)
    cel.get_by_role("button", name="Ingresar").click()
    segundo_paso(cel, DUENA)
    expect(cel.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    cel.goto(f"{APP}/configuracion/puesta-en-marcha")
    expect(cel.get_by_text(re.compile("En marcha desde el"))).to_be_visible()
    ancho = cel.evaluate("document.documentElement.scrollWidth")
    assert ancho <= 390, f"La página se sale del celular: {ancho}"
    shot(cel, "pi04-celular")
    cel.goto(f"{APP}/reportes")
    cel.get_by_role("link", name="Medición del piloto").click()
    expect(cel.get_by_text("Segundos por venta (mediana)")).to_be_visible()
    shot(cel, "pi05-medicion")
    b.close()

terminar(esperados=("status of 400", "status of 409"))
