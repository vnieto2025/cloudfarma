"""Recorrido del bloque 3 en la caja (F2-01 §12 pruebas 4 y 7, §2.4 y §2.5): F3 consulta sin agregar; cliente con lista de
precios (los precios se recalculan y el cliente sale en el comprobante); descuento manual por línea; código no encontrado
sin permiso de catálogo; existencia parcial y agotado como venta perdida; en modo POS electrónico, al cruzar 5 UVT la
cabecera dice factura y F8 pide los datos del cliente antes de cobrar."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
EMPRESA = consulta("SELECT id FROM empresa WHERE nit = '900123456'")[0][0]


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def total_en_pantalla(page):
    return int(re.sub(r"\D", "", page.locator("[data-prueba=total]").inner_text()))


def cobrar_exacto(page):
    page.keyboard.press("F8")
    dialogo = page.get_by_role("dialog", name="Cobrar")
    expect(dialogo).to_be_visible()
    page.keyboard.press("F9")
    dialogo.get_by_role("radio", name="Ninguno").click()
    dialogo.get_by_role("button", name="Finalizar venta").click()
    expect(dialogo).to_be_hidden()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    page.on("console", lambda m: print("CONSOLE", m.type, m.text) if m.type == "error" else None)
    emparejar_caja(page)
    entrar_a_caja(page)
    buscador = page.get_by_label("Buscar · prefijos 5u, 2b, 1c")

    # F3: consultar precio no agrega nada a la venta
    page.keyboard.press("F3")
    expect(page.get_by_text("Consultando precio…")).to_be_visible()
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    expect(page.get_by_text("Loratadina 10 mg: Caja x10 $6.900")).to_be_visible()
    expect(lineas(page)).to_have_count(0)
    expect(page.get_by_text("Consultando precio…")).to_be_hidden()

    # Prueba 7: cliente con lista de precios; al asignarlo los precios se recalculan
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    assert total_en_pantalla(page) == 12500 + 6900
    page.keyboard.press("F4")
    cliente = page.get_by_role("dialog", name="Cliente")
    expect(cliente.get_by_label("Cédula o NIT")).to_be_focused()
    cliente.get_by_label("Cédula o NIT").fill("52.381.904")
    page.keyboard.press("Enter")
    ficha = cliente.get_by_role("region", name="Ficha del cliente")
    expect(ficha).to_contain_text("María Rodríguez Pérez")
    expect(ficha).to_contain_text("Adulto mayor")
    shot(page, "c07-ventana-cliente")
    page.keyboard.press("Enter")
    expect(cliente).to_be_hidden()
    expect(page.get_by_text("Cliente: María Rodríguez Pérez · 2 líneas con precio de su lista")).to_be_visible()
    expect(page.locator("[data-prueba=cliente]")).to_contain_text("María Rodríguez Pérez")
    expect(page.get_by_label("Lista de precios")).to_have_value(re.compile(".+"))
    assert total_en_pantalla(page) == 11500 + 6300
    expect(buscador).to_be_focused()

    # Descuento manual del 5 % en la línea de loratadina (bajo el tope del rol: sin supervisor)
    lineas(page).nth(1).click()
    lineas(page).nth(1).get_by_role("button", name="Descuento").click()
    descuento = page.get_by_role("dialog", name="Descuento · Loratadina 10 mg")
    descuento.get_by_label("Porcentaje").fill("5")
    expect(descuento).to_contain_text("la línea queda en $5.985")
    descuento.get_by_role("button", name="Aplicar").click()
    expect(lineas(page).nth(1)).to_contain_text("Descuento 5 % −$315")
    assert total_en_pantalla(page) == 11500 + 5985
    cobrar_exacto(page)
    expect(page.get_by_text(re.compile("Venta registrada · Comprobante de venta"))).to_be_visible()
    venta = consulta("SELECT v.total, v.descuentos, c.nombre, l.nombre FROM venta v JOIN cliente c ON c.id = v.cliente_id "
                     "JOIN lista_precios l ON l.id = v.lista_precios_id WHERE v.estado = 'finalizada' ORDER BY v.finalizada_en DESC LIMIT 1")[0]
    assert venta == [str(11500 + 5985), "315", "María Rodríguez Pérez", "Adulto mayor"], venta
    expect(page.locator("[data-prueba=cliente]")).to_contain_text("Consumidor final")

    # Código no encontrado: aviso que no frena; el cajero no puede asignar códigos
    escanear(page, "7700000000000")
    expect(page.get_by_text("Código 7700000000000 sin producto.")).to_be_visible()
    page.get_by_role("button", name="Resolver código").click()
    resolver = page.get_by_role("dialog", name="Código no encontrado")
    expect(resolver).to_contain_text("No está en el catálogo de la droguería ni en el catálogo maestro.")
    expect(resolver).to_contain_text("Su usuario no puede crear productos ni asignar códigos.")
    page.keyboard.press("Escape")
    expect(buscador).to_be_focused()

    # Existencia parcial: se piden 12 tubos de vitamina C y solo hay 2: se venden los 2 y el resto queda como venta perdida
    page.get_by_label("Cantidad", exact=True).fill("12")
    buscador.focus()
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    expect(lineas(page)).to_have_count(0)
    page.get_by_role("button", name="Vender lo que hay").click()
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("2 × Tubo x12")
    perdidas = consulta("SELECT resultado, unidades FROM venta_perdida ORDER BY creado_en")
    assert perdidas and perdidas[-1][0] == "parcial", perdidas

    # Agotado: no se llevó nada → venta perdida
    ejecutar(f"UPDATE existencia SET unidades = 0 WHERE producto_id IN (SELECT id FROM producto WHERE nombre = 'Loratadina 10 mg' "
             f"AND empresa_id = '{EMPRESA}')")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(1500)
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    expect(page.get_by_role("button", name="No se llevó nada")).to_be_visible()
    page.get_by_role("button", name="No se llevó nada").click()
    expect(page.get_by_text("Se registró la venta perdida de Loratadina 10 mg.")).to_be_visible()
    assert consulta("SELECT resultado, unidades FROM venta_perdida ORDER BY creado_en DESC LIMIT 1")[0] == ["nada", "10"]
    cobrar_exacto(page)

    # Prueba 4: modo POS electrónico; al pasar 5 UVT sale factura y F8 pide los datos del cliente
    ejecutar(f"UPDATE config_facturacion SET modo = 'pos_electronico', conector = 'simulado' WHERE empresa_id = '{EMPRESA}'")
    page.reload()
    expect(page.locator("[data-prueba=documento]")).to_have_text("Tiquete POS electrónico")
    page.get_by_label("Cantidad", exact=True).fill("6")
    buscador.focus()
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    expect(page.locator("[data-prueba=documento]")).to_have_text("Tiquete POS electrónico")
    page.get_by_role("button", name="Una más").click()
    expect(page.locator("[data-prueba=documento]")).to_have_text("Factura electrónica de venta")
    expect(page.get_by_text(re.compile("Superó el tope del tiquete POS"))).to_be_visible()
    page.keyboard.press("F8")
    cliente = page.get_by_role("dialog", name="Cliente")
    expect(cliente).to_contain_text("Para la factura electrónica faltan: datos del cliente.")
    cliente.get_by_label("Cédula o NIT").fill("900.482.117")
    page.keyboard.press("Enter")
    expect(cliente).to_contain_text("Hogar Geriátrico Los Almendros S.A.S.")
    expect(cliente.get_by_text("Faltan 2 campos obligatorios")).to_be_visible()
    expect(cliente.get_by_label(re.compile("^Correo para la factura"))).to_have_class(re.compile("rojo"))
    expect(cliente.get_by_role("button", name="Asignar a la venta", exact=True)).to_be_disabled()
    cliente.get_by_label(re.compile("^Correo para la factura")).fill("compras@almendros.co")
    cliente.get_by_label(re.compile("^Municipio")).fill("Medellín")
    shot(page, "c08-cliente-factura")
    cliente.get_by_role("button", name="Guardar y asignar a la venta").click()
    # Con los datos completos sigue directo al cobro
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    expect(cobro).to_contain_text("Hogar Geriátrico Los Almendros S.A.S.")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada · Factura electrónica de venta"))).to_be_visible()
    fila = consulta("SELECT d.tipo, c.correo, c.municipio FROM documento_venta d JOIN venta v ON v.id = d.venta_id JOIN cliente c ON c.id = v.cliente_id "
                    "ORDER BY v.finalizada_en DESC LIMIT 1")[0]
    assert fila == ["factura", "compras@almendros.co", "Medellín"], fila

    terminar()
