"""Recorrido sin internet (F2-01 §12 prueba 11, §9): con la caja abierta se cae la red; se hacen 3 ventas en efectivo que quedan en
la cola del navegador con números del bloque reservado; la página se recarga sin internet y abre con la copia guardada; al volver
la red las ventas se envían en orden, sin duplicados. Al final, otra caja se lleva la última unidad: la línea lo dice (§11)."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def cobrar_exacto(page):
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Impreso").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(cobro).to_be_hidden()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)
    entrar_a_caja(page)
    # La aplicación queda lista para abrir sin internet (service worker y copia del catálogo)
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.wait_for_timeout(1500)
    conexion = page.locator("[data-prueba=conexion]")
    expect(conexion).to_have_text("En línea")

    # Se cae la red
    page.context.set_offline(True)
    expect(conexion).to_contain_text("Sin conexión")
    productos = ["Vitamina C 1 g x 12|Tubo x12", "Loratadina 10 mg|Caja x10", "Ibuprofeno 400 mg|Caja x50"]
    for i, prod in enumerate(productos, start=1):
        escanear(page, CODIGOS[prod])
        expect(lineas(page)).to_have_count(1)
        cobrar_exacto(page)
        expect(page.get_by_text(re.compile(r"Venta guardada sin conexión · Comprobante de venta CV-01-\d+")).last).to_be_visible()
        expect(conexion).to_have_text(f"Sin conexión · {i} venta{'s' if i > 1 else ''} por sincronizar")
    tiquete = page.frame_locator("#tiquete-impresion")
    expect(tiquete.locator("body")).to_contain_text("Sin conexión: se sincroniza al volver el internet")
    expect(tiquete.locator("body")).to_contain_text("No es factura electrónica de venta")
    assert consulta("SELECT count(*) FROM venta WHERE estado = 'finalizada'")[0][0] == "0"
    shot(page, "s01-sin-conexion")

    # Se recarga la página sin internet: abre con la copia guardada y la cola sigue ahí
    page.reload()
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()
    expect(conexion).to_have_text("Sin conexión · 3 ventas por sincronizar")
    expect(page.get_by_role("listbox", name="Productos del catálogo")).to_contain_text("Ibuprofeno 400 mg")

    # Vuelve la red: se sincronizan en orden y sin duplicados
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(conexion).to_have_text("En línea", timeout=20000)
    filas = consulta("SELECT d.numero, v.creada_sin_conexion, v.total FROM venta v JOIN documento_venta d ON d.venta_id = v.id "
                     "WHERE v.estado = 'finalizada' ORDER BY v.finalizada_en")
    assert len(filas) == 3, filas
    numeros = [int(f[0]) for f in filas]
    assert numeros == sorted(numeros) and len(set(numeros)) == 3, numeros
    assert all(f[1] == "True" for f in filas)
    assert [int(f[2]) for f in filas] == [9800, 6900, 12500]

    # Otra caja vendió la última unidad mientras este cliente esperaba
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    expect(lineas(page)).to_have_count(1)
    ejecutar("UPDATE existencia SET unidades = 0 WHERE producto_id IN (SELECT id FROM producto WHERE nombre = 'Protector solar FPS 50')")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(cobro.get_by_role("alert")).to_contain_text("Ya no hay existencia de Protector solar FPS 50. Le mostramos equivalentes.")

    # Sin red el navegador registra errores de conexión (y los de la recarga en vivo del servidor de desarrollo): son esperados
    terminar(("409", "ERR_INTERNET_DISCONNECTED", "WebSocket", "[vite]", "Vite server"))
