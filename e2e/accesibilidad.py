"""Recorrido de accesibilidad AA (F4-01 tarea 6.5): revisión automática con axe-core en tablero, productos, caja y cobro; navegación
con teclado en escritorio (enlace para saltar al contenido, menú con Tab, foco visible) y contraste de los colores del sistema."""
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import APP, contexto, shot, abrir_navegador, terminar, consulta, ingresar, emparejar_caja, entrar_a_caja, revisar_accesibilidad

CSS = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "assets" / "main.css").read_text(encoding="utf-8")
TOKENS = dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})", CSS))
# Texto sobre su fondo: 4,5:1 (WCAG 1.4.3). Anillo de foco y bordes de control: 3:1 (WCAG 1.4.11)
TEXTO = [("texto", "fondo"), ("texto", "superficie"), ("texto-secundario", "fondo"), ("texto-secundario", "superficie-suave"),
         ("texto-apagado", "superficie"), ("texto-apagado", "fondo"), ("texto-apagado", "superficie-suave"), ("marca", "superficie"),
         ("marca", "fondo"), ("superficie", "marca"), ("verde", "verde-fondo"), ("ambar", "ambar-fondo"), ("rojo", "rojo-fondo"),
         ("rojo-texto", "superficie"), ("rojo-texto", "rojo-fondo"), ("azul", "azul-fondo"), ("morado", "morado-fondo"),
         ("celeste", "celeste-fondo"), ("neutro", "neutro-fondo"), ("aviso-texto", "aviso-fondo"), ("superficie", "aviso-boton"),
         ("texto-sobre-oscuro", "marca-oscuro"), ("texto-apagado-oscuro", "marca-oscuro"), ("titulo-grupo-oscuro", "marca-oscuro"),
         ("texto-sobre-oscuro", "marca-medio"), ("texto", "seleccion")]
NO_TEXTO = [("marca", "superficie"), ("marca", "fondo"), ("menta", "marca-oscuro"), ("menta", "marca-medio")]


def luminancia(color):
    c = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a, b):
    la, lb = sorted((luminancia(TOKENS[a]), luminancia(TOKENS[b])), reverse=True)
    return (la + 0.05) / (lb + 0.05)


bajos = [f"{a} sobre {b}: {contraste(a, b):.2f}" for a, b in TEXTO if contraste(a, b) < 4.5]
bajos += [f"{a} sobre {b} (no texto): {contraste(a, b):.2f}" for a, b in NO_TEXTO if contraste(a, b) < 3]
assert not bajos, bajos

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "admin@lasalud.demo")
    page.goto(f"{APP}/tablero")
    expect(page.get_by_role("heading", name=re.compile("Tablero|Buen"))).to_be_visible()
    page.wait_for_timeout(1500)
    revisar_accesibilidad(page, "tablero")
    page.goto(f"{APP}/productos")
    page.wait_for_timeout(1500)
    revisar_accesibilidad(page, "productos")

    # Teclado en escritorio: el primer Tab ofrece saltar el menú; el foco se ve; el menú se recorre con Tab y se abre con Enter
    page.goto(f"{APP}/tablero")
    expect(page.get_by_role("navigation", name="Menú principal")).to_be_visible()
    page.keyboard.press("Tab")
    saltar = page.get_by_role("link", name="Saltar al contenido")
    expect(saltar).to_be_focused()
    expect(saltar).to_be_in_viewport()
    page.keyboard.press("Enter")
    expect(page.locator("main#contenido")).to_be_focused()
    page.keyboard.press("Tab")
    assert page.evaluate("document.querySelector('main').contains(document.activeElement)"), "el Tab siguiente no quedó en el contenido"
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    page.keyboard.press("Shift+Tab")
    for _ in range(60):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.textContent.trim()") == "Productos":
            break
    else:
        raise AssertionError("Con Tab no se llegó a Productos en el menú")
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    shot(page, "a01-foco-menu")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("/productos$"))
    expect(page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Productos", exact=True)).to_have_attribute("aria-current", "page")

    page = contexto(b)
    emparejar_caja(page)
    entrar_a_caja(page)
    page.keyboard.type(CODIGOS["Ibuprofeno 400 mg|Caja x50"], delay=4)
    page.keyboard.press("Enter")
    page.wait_for_timeout(800)
    expect(page.locator(".venta [aria-live=polite]")).to_have_text(re.compile(r"Ibuprofeno 400 mg\. 1 línea en la venta, total \$12\.500"))
    revisar_accesibilidad(page, "caja")
    # Ventanas de la caja: cliente y devolución
    page.keyboard.press("F4")
    expect(page.get_by_role("dialog", name="Cliente")).to_be_visible()
    revisar_accesibilidad(page, "cliente")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+d")
    expect(page.get_by_role("dialog", name="Devolución")).to_be_visible()
    revisar_accesibilidad(page, "devolución")
    page.keyboard.press("Escape")
    page.keyboard.press("F8")
    expect(page.get_by_role("dialog", name="Cobrar")).to_be_visible()
    page.wait_for_timeout(500)
    revisar_accesibilidad(page, "cobro")
    terminar()
