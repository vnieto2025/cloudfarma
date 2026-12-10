"""Recorrido de la caja en tablet (F2-01 §12 prueba 13, boceto 04, 09-caja §9.15): 1280 × 800 táctil. Tocar un producto abre su detalle
en un panel con botones grandes de presentación; − / + de 48 px y teclado numérico para la cantidad; deslizar a la izquierda para
quitar; menú ⋯ con las acciones de la barra; ventanas que suben desde abajo; el comprobante sale digital (QR) por defecto."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def deslizar_izquierda(page, locator):
    """ Toque que se arrastra 150 px a la izquierda (TouchEvent real del navegador) """
    locator.evaluate("""(el) => {
      const caja = el.getBoundingClientRect()
      const y = caja.top + caja.height / 2
      const punto = (x) => new Touch({ identifier: 1, target: el, clientX: x, clientY: y })
      el.dispatchEvent(new TouchEvent('touchstart', { touches: [punto(caja.right - 20)], bubbles: true }))
      el.dispatchEvent(new TouchEvent('touchmove', { touches: [punto(caja.right - 170)], bubbles: true }))
      el.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true }))
    }""")


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b, 1280, 800, tactil=True)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page, "Tablet 2", tipo="Tablet")
    entrar_a_caja(page)
    expect(page.get_by_role("contentinfo", name="Atajos de teclado")).to_have_count(0)
    expect(page.get_by_text("Toca un producto para ver su detalle")).to_be_visible()
    expect(page.get_by_role("button", name="Íconos grandes")).to_have_attribute("aria-pressed", "true")
    catalogo = page.get_by_role("listbox", name="Productos del catálogo")

    # Tocar un producto abre su detalle; los botones grandes agregan la presentación
    catalogo.locator("[data-producto='Ibuprofeno 400 mg']").tap()
    panel = page.get_by_role("complementary", name="Detalle del producto")
    expect(panel).to_contain_text("Agregar a la venta")
    page.wait_for_timeout(400)
    shot(page, "t01-tablet-detalle")
    panel.get_by_role("button", name=re.compile(r"^Blíster x10")).tap()
    expect(panel).to_have_count(0)
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("1 × Blíster x10")
    # − / + y teclado numérico
    page.get_by_role("button", name="Una más").tap()
    expect(lineas(page).first).to_contain_text("2 × Blíster x10")
    page.get_by_role("button", name="Cantidad de la línea").tap()
    teclado = page.get_by_role("dialog", name="Cantidad · Ibuprofeno 400 mg")
    teclado.get_by_role("button", name="Borrar").tap()
    teclado.get_by_role("button", name="3", exact=True).tap()
    teclado.get_by_role("button", name="Listo").tap()
    expect(lineas(page).first).to_contain_text("3 × Blíster x10")

    # Deslizar a la izquierda para quitar
    catalogo.locator("[data-producto='Vitamina C 1 g x 12']").tap()
    page.get_by_role("complementary", name="Detalle del producto").get_by_role("button", name=re.compile(r"^Tubo x12")).tap()
    expect(lineas(page)).to_have_count(2)
    deslizar_izquierda(page, lineas(page).nth(1))
    lineas(page).nth(1).locator(".quitar-deslizado").tap()
    expect(lineas(page)).to_have_count(1)
    shot(page, "t02-tablet-venta")

    # Menú ⋯: el cliente sube como panel desde abajo
    page.get_by_role("button", name="Más opciones").tap()
    page.get_by_role("menuitem", name="Cliente").tap()
    cliente = page.get_by_role("dialog", name="Cliente")
    expect(cliente).to_be_visible()
    caja_ventana = cliente.bounding_box()
    assert caja_ventana["y"] + caja_ventana["height"] >= 795, caja_ventana
    cliente.get_by_role("button", name=re.compile("^Cerrar")).tap()

    # Cobro táctil: exacto y el comprobante digital por defecto
    page.get_by_role("button", name=re.compile(r"^Cobrar \$8\.400")).tap()
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro.get_by_role("radio", name="QR en pantalla")).to_have_attribute("aria-checked", "true")
    cobro.get_by_role("button", name=re.compile("^Exacto")).tap()
    cobro.get_by_role("button", name="Finalizar venta").tap()
    qr = page.get_by_role("dialog", name="Comprobante digital")
    expect(qr).to_be_visible()
    shot(page, "t03-tablet-qr")
    assert consulta("SELECT count(*), max(total) FROM venta WHERE estado = 'finalizada'")[0] == ["1", "8400"]

    terminar()
