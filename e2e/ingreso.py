"""Recorrido del ingreso: clave mala, ingreso, recarga con la sesión viva, salir, correo en dos droguerías y menú en celular."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

APP = os.getenv("E2E_APP", "http://localhost:5173")
OUT = Path(__file__).resolve().parent / "capturas"
OUT.mkdir(exist_ok=True)
errores = []

with sync_playwright() as p:
    b = p.chromium.launch(channel=os.getenv("E2E_NAVEGADOR", "msedge"))
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    page.goto(APP)
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()
    page.get_by_label("Correo").fill("admin@lasalud.demo")
    page.get_by_label("Clave").fill("mala-clave-1")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("alert")).to_contain_text("Correo o clave incorrectos")
    page.screenshot(path=str(OUT / "01-ingreso-error.png"))
    page.get_by_label("Clave").fill("farmacia2026")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    page.screenshot(path=str(OUT / "02-tablero.png"))
    # Recargar conserva la sesión con la cookie de refresh
    page.reload()
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    expect(page.get_by_role("navigation", name="Menú principal")).to_contain_text("Tablero")
    page.get_by_role("button", name="Salir").click()
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()

    # Correo en dos droguerías
    page.get_by_label("Correo").fill("contador@demo.co")
    page.get_by_label("Clave").fill("farmacia2026")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("heading", name="¿A qué droguería entras?")).to_be_visible()
    page.screenshot(path=str(OUT / "03-elegir.png"))
    page.get_by_role("button", name="Droguería San Jorge").click()
    expect(page.get_by_text("Tu rol aún no tiene pantallas")).to_be_visible()
    page.screenshot(path=str(OUT / "04-contador.png"))

    cel = b.new_page(viewport={"width": 390, "height": 844})
    cel.goto(APP)
    cel.get_by_label("Correo").fill("regente@lasalud.demo")
    cel.get_by_label("Clave").fill("farmacia2026")
    cel.get_by_role("button", name="Ingresar").click()
    expect(cel.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    cel.get_by_role("button", name="Abrir menú").click()
    cel.screenshot(path=str(OUT / "05-celular-menu.png"))
    b.close()

print("errores de consola:", [e for e in errores if "401" not in e])
print("ok")
