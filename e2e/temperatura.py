"""Recorrido de temperatura y humedad (fase 4, bloque 3; 11-11, boceto 21): la regente entra a su inicio de farmacia (temperatura,
controlados, vencimientos, fórmulas), abre la planilla con 14 días de tomas, registra la nevera fuera de rango con su causa y acción,
la anula por un error de digitación y registra la correcta; agrega un área y descarga la planilla en PDF. Desde el celular, el
auxiliar de bodega registra la toma del ambiente con la humedad. El administrador apaga el módulo y desaparece del menú."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, ingresar, APP


def sin_avisos(page):
    avisos = page.get_by_role("button", name="Cerrar aviso")
    while avisos.count():
        avisos.first.click()


with sync_playwright() as p:
    b = abrir_navegador(p)

    # ---------- La regente entra a su inicio ----------
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    expect(page).to_have_url(re.compile(r"/inicio$"))
    expect(page.get_by_role("heading", name="Temperatura y humedad")).to_be_visible()
    expect(page.get_by_role("heading", name="Controlados")).to_be_visible()
    expect(page.get_by_role("heading", name="Vencimientos")).to_be_visible()
    expect(page.get_by_role("heading", name="Fórmulas con entrega pendiente")).to_be_visible()
    expect(page.get_by_text("tomas de hoy")).to_be_visible()
    shot(page, "te01-inicio-regente")

    # ---------- Planilla ----------
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Temperatura").click()
    expect(page.get_by_role("heading", name="Temperatura y humedad")).to_be_visible()
    expect(page.get_by_text("Fuera de rango este mes")).to_be_visible()
    expect(page.get_by_text("Cumplimiento del mes")).to_be_visible()
    expect(page.get_by_role("img", name=re.compile("Nevera: últimos 14 días"))).to_be_visible()
    planilla = page.get_by_role("region", name="Planilla")
    expect(planilla).to_contain_text("Puerta de la nevera mal cerrada")
    expect(page.get_by_role("heading", name="Configuración del registro")).to_be_visible()
    shot(page, "te02-planilla")

    # La nevera fuera de rango pide causa y acción
    page.get_by_role("button", name="Registrar toma").click()
    dialogo = page.get_by_role("dialog", name="Registrar toma")
    dialogo.get_by_label("Área").select_option(label="Nevera")
    dialogo.get_by_label("Toma").select_option(index=0)
    dialogo.get_by_label("Temperatura (°C)").fill("49")
    expect(dialogo.get_by_role("alert")).to_contain_text("Fuera de rango")
    dialogo.get_by_label("Causa").fill("Error al anotar")
    dialogo.get_by_label("Acción tomada").fill("Se revisa el termómetro")
    shot(page, "te03-fuera-de-rango")
    dialogo.get_by_role("button", name="Registrar").click()
    expect(page.get_by_text("Toma fuera de rango registrada con su novedad.")).to_be_visible()
    expect(dialogo).to_be_hidden()

    # Era 4,9 mal digitado: se anula con motivo y se registra la correcta
    planilla.get_by_role("button", name=re.compile(r"^Nevera .*: 49,0 °C\. Ver detalle")).click()
    detalle = page.get_by_role("dialog", name=re.compile("^Nevera"))
    expect(detalle).to_contain_text("Error al anotar")
    detalle.get_by_role("button", name="Anular toma").click()
    anular = page.get_by_role("dialog", name="Anular toma")
    anular.get_by_label("Motivo").fill("Se digitó 49 en vez de 4,9")
    anular.get_by_role("button", name="Anular").click()
    expect(page.get_by_text("Toma anulada. Registra la correcta.")).to_be_visible()
    dialogo = page.get_by_role("dialog", name="Registrar toma")
    expect(dialogo).to_be_visible()
    dialogo.get_by_label("Temperatura (°C)").fill("4,9")
    expect(dialogo.get_by_role("alert")).to_have_count(0)
    dialogo.get_by_role("button", name="Registrar").click()
    expect(page.get_by_text("Toma registrada.")).to_be_visible()
    expect(planilla.get_by_role("button", name=re.compile(r"^Nevera .*: 4,9 °C")).first).to_be_visible()
    expect(planilla.get_by_role("button", name="1 anulada")).to_be_visible()
    planilla.get_by_role("button", name="1 anulada").click()
    detalle = page.get_by_role("dialog", name=re.compile("^Nevera"))
    expect(detalle).to_contain_text("Se digitó 49 en vez de 4,9")
    detalle.get_by_role("button", name="Cerrar", exact=True).last.click()
    sin_avisos(page)
    shot(page, "te04-anulada")

    # Nueva área con dos tomas
    page.get_by_role("button", name="Agregar área").click()
    area = page.get_by_role("dialog", name="Nueva área")
    area.get_by_label("Nombre", exact=True).fill("Cuarto frío")
    area.get_by_label("Tipo").select_option(label="Otra")
    area.get_by_label("Temperatura mínima (°C)").fill("8")
    area.get_by_label("Temperatura máxima (°C)").fill("15")
    area.get_by_role("button", name="Quitar la toma 3").click()
    area.get_by_role("button", name="Guardar").click()
    expect(page.get_by_text("Área guardada.")).to_be_visible()
    expect(page.get_by_role("complementary")).to_contain_text("Cuarto frío")
    expect(page.get_by_role("complementary")).to_contain_text("8,0 a 15,0 °C")

    # Planilla en PDF
    with page.expect_download() as descarga:
        page.get_by_role("button", name="Descargar planilla PDF").click()
    assert descarga.value.suggested_filename.startswith("planilla-temperatura-") and descarga.value.suggested_filename.endswith(".pdf")

    # ---------- Bodega registra desde el celular ----------
    movil = contexto(b, ancho=390, alto=844)
    movil.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(movil, "bodega@lasalud.demo")
    movil.goto(f"{APP}/temperatura")
    expect(movil.get_by_role("heading", name="Temperatura y humedad")).to_be_visible()
    movil.get_by_role("button", name="Registrar toma").click()
    dialogo = movil.get_by_role("dialog", name="Registrar toma")
    dialogo.get_by_label("Área").select_option(label="Ambiente")
    dialogo.get_by_label("Temperatura (°C)").fill("23,4")
    dialogo.get_by_label("Humedad (%)").fill("56")
    shot(movil, "te05-celular")
    dialogo.get_by_role("button", name="Registrar").click()
    expect(movil.get_by_text("Toma registrada.")).to_be_visible()
    # Bodega no configura áreas
    expect(movil.get_by_role("button", name="Agregar área")).to_have_count(0)

    # ---------- El administrador apaga el módulo ----------
    admin = contexto(b)
    ingresar(admin, "admin@lasalud.demo")
    menu = admin.get_by_role("navigation", name="Menú principal")
    expect(menu.get_by_role("link", name="Temperatura")).to_be_visible()
    admin.goto(f"{APP}/configuracion/empresa")
    admin.get_by_role("button", name="Cambiar Registro de temperatura y humedad").click()
    cambio = admin.get_by_role("dialog", name="Registro de temperatura y humedad")
    cambio.get_by_label(re.compile("Llevar el registro de temperatura")).uncheck()
    cambio.get_by_role("button", name="Guardar").click()
    expect(admin.get_by_text("Parámetro guardado.")).to_be_visible()
    expect(menu.get_by_role("link", name="Temperatura")).to_have_count(0)
    admin.goto(f"{APP}/temperatura")
    expect(admin.get_by_role("heading", name="Temperatura y humedad")).to_have_count(0)

    terminar(esperados=("409",))
