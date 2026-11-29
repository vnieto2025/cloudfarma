"""Recorrido del inventario: la regente revisa el árbol de ubicaciones y su contenido, crea una ubicación, ve los lotes por
semáforo, mueve un lote vencido a cuarentena y pasa a exhibición uno que está en bodega; la ficha del producto muestra sus
existencias por lote; el cajero ve los lotes sin costos ni acciones."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import APP, contexto, shot, abrir_navegador, ingresar, terminar

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    ingresar(page, "regente@lasalud.demo")

    # Ubicaciones
    page.get_by_role("link", name="Ubicaciones", exact=True).click()
    expect(page.get_by_role("heading", name="Ubicaciones", exact=True)).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Nevera 1"))).to_contain_text("Refrigerado 2–8 °C")
    expect(page.get_by_role("row", name=re.compile("Gabinete con llave"))).to_contain_text("Control especial")
    expect(page.get_by_role("row", name=re.compile("Cuarentena"))).to_contain_text("No vendible")
    page.get_by_role("row", name=re.compile("Vitrina A · nivel 2")).click()
    panel = page.get_by_role("complementary", name="Ubicación Vitrina A · nivel 2")
    expect(panel).to_contain_text("8 cajas + 4 u")
    expect(panel.locator(".barras svg")).to_be_visible()
    expect(panel).to_contain_text("CEN-EXH-A-02")
    shot(page, "i01-ubicaciones")
    page.get_by_role("row", name=re.compile("^Exhibición")).click()
    page.get_by_role("button", name="+ Ubicación adentro").click()
    dialogo = page.get_by_role("dialog", name="Nueva ubicación")
    dialogo.get_by_label("Nombre").fill("Vitrina C · nivel 1")
    dialogo.get_by_label("Descripción").fill("Vitaminas")
    dialogo.get_by_role("button", name="Guardar").click()
    expect(page.get_by_text(re.compile("Ubicación CEN-EXH-01 guardada"))).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Vitrina C · nivel 1"))).to_contain_text("CEN-EXH-01")

    # Lotes y vencimientos
    page.get_by_role("link", name="Lotes y vencimientos").click()
    expect(page.get_by_role("heading", name="Lotes y vencimientos")).to_be_visible()
    vencido = page.get_by_role("row", name=re.compile("L1999"))
    expect(vencido).to_contain_text("Vencido hace 2 días")
    expect(vencido).to_contain_text("Bloqueado para venta")
    expect(page.locator(".kpi").first).to_contain_text("1 lote")
    shot(page, "i02-lotes")
    vencido.get_by_role("button", name="Mover a cuarentena").click()
    dialogo = page.get_by_role("dialog", name="Mover a cuarentena")
    expect(dialogo.get_by_label("Llevar a")).to_contain_text("Cuarentena")
    dialogo.get_by_role("button", name="Mover").click()
    expect(page.get_by_text("Lote movido a cuarentena.")).to_be_visible()
    page.get_by_role("button", name="En cuarentena").click()
    expect(page.get_by_role("row", name=re.compile("L1999"))).to_contain_text("En cuarentena")
    page.get_by_role("button", name="Todos").click()

    # Un lote ámbar en bodega se pasa a exhibición
    ambar = page.get_by_role("row", name=re.compile("AX774"))
    expect(ambar).to_contain_text("47 días")
    ambar.get_by_role("button", name="Pasar a exhibición").click()
    dialogo = page.get_by_role("dialog", name="Pasar a exhibición")
    dialogo.get_by_label("Unidades").fill("50")
    dialogo.get_by_role("button", name="Mover").click()
    expect(page.get_by_text("Lote movido a exhibición.")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("AX774")).first).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("AX774"))).to_have_count(2)

    # Existencias en la ficha del producto
    page.get_by_role("button", name="Ibuprofeno 400 mg").first.click()
    ficha = page.get_by_role("complementary", name="Ficha de Ibuprofeno 400 mg")
    ficha.get_by_role("tab", name="Lotes").click()
    expect(ficha).to_contain_text("Para vender en Sede Centro")
    expect(ficha).to_contain_text("18 cajas + 4 u")
    expect(ficha).to_contain_text("Lote IB402 · Vitrina A · nivel 2")
    shot(page, "i03-ficha-lotes")
    page.context.close()

    # Cajero: ve los lotes, sin costos ni acciones
    page = contexto(b)
    ingresar(page, "cajero@lasalud.demo")
    page.goto(f"{APP}/lotes")
    expect(page.get_by_role("row", name=re.compile("IB402"))).to_be_visible()
    expect(page.get_by_role("columnheader", name="Valor a costo")).to_have_count(0)
    expect(page.get_by_role("button", name="Mover a cuarentena")).to_have_count(0)
    page.context.close()

    cel = contexto(b, 390, 844)
    ingresar(cel, "regente@lasalud.demo")
    cel.goto(f"{APP}/lotes")
    expect(cel.get_by_role("heading", name="Lotes y vencimientos")).to_be_visible()
    shot(cel, "i04-celular-lotes")
    b.close()

terminar()
