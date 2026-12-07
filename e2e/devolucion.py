"""Recorrido de devolución y anulación (F2-01 §12 pruebas 9 y 10, boceto 08): Ctrl+D, se escanea el QR del comprobante,
un blíster apto vuelve al mismo lote y un protector no apto sale como merma; el cajero necesita al supervisor; el dinero
sale proporcional por Nequi y efectivo; se imprime el comprobante de devolución. Después se anula una venta del turno."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}


def unidades(producto, lote):
    return int(consulta("SELECT COALESCE(SUM(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id "
                        f"WHERE p.nombre = '{producto}' AND l.numero = '{lote}'")[0][0])


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def supervisor(page):
    dialogo = page.get_by_role("dialog", name="Autorización del supervisor")
    dialogo.get_by_label("Motivo").fill("Devolución en caja")
    dialogo.get_by_label("Correo del supervisor").fill("regente@lasalud.demo")
    dialogo.get_by_label("Clave del supervisor").fill("farmacia2026")
    dialogo.get_by_role("button", name="Autorizar").click()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)
    entrar_a_caja(page)
    buscador = page.get_by_label("Buscar · prefijos 5u, 2b, 1c")

    # Venta: 2 blísteres de ibuprofeno + protector solar, Nequi $20.000 y el resto en efectivo
    buscador.press_sequentially("2b", delay=90)
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    cobro.get_by_role("button", name="Nequi").click()
    cobro.get_by_label("Valor").fill("20.000")
    cobro.get_by_role("button", name="Agregar pago").click()
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    token = consulta("SELECT token_publico FROM venta WHERE estado = 'finalizada' ORDER BY finalizada_en DESC LIMIT 1")[0][0]
    ib402, ps801 = unidades("Ibuprofeno 400 mg", "IB402"), unidades("Protector solar FPS 50", "PS801")

    # Prueba 9: Ctrl+D y se escanea el QR del comprobante
    page.keyboard.press("Control+d")
    dialogo = page.get_by_role("dialog", name="Devolución")
    expect(dialogo.get_by_label(re.compile("^Buscar venta"))).to_be_focused()
    escanear(page, f"http://localhost:5180/c/{token}")
    expect(dialogo).to_contain_text("Genera: Comprobante de devolución")
    expect(dialogo).to_contain_text("Dentro de 30 días")
    dialogo.get_by_role("button", name="Más Ibuprofeno 400 mg").click()
    expect(dialogo.get_by_label("Cantidad a devolver de Ibuprofeno 400 mg")).to_have_text("1 blíster")
    dialogo.get_by_role("button", name="Más Protector solar FPS 50").click()
    dialogo.get_by_role("radiogroup", name="Estado de Protector solar FPS 50").get_by_role("radio", name="No apto · merma").click()
    dialogo.get_by_role("radio", name="Cliente desistió").click()
    expect(dialogo.locator("[data-prueba=total-devolucion]")).to_have_text("$41.300")
    expect(dialogo).to_contain_text("Requiere autorización del supervisor")
    shot(page, "c12-devolucion")
    dialogo.get_by_role("button", name=re.compile("^Confirmar devolución")).click()
    supervisor(page)
    expect(page.get_by_text(re.compile(r"Devolución registrada · Comprobante de devolución DV-01-\d+"))).to_be_visible()
    expect(page.get_by_text(re.compile(r"en Nequi y .* en Efectivo"))).to_be_visible()
    tiquete = page.frame_locator("#tiquete-impresion")
    expect(tiquete.locator("body")).to_contain_text("Comprobante de devolución")
    expect(tiquete.locator("body")).to_contain_text("merma")
    # El blíster volvió al mismo lote; el protector entró y salió como merma
    assert unidades("Ibuprofeno 400 mg", "IB402") == ib402 + 10
    assert unidades("Protector solar FPS 50", "PS801") == ps801
    assert consulta("SELECT estado FROM venta WHERE token_publico = '" + token + "'")[0][0] == "con_devolucion"

    # Prueba 10: anular una venta del turno con supervisor
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    vc = unidades("Vitamina C 1 g x 12", "VC015")
    page.keyboard.press("Control+d")
    dialogo = page.get_by_role("dialog", name="Devolución")
    recientes = dialogo.get_by_role("list", name="Ventas recientes de esta caja")
    expect(recientes.get_by_role("button").first).to_contain_text("CV-01-2")
    recientes.get_by_role("button").first.click()
    dialogo.get_by_role("radio", name="Error de precio").click()
    shot(page, "c13-anular")
    dialogo.get_by_role("button", name="Anular venta").click()
    supervisor(page)
    expect(page.get_by_text(re.compile(r"Venta anulada · Comprobante de devolución"))).to_be_visible()
    assert unidades("Vitamina C 1 g x 12", "VC015") == vc + 12
    assert consulta("SELECT count(*) FROM venta WHERE estado = 'anulada'")[0][0] == "1"

    terminar()
