"""Recorrido del ingreso: clave mala, ingreso, recarga con la sesión viva, salir, correo en dos droguerías y menú en celular."""
from playwright.sync_api import sync_playwright, expect
from comun import APP, contexto, shot, abrir_navegador, ingresar, terminar

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.goto(APP)
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()
    page.get_by_label("Correo").fill("regente@lasalud.demo")
    page.get_by_label("Clave").fill("mala-clave-1")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("alert")).to_contain_text("Correo o clave incorrectos")
    shot(page, "01-ingreso-error")
    page.get_by_label("Clave").fill("farmacia2026")
    page.get_by_role("button", name="Ingresar").click()
    # La regente entra a su inicio de farmacia (F4-01 tarea 3.8); el tablero está justo debajo en el menú
    expect(page.get_by_role("heading", name="Temperatura y humedad")).to_be_visible()
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Tablero").click()
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    shot(page, "02-tablero")
    # Recargar conserva la sesión con la cookie de refresh
    page.reload()
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    page.get_by_role("button", name="Salir").click()
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()

    # Correo en dos droguerías
    page.get_by_label("Correo").fill("contador@demo.co")
    page.get_by_label("Clave").fill("farmacia2026")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("heading", name="¿A qué droguería entras?")).to_be_visible()
    shot(page, "03-elegir")
    page.get_by_role("button", name="Droguería San Jorge").click()
    # El contador cae en su inicio, con sus exportes (F3-01 tarea 7.5)
    expect(page.get_by_role("heading", name="Tus exportes")).to_be_visible()

    cel = contexto(b, 390, 844)
    ingresar(cel, "regente@lasalud.demo")
    cel.get_by_role("button", name="Abrir menú").click()
    shot(cel, "04-celular-menu")
    b.close()

terminar()
