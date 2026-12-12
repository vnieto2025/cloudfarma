"""Recorrido de cartera y pagos (fase 3, bloque 4; boceto 19): la regente recibe una factura a crédito de Distribuidora Andina y
queda en la cartera por pagar; la paga en dos partes desde dos cuentas con soporte (queda pagada), anula un pago (el saldo se
reabre y el dinero vuelve al banco), crea una cuenta bancaria con saldo inicial, registra una comisión y exporta la cartera."""
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ingresar

UBIC = {n: i for n, i in consulta("SELECT u.nombre, u.id FROM ubicacion u JOIN empresa e ON e.id = u.empresa_id WHERE e.nit = '900123456'")}
SOPORTE = Path(__file__).resolve().parent / "capturas" / "soporte-pago.pdf"


def saldo_banco(nombre):
    return int(consulta(f"SELECT COALESCE(sum(m.valor), 0) FROM movimiento_bancario m JOIN cuenta_bancaria c ON c.id = m.cuenta_bancaria_id "
                        f"WHERE c.nombre = '{nombre}'")[0][0])


def elegir_banco(panel, nombre):
    selector = panel.get_by_label("Pagar desde")
    selector.select_option(selector.locator("option", has_text=nombre).get_attribute("value"))


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    SOPORTE.parent.mkdir(exist_ok=True)
    SOPORTE.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n")
    ingresar(page, "regente@lasalud.demo")

    # Compra a crédito: 10 cajas de ibuprofeno a $9.100
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Compras").click()
    page.get_by_role("button", name="+ Nueva compra").click()
    page.get_by_label("Proveedor").select_option(label="Distribuidora Andina S.A.S.")
    page.get_by_label("Forma de pago").select_option("credito")
    page.get_by_label("Factura", exact=True).fill("FE-55102")
    page.get_by_label("Agregar producto de la factura").fill("Ibuprofeno 400")
    page.get_by_role("option", name="Ibuprofeno 400 mg").first.click()
    page.get_by_label("Cantidad de Ibuprofeno 400 mg").fill("10")
    page.get_by_label("Lote de Ibuprofeno 400 mg").fill("IB600")
    page.get_by_label("Vencimiento de Ibuprofeno 400 mg").fill("2028-05-31")
    page.get_by_label("Ubicación de Ibuprofeno 400 mg").select_option(UBIC["Bodega"])
    page.locator('input[aria-label^="Costo por"][aria-label$="de Ibuprofeno 400 mg"]').fill("9100")
    expect(page.get_by_text("Guardado", exact=True)).to_be_visible()
    page.get_by_role("complementary", name="Resumen de la compra").get_by_role("button", name="Confirmar recepción").click()
    expect(page.get_by_text("Recepción confirmada: la mercancía entró al inventario.")).to_be_visible()

    # Cartera por pagar
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Cartera y pagos").click()
    expect(page.get_by_role("heading", name="Cartera y pagos")).to_be_visible()
    expect(page.locator(".kpi").filter(has_text="Por pagar")).to_contain_text("$91.000")
    expect(page.locator(".kpi").filter(has_text="Saldo en bancos")).to_contain_text("$6.420.000")
    fila = page.get_by_role("row", name=re.compile("Distribuidora Andina S.A.S. FE-55102"))
    expect(fila).to_contain_text("Pendiente")
    panel = page.get_by_role("complementary", name=re.compile("Pagar a Distribuidora Andina"))
    expect(panel).to_contain_text("$91.000")

    # Primer pago parcial desde Nequi, con soporte
    elegir_banco(panel, "Nequi negocio")
    panel.get_by_role("button", name="Abono parcial").click()
    expect(panel.get_by_label("Valor")).to_be_focused()
    panel.get_by_label("Valor").fill("40000")
    expect(panel.get_by_role("button", name="Registrar pago")).to_be_disabled()
    panel.get_by_label("Soporte del pago").set_input_files(str(SOPORTE))
    expect(panel).to_contain_text("soporte-pago.pdf")
    shot(page, "ca01-pago-parcial")
    panel.get_by_role("button", name="Registrar pago").click()
    expect(page.get_by_text("Pago registrado. Saldo $51.000.")).to_be_visible()
    expect(fila).to_contain_text("Abono parcial")
    assert saldo_banco("Nequi negocio") == 1_520_000 - 40_000

    # Segundo pago por el resto desde Bancolombia: queda pagada
    elegir_banco(panel, "Bancolombia")
    expect(panel.get_by_label("Valor")).to_have_value("51000")
    panel.get_by_label("Soporte del pago").set_input_files(str(SOPORTE))
    panel.get_by_role("button", name="Registrar pago").click()
    expect(page.get_by_text("Pago registrado: la factura quedó pagada.")).to_be_visible()
    expect(fila).to_contain_text("Pagada")
    assert saldo_banco("Bancolombia · cuenta empresa") == 4_900_000 - 51_000
    assert consulta("SELECT count(*) FROM pago_proveedor")[0][0] == "2"

    # Anular el primer pago: no se borra, el saldo se reabre y el dinero vuelve a Nequi
    pagado = page.get_by_role("complementary", name=re.compile("Pagado a Distribuidora Andina"))
    pagado.get_by_role("list", name="Pagos").get_by_role("listitem").first.get_by_role("button", name="Anular").click()
    dialogo = page.get_by_role("dialog", name="Anular pago")
    dialogo.get_by_label("Motivo").fill("La transferencia de Nequi fue rechazada")
    dialogo.get_by_role("button", name="Anular pago").click()
    expect(page.get_by_text("Pago anulado: el saldo de la factura se reabrió.")).to_be_visible()
    expect(fila).to_contain_text("$40.000")
    expect(page.get_by_text(re.compile("Anulado: La transferencia de Nequi"))).to_be_visible()
    assert consulta("SELECT count(*) FROM pago_proveedor_anulacion")[0][0] == "1"
    assert saldo_banco("Nequi negocio") == 1_520_000
    shot(page, "ca02-por-pagar")

    # Exportar la cartera por pagar para el contador
    with page.expect_download() as descarga:
        page.get_by_role("button", name="Exportar").click()
    assert descarga.value.suggested_filename.startswith("cartera-por-pagar-")

    # Por cobrar
    page.get_by_role("tab", name="Por cobrar a clientes").click()
    expect(page.locator(".kpi").filter(has_text="Por cobrar")).to_be_visible()

    # Bancos: cuenta nueva con saldo inicial y una comisión
    page.get_by_role("tab", name="Bancos").click()
    page.get_by_role("button", name="+ Nueva cuenta").click()
    cuenta = page.get_by_role("dialog", name="Nueva cuenta bancaria")
    cuenta.get_by_label("Nombre").fill("Davivienda ahorros")
    cuenta.get_by_label("Banco").fill("Davivienda")
    cuenta.get_by_label("Tipo").select_option("ahorros")
    cuenta.get_by_label("Número (se guardan los últimos 4 dígitos)").fill("0570-1234-9876")
    cuenta.get_by_label("Saldo inicial").fill("500000")
    cuenta.get_by_label("De dónde sale el saldo inicial").fill("Extracto al 30 de noviembre")
    cuenta.get_by_role("button", name="Guardar cuenta").click()
    expect(cuenta).to_be_hidden()
    expect(page.get_by_role("heading", name="Davivienda ahorros")).to_be_visible()
    expect(page.get_by_role("list", name="Cuentas bancarias")).to_contain_text("termina en 9876")
    page.get_by_role("button", name="Registrar movimiento").click()
    mov = page.get_by_role("dialog", name=re.compile("Movimiento · Davivienda"))
    mov.get_by_role("radio", name="Egreso").click()
    mov.get_by_label("Valor").fill("4500")
    mov.get_by_label("Motivo").fill("Comisión del banco")
    mov.get_by_role("button", name="Registrar").click()
    expect(mov).to_be_hidden()
    expect(page.get_by_role("row", name=re.compile("Egreso.*Comisión del banco"))).to_contain_text("$495.500")
    assert saldo_banco("Davivienda ahorros") == 495_500
    shot(page, "ca03-bancos")

    b.close()
terminar()
