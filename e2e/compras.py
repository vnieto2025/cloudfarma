"""Recorrido de compras (fase 3, bloque 1; modulos/11-04, boceto 14): la regente registra la factura de Distribuidora Andina a
crédito con tres productos; los avisos piden lote y cadena de frío y muestran la subida de costo; la compra se guarda sola y se
retoma desde la lista; se cambia el precio de venta y se confirma la recepción. Después Bodega devuelve una insulina al proveedor
con autorización de la regente, y se crea un proveedor nuevo con su dígito de verificación."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ingresar, digito_nit

UBIC = {n: i for n, i in consulta("SELECT u.nombre, u.id FROM ubicacion u JOIN empresa e ON e.id = u.empresa_id WHERE e.nit = '900123456'")}


def unidades(producto, lote):
    return int(consulta("SELECT COALESCE(SUM(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id "
                        f"WHERE p.nombre = '{producto}' AND l.numero = '{lote}'")[0][0])


def agregar(page, texto, producto):
    buscador = page.get_by_label("Agregar producto de la factura")
    buscador.fill(texto)
    page.get_by_role("option", name=producto).first.click()
    expect(page.get_by_label(f"Cantidad de {producto}")).to_be_focused()


def linea(page, producto, cantidad, lote, vence, ubicacion, costo):
    page.get_by_label(f"Cantidad de {producto}").fill(str(cantidad))
    if lote:
        page.get_by_label(f"Lote de {producto}").fill(lote)
        page.get_by_label(f"Vencimiento de {producto}").fill(vence)
    page.get_by_label(f"Ubicación de {producto}").select_option(UBIC[ubicacion])
    page.locator(f'input[aria-label^="Costo por"][aria-label$="de {producto}"]').fill(str(costo))


def guardado(page):
    expect(page.get_by_text("Guardado", exact=True)).to_be_visible()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Compras").click()
    expect(page.get_by_role("heading", name="Compras", exact=True)).to_be_visible()
    expect(page.get_by_text("Todavía no hay compras")).to_be_visible()
    page.get_by_role("button", name="+ Nueva compra").click()

    # Encabezado: el proveedor con plazo deja la compra a crédito con su vencimiento
    page.get_by_label("Proveedor").select_option(label="Distribuidora Andina S.A.S.")
    page.get_by_label("Forma de pago").select_option("credito")
    expect(page.get_by_label("Plazo (días)")).to_have_value("30")
    page.get_by_label("Factura", exact=True).fill("FE-55231")

    agregar(page, "Ibuprofeno 400", "Ibuprofeno 400 mg")
    linea(page, "Ibuprofeno 400 mg", 10, "IB519", "2028-05-31", "Bodega", 9100)
    agregar(page, "Loratadina", "Loratadina 10 mg")
    linea(page, "Loratadina 10 mg", 20, None, None, "Vitrina A · nivel 2", 4050)
    agregar(page, "Insulina", "Insulina glargina 100 UI/mL")
    linea(page, "Insulina glargina 100 UI/mL", 4, "IG330", "2027-03-31", "Nevera 1", 80500)
    guardado(page)

    resumen = page.get_by_role("complementary", name="Resumen de la compra")
    expect(resumen).to_contain_text("1 producto sin lote ni vencimiento")
    expect(resumen).to_contain_text(re.compile(r"Ibuprofeno 400 mg subió [\d,]+ % de costo"))
    expect(resumen).to_contain_text("Insulina glargina 100 UI/mL: verificar cadena de frío")
    expect(resumen.get_by_role("button", name="Confirmar recepción")).to_be_disabled()
    # 10 × 9.100 + 20 × 4.050 + 4 × 80.500
    expect(resumen).to_contain_text("$494.000")
    expect(page.get_by_text(re.compile(r"▲ [\d,]+ % vs\. costo actual"))).to_be_visible()
    expect(page.get_by_text("Margen 27,2 %")).to_be_visible()  # (12.500 − 9.100) / 12.500
    shot(page, "f3-compra-en-registro")

    # Se guardó sola: se sale y se retoma desde la lista
    page.get_by_role("button", name="Volver a compras").click()
    pendiente = page.get_by_role("region", name="Compras en registro")
    expect(pendiente).to_contain_text("Distribuidora Andina S.A.S. · factura FE-55231 · 3 productos")
    pendiente.get_by_role("button", name="Continuar").click()
    expect(page.get_by_label("Lote de Loratadina 10 mg")).to_have_attribute("placeholder", "Falta lote")
    page.get_by_label("Lote de Loratadina 10 mg").fill("L2412")
    page.get_by_label("Vencimiento de Loratadina 10 mg").fill("2027-11-30")
    page.get_by_label("Precio de venta de Ibuprofeno 400 mg").fill("13000")
    guardado(page)
    expect(page.get_by_text("Margen 30 %")).to_be_visible()
    expect(resumen).not_to_contain_text("sin lote")
    resumen.get_by_role("button", name="Confirmar recepción").click()
    expect(page.get_by_text("Recepción confirmada: la mercancía entró al inventario.")).to_be_visible()

    detalle = page.get_by_role("complementary", name=re.compile("Distribuidora Andina S.A.S. · factura FE-55231"))
    expect(detalle).to_contain_text("Crédito 30 días")
    expect(detalle).to_contain_text("10 × Caja x50 · lote IB519")
    assert unidades("Ibuprofeno 400 mg", "IB519") == 500
    assert unidades("Loratadina 10 mg", "L2412") == 200
    assert unidades("Insulina glargina 100 UI/mL", "IG330") == 4
    assert consulta("SELECT pe.precio_base FROM presentacion pe JOIN producto p ON p.id = pe.producto_id JOIN empresa e ON e.id = p.empresa_id "
                    "WHERE e.nit = '900123456' AND p.nombre = 'Ibuprofeno 400 mg' AND pe.nombre = 'Caja x50'")[0][0] == "13000"
    page.evaluate("window.print = () => { window.__etiquetas = document.querySelectorAll('.etiquetas-impresion .etiqueta').length }")
    detalle.get_by_role("button", name="Imprimir etiquetas de lo recibido").click()
    page.wait_for_function("() => window.__etiquetas > 0")
    shot(page, "f3-compra-confirmada")

    # Bodega devuelve una insulina al proveedor; su rol lo hace con supervisor
    bodega = contexto(b)
    ingresar(bodega, "bodega@lasalud.demo")
    bodega.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Compras").click()
    bodega.get_by_role("cell", name=re.compile("Distribuidora Andina S.A.S.")).click()
    panel = bodega.get_by_role("complementary", name=re.compile("factura FE-55231"))
    expect(panel).to_contain_text("Los costos y márgenes los ven solo los roles con permiso.")
    panel.get_by_role("button", name="Devolver al proveedor").click()
    dialogo = bodega.get_by_role("dialog", name="Devolver a Distribuidora Andina S.A.S.")
    dialogo.get_by_label("Unidades de Insulina glargina 100 UI/mL").fill("1")
    dialogo.get_by_label("Motivo").select_option("averiado")
    expect(dialogo).to_contain_text("Total a devolver: $80.500")
    dialogo.get_by_role("button", name="Devolver al proveedor").click()
    autorizar = bodega.get_by_role("dialog", name="Autorización del supervisor")
    autorizar.get_by_label("Motivo").fill("Llegó con el empaque roto")
    autorizar.get_by_label("Correo del supervisor").fill("regente@lasalud.demo")
    autorizar.get_by_label("Clave del supervisor").fill("farmacia2026")
    autorizar.get_by_role("button", name="Autorizar").click()
    expect(bodega.get_by_text("Devolución al proveedor registrada.")).to_be_visible()
    expect(panel).to_contain_text("Devuelto al proveedor")
    assert unidades("Insulina glargina 100 UI/mL", "IG330") == 3

    # Proveedor nuevo: el dígito de verificación se calcula al escribir el NIT
    bodega.get_by_role("button", name="Proveedores").click()
    proveedores = bodega.get_by_role("dialog", name="Proveedores")
    expect(proveedores).to_contain_text("Distribuidora Andina S.A.S.")
    proveedores.get_by_role("button", name="+ Nuevo proveedor").click()
    nuevo = bodega.get_by_role("dialog", name="Nuevo proveedor")
    nuevo.get_by_label("NIT (sin dígito de verificación)").fill("901234567")
    expect(nuevo).to_contain_text(f"Dígito de verificación: {digito_nit('901234567')}")
    nuevo.get_by_label("Razón social").fill("Laboratorios del Caribe S.A.S.")
    nuevo.get_by_label("Plazo de pago (días)").fill("45")
    nuevo.get_by_role("button", name="Guardar").click()
    expect(bodega.get_by_role("dialog", name="Proveedores")).to_contain_text("Laboratorios del Caribe S.A.S.")
    expect(bodega.get_by_role("dialog", name="Proveedores")).to_contain_text(f"901234567-{digito_nit('901234567')}")
    b.close()

terminar()
