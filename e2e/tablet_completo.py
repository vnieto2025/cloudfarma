"""Recorrido completo de la caja en tablet (F4-01 bloque 6; F2-01 §12 pruebas 1 a 12 repetidas en una pantalla táctil de 1280 × 800):
lector y prefijos, pago mixto, factura al pasar 5 UVT, fórmula y controlado, cliente con lista, venta en espera, devolución y
anulación con supervisor, venta sin internet y la última unidad vendida en otra caja. También lo de la fase 3 en la tablet: venta a
crédito, abono, gasto con la foto del recibo, liquidación por vencimiento y descuento al total. En cada pantalla se revisa que los
controles midan al menos 44 px, que el teclado en pantalla no tape el cobro y que axe no encuentre problemas serios.
Con E2E_MOTOR=webkit corre igual en el motor de Safari (iPad): allí no hay impresión silenciosa y el comprobante sale por QR."""
import re
import tempfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect
from comun import (contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, ingresar,
                   revisar_accesibilidad, es_webkit)

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
EMPRESA = consulta("SELECT id FROM empresa WHERE nit = '900123456'")[0][0]
MARIA = "52.381.904"
FOTO = Path(tempfile.gettempdir()) / "tablet_soporte.jpg"
Image.new("RGB", (800, 600), (240, 240, 230)).save(FOTO, "JPEG")
MOTOR = "webkit" if es_webkit() else "edge"
pequenos = {}


def escanear(page, codigo):
    """ El lector Bluetooth de la tablet escribe como un teclado: caracteres seguidos y Enter """
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def total_en_pantalla(page):
    return int(re.sub(r"\D", "", page.locator("[data-prueba=total]").inner_text()))


def medir_toques(page, pantalla, dentro=".pantalla-caja"):
    """ Áreas de toque de al menos 44 × 44 px (F4-01 tarea 6.3, WCAG 2.5.5); una casilla cuenta con su etiqueta """
    malos = page.evaluate("""(sel) => {
      const raices = [...document.querySelectorAll(sel)]
      const vistos = new Set()
      const fuera = []
      for (const raiz of raices) for (const el of raiz.querySelectorAll('button, [role=radio], [role=menuitem], [role=option], a[href], input:not([type=hidden]), select, textarea')) {
        if (vistos.has(el) || el.closest('.visually-hidden') || el.closest('[aria-hidden=true]')) continue
        vistos.add(el)
        const blanco = ['checkbox', 'radio'].includes(el.type) && el.closest('label') ? el.closest('label') : el
        const r = blanco.getBoundingClientRect()
        const s = getComputedStyle(el)
        if (!r.width || !r.height || s.visibility === 'hidden' || s.display === 'none') continue
        if (r.height < 44 || r.width < 44) fuera.push(`${(el.getAttribute('aria-label') || el.textContent || el.id || el.name || el.tagName).trim().replace(/\\s+/g, ' ').slice(0, 40)} (${Math.round(r.width)}×${Math.round(r.height)})`)
      }
      return fuera
    }""", dentro)
    if malos:
        pequenos[pantalla] = malos


def ventana_abajo(page, dialogo):
    """ En tablet las ventanas suben desde abajo y caben en la pantalla """
    caja = dialogo.bounding_box()
    alto = page.viewport_size["height"]
    assert caja["y"] >= 0 and caja["y"] + caja["height"] >= alto - 5, caja


def tocar_cobrar(page):
    boton = page.get_by_role("button", name=re.compile(r"^Cobrar \$"))
    try:
        expect(boton).to_be_enabled()
    except AssertionError:
        shot(page, f"tc-error-{MOTOR}")
        print("VENTA:", page.get_by_role("region", name="Venta actual").inner_text()[:600])
        raise
    boton.tap()
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    return cobro


def finalizar_exacto(cobro, comprobante="Ninguno"):
    cobro.get_by_role("button", name=re.compile("^Exacto")).tap()
    expect(cobro.locator("[data-prueba=cambio]")).to_have_text("$0")
    cobro.get_by_role("radio", name=comprobante).tap()
    cobro.get_by_role("button", name=re.compile("^Finalizar venta")).tap()


def venta_registrada(page):
    expect(page.get_by_text(re.compile("Venta registrada")).last).to_be_visible()


def menu(page, opcion):
    page.get_by_role("button", name="Más opciones").tap()
    page.get_by_role("menuitem", name=opcion).tap()


def asignar_cliente(page, documento, nombre):
    menu(page, "Cliente")
    cliente = page.get_by_role("dialog", name="Cliente")
    ventana_abajo(page, cliente)
    cliente.get_by_label("Cédula o NIT").fill(documento)
    cliente.get_by_role("button", name=re.compile("^Buscar")).tap()
    expect(cliente.get_by_role("region", name="Ficha del cliente")).to_contain_text(nombre)
    medir_toques(page, "cliente", "dialog[open]")
    cliente.get_by_role("button", name="Asignar a la venta", exact=True).tap()
    expect(cliente).to_be_hidden()


def supervisor(page, motivo):
    dialogo = page.get_by_role("dialog", name="Autorización del supervisor")
    dialogo.get_by_label("Motivo").fill(motivo)
    dialogo.get_by_label("Correo del supervisor").fill("regente@lasalud.demo")
    dialogo.get_by_label("Clave del supervisor").fill("farmacia2026")
    medir_toques(page, "supervisor", "dialog[open]")
    dialogo.get_by_role("button", name="Autorizar").tap()
    expect(dialogo).to_be_hidden()


def unidades(producto, lote):
    return int(consulta("SELECT COALESCE(SUM(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id "
                        f"WHERE p.nombre = '{producto}' AND l.numero = '{lote}'")[0][0])


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b, 1280, 800, tactil=True)
    page.on("pageerror", lambda e: print("PAGEERROR", e))

    emparejar_caja(page, "Tablet 1", tipo="Tablet")
    entrar_a_caja(page)
    expect(page.get_by_role("contentinfo", name="Atajos de teclado")).to_have_count(0)
    catalogo = page.get_by_role("listbox", name="Productos del catálogo")
    buscador = page.get_by_label("Buscar · prefijos 5u, 2b, 1c")
    medir_toques(page, "caja vacía")
    ib402 = unidades("Ibuprofeno 400 mg", "IB402")

    # Prueba 1: el lector suma el mismo código en la misma línea, con el foco en cualquier parte
    page.get_by_role("button", name="Más opciones").focus()
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("2 × Caja x50 a $12.500")
    # Prueba 2: prefijos 5u y 2b escritos con el teclado en pantalla antes de escanear; y el panel de presentaciones con toques
    buscador.tap()
    buscador.press_sequentially("5u", delay=60)
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page).nth(1)).to_contain_text("5 × Unidad a $300")
    buscador.tap()
    buscador.press_sequentially("2b", delay=60)
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page).nth(2)).to_contain_text("2 × Blíster x10 a $2.800")
    catalogo.locator("[data-producto='Vitamina C 1 g x 12']").tap()
    panel = page.get_by_role("complementary", name="Detalle del producto")
    medir_toques(page, "detalle del producto", "[aria-label='Detalle del producto']")
    panel.get_by_role("button", name=re.compile(r"^Tubo x12")).tap()
    expect(lineas(page)).to_have_count(4)
    total = 2 * 12500 + 5 * 300 + 2 * 2800 + 9800
    assert total_en_pantalla(page) == total, total_en_pantalla(page)
    expect(page.locator(".venta [aria-live=polite]")).to_contain_text("4 líneas en la venta, total $" + f"{total:,}".replace(",", "."))
    medir_toques(page, "caja con venta")
    shot(page, f"tc01-{MOTOR}-venta")
    revisar_accesibilidad(page, f"caja tablet ({MOTOR})")

    # Prueba 3: pago mixto Nequi + tarjeta + efectivo con cambio, todo con toques
    cobro = tocar_cobrar(page)
    ventana_abajo(page, cobro)
    expect(cobro.get_by_role("radio", name="QR en pantalla")).to_have_attribute("aria-checked", "true")
    cobro.get_by_role("button", name="Nequi").tap()
    cobro.get_by_label("Valor").fill("10.000")
    cobro.get_by_role("button", name="Agregar pago").tap()
    cobro.get_by_role("button", name="Tarjeta débito o crédito").tap()
    cobro.get_by_label("Valor").fill("10.000")
    cobro.get_by_label(re.compile("^Referencia")).fill("4417")
    cobro.get_by_role("button", name="Agregar pago").tap()
    expect(cobro.locator("[data-prueba=falta]")).to_have_text(f"${total - 20000:,}".replace(",", "."))
    cobro.get_by_role("button", name="Efectivo").tap()
    # El teclado en pantalla no tapa el cobro: con 350 px menos de alto se siguen viendo el recibido y Finalizar
    cobro.get_by_label("Recibido").tap()
    page.set_viewport_size({"width": 1280, "height": 450})
    page.wait_for_timeout(300)
    expect(cobro.get_by_label("Recibido")).to_be_in_viewport()
    expect(cobro.get_by_role("button", name=re.compile("^Finalizar venta"))).to_be_in_viewport()
    shot(page, f"tc02-{MOTOR}-cobro-con-teclado")
    page.set_viewport_size({"width": 1280, "height": 800})
    cobro.get_by_role("button", name="$50.000").tap()
    expect(cobro.locator("[data-prueba=cambio]")).to_have_text(f"${50000 - (total - 20000):,}".replace(",", "."))
    medir_toques(page, "cobro", "dialog[open]")
    revisar_accesibilidad(page, f"cobro tablet ({MOTOR})")
    cobro.get_by_role("button", name=re.compile("^Finalizar venta")).tap()
    # En tablet el comprobante sale digital: QR en pantalla (sin impresión silenciosa en Safari)
    qr = page.get_by_role("dialog", name="Comprobante digital")
    expect(qr).to_be_visible()
    expect(qr.locator("svg")).to_have_count(1)
    qr.get_by_role("button", name=re.compile("^Listo")).tap()
    assert unidades("Ibuprofeno 400 mg", "IB402") == ib402 - 125, unidades("Ibuprofeno 400 mg", "IB402")

    # Prueba 8: venta en espera, otra venta y se retoma la primera
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    page.get_by_role("button", name="En espera", exact=True).tap()
    espera = page.get_by_role("dialog", name="Poner la venta en espera")
    espera.get_by_label("Nombre para reconocerla (opcional)").fill("Señor de gorra")
    espera.get_by_role("button", name="Poner en espera").tap()
    expect(page.get_by_role("button", name="1 en espera", exact=True)).to_be_visible()
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    finalizar_exacto(tocar_cobrar(page))
    venta_registrada(page)
    page.get_by_role("button", name="1 en espera", exact=True).tap()
    lista = page.get_by_role("dialog", name="Ventas en espera")
    expect(lista).to_contain_text("Señor de gorra")
    medir_toques(page, "ventas en espera", "dialog[open]")
    lista.get_by_role("button", name="Retomar").tap()
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("Protector solar FPS 50")
    expect(page.get_by_role("button", name="0 en espera", exact=True)).to_be_visible()

    # Se agregan 2 blísteres con el teclado numérico y se cobra Nequi + efectivo: es la venta que se devuelve en la prueba 9
    catalogo.locator("[data-producto='Ibuprofeno 400 mg']").tap()
    page.get_by_role("complementary", name="Detalle del producto").get_by_role("button", name=re.compile(r"^Blíster x10")).tap()
    page.get_by_role("button", name="Cantidad de la línea").last.tap()
    teclado = page.get_by_role("dialog", name="Cantidad · Ibuprofeno 400 mg")
    medir_toques(page, "teclado numérico", "dialog[open]")
    teclado.get_by_role("button", name="Borrar").tap()
    teclado.get_by_role("button", name="2", exact=True).tap()
    teclado.get_by_role("button", name="Listo").tap()
    expect(lineas(page).nth(1)).to_contain_text("2 × Blíster x10")
    cobro = tocar_cobrar(page)
    cobro.get_by_role("button", name="Nequi").tap()
    cobro.get_by_label("Valor").fill("20.000")
    cobro.get_by_role("button", name="Agregar pago").tap()
    finalizar_exacto(cobro)
    venta_registrada(page)
    token = consulta("SELECT token_publico FROM venta WHERE estado = 'finalizada' ORDER BY finalizada_en DESC LIMIT 1")[0][0]
    ib402, ps801 = unidades("Ibuprofeno 400 mg", "IB402"), unidades("Protector solar FPS 50", "PS801")

    # Prueba 9: devolución desde el menú ⋯, se escanea el QR del comprobante; el supervisor autoriza
    menu(page, "Devolución")
    devolucion = page.get_by_role("dialog", name="Devolución")
    ventana_abajo(page, devolucion)
    escanear(page, f"http://localhost:5180/c/{token}")
    expect(devolucion).to_contain_text("Genera: Comprobante de devolución")
    devolucion.get_by_role("button", name="Más Ibuprofeno 400 mg").tap()
    devolucion.get_by_role("button", name="Más Protector solar FPS 50").tap()
    devolucion.get_by_role("radiogroup", name="Estado de Protector solar FPS 50").get_by_role("radio", name="No apto · merma").tap()
    devolucion.get_by_role("radio", name="Cliente desistió").tap()
    expect(devolucion.locator("[data-prueba=total-devolucion]")).to_have_text("$41.300")
    medir_toques(page, "devolución", "dialog[open]")
    shot(page, f"tc03-{MOTOR}-devolucion")
    devolucion.get_by_role("button", name=re.compile("^Confirmar devolución")).tap()
    supervisor(page, "Devolución en caja")
    expect(page.get_by_text(re.compile(r"Devolución registrada · Comprobante de devolución DV-01-\d+"))).to_be_visible()
    assert unidades("Ibuprofeno 400 mg", "IB402") == ib402 + 10
    assert unidades("Protector solar FPS 50", "PS801") == ps801

    # Prueba 10: anular la venta de vitamina C del turno
    vc = unidades("Vitamina C 1 g x 12", "VC015")
    menu(page, "Devolución")
    devolucion = page.get_by_role("dialog", name="Devolución")
    recientes = devolucion.get_by_role("list", name="Ventas recientes de esta caja")
    recientes.get_by_role("button").filter(has_text="CV-01-2").tap()
    devolucion.get_by_role("radio", name="Error de precio").tap()
    devolucion.get_by_role("button", name="Anular venta").tap()
    supervisor(page, "Error de precio")
    expect(page.get_by_text(re.compile(r"Venta anulada · Comprobante de devolución"))).to_be_visible()
    assert unidades("Vitamina C 1 g x 12", "VC015") == vc + 12

    # Prueba 7: cliente con lista de precios desde el menú; los precios se recalculan
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    assert total_en_pantalla(page) == 12500
    asignar_cliente(page, MARIA, "María Rodríguez Pérez")
    expect(page.locator("[data-prueba=cliente]")).to_contain_text("María Rodríguez Pérez")
    assert total_en_pantalla(page) == 11500, total_en_pantalla(page)

    # Fase 3: venta a crédito en 2 cuotas para María, con toques
    cobro = tocar_cobrar(page)
    expect(cobro).to_contain_text("Crédito: cupo")
    cobro.get_by_role("button", name="Crédito a cliente").tap()
    cobro.get_by_role("radio", name="En cuotas").tap()
    cobro.get_by_label("Cuotas").fill("2")
    cobro.get_by_role("button", name="Agregar pago").tap()
    expect(cobro.locator("[data-prueba=falta]")).to_have_text("$0")
    cobro.get_by_role("radio", name="Ninguno").tap()
    medir_toques(page, "cobro a crédito", "dialog[open]")
    cobro.get_by_role("button", name=re.compile("^Finalizar venta")).tap()
    venta_registrada(page)
    assert consulta("SELECT total, cuotas FROM credito") == [["11500", "2"]]

    # Fase 3: abono a crédito desde el menú ⋯
    asignar_cliente(page, MARIA, "María Rodríguez Pérez")
    menu(page, "Abono a crédito")
    abono = page.get_by_role("dialog", name="Registrar abono")
    abono.get_by_label("Valor del abono").fill("5000")
    medir_toques(page, "abono", "dialog[open]")
    abono.get_by_role("button", name="Registrar abono").tap()
    hecho = page.get_by_role("dialog", name="Abono registrado")
    expect(hecho).to_contain_text("$6.500")
    hecho.get_by_role("button", name="Listo").tap()
    assert consulta("SELECT valor FROM movimiento_caja WHERE tipo = 'abono'") == [["5000"]]

    # Fase 3: descuento al total de la venta, con su motivo
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    page.get_by_role("button", name="Descuento al total").tap()
    dto = page.get_by_role("dialog", name="Descuento al total de la venta")
    dto.get_by_role("radio", name="En $").tap()
    dto.get_by_label("Valor en pesos").fill("800")
    dto.get_by_label("Motivo").fill("Cliente frecuente")
    medir_toques(page, "descuento al total", "dialog[open]")
    dto.get_by_role("button", name="Aplicar").tap()
    expect(page.locator("[data-prueba=total]")).to_have_text("$9.000")
    finalizar_exacto(tocar_cobrar(page))
    venta_registrada(page)

    # Fase 3: gasto con el efectivo del turno y la foto del recibo (la cámara de la tablet entrega un archivo)
    menu(page, "Registrar gasto")
    gasto = page.get_by_role("dialog", name="Registrar gasto")
    gasto.get_by_label("Concepto").fill("Domicilio de una fórmula")
    gasto.get_by_label("Categoría").select_option(label="Transporte")
    gasto.get_by_label("Valor").fill("3000")
    gasto.get_by_label("Tomar foto del soporte").set_input_files(str(FOTO))
    expect(gasto).to_contain_text("Foto: tablet_soporte.jpg")
    medir_toques(page, "gasto", "dialog[open]")
    gasto.get_by_role("button", name="Registrar gasto").tap()
    expect(page.get_by_text("Gasto registrado.", exact=True)).to_be_visible()
    assert consulta("SELECT valor FROM movimiento_caja WHERE tipo = 'gasto'")[0][0] == "-3000"

    # La regente deja activa la liquidación por vencimiento (fase 3, bloque 6); la caja la toma al recargar
    regente = contexto(b)
    ingresar(regente, "regente@lasalud.demo")
    regente.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Lotes y vencimientos").click()
    regente.get_by_role("complementary", name="Liquidación automática").get_by_role("button", name="Activar liquidación").click()
    regente.get_by_role("dialog", name="Liquidar próximos a vencer").get_by_role("button", name="Crear promoción").click()
    expect(regente.get_by_text("Promoción creada: la caja la aplica desde ya.")).to_be_visible()
    regente.close()

    page.reload()
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()

    # Fase 3: la liquidación por vencimiento se aplica sola a la loratadina del lote que vence pronto
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    expect(page.locator(".promo-linea")).to_contain_text("Liquidación por vencimiento −30 %")
    expect(page.locator("[data-prueba=total]")).to_have_text("$4.830")
    finalizar_exacto(tocar_cobrar(page))
    venta_registrada(page)

    # Pruebas 5 y 6: Rx + controlado; Cobrar abre primero la fórmula, que no se guarda sin recetario ni foto
    escanear(page, CODIGOS["Amoxicilina 500 mg|Caja x50"])
    escanear(page, CODIGOS["Clonazepam 2 mg|Caja x30"])
    expect(lineas(page).nth(1)).to_contain_text("Controlado · registro pendiente")
    page.get_by_role("button", name=re.compile(r"^Cobrar \$")).tap()
    formula = page.get_by_role("dialog", name="Fórmula médica y controlados")
    expect(formula).to_be_visible()
    expect(page.get_by_role("dialog", name="Cobrar")).to_be_hidden()
    guardar = formula.get_by_role("button", name="Guardar y continuar al cobro")
    formula.get_by_label("Documento *").fill("52.381.904")
    formula.get_by_label("Nombre completo *").fill("María Rodríguez Pérez")
    formula.get_by_role("button", name="+ Nuevo médico").tap()
    formula.get_by_label("Nombre del médico *").fill("Jorge Andrés Gómez")
    formula.get_by_label("Registro profesional *").fill("1024338")
    formula.get_by_label("Fecha de expedición *").fill(consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date - 2")[0][0])
    formula.get_by_label("Cantidad formulada *").fill("90")
    expect(guardar).to_be_disabled()
    formula.get_by_label("Recetario oficial N.º *").fill("RO-0099812")
    formula.get_by_label("Archivo de la fórmula").set_input_files(str(FOTO))
    medir_toques(page, "fórmula", "dialog[open]")
    guardar.tap()
    expect(formula).to_be_hidden()
    finalizar_exacto(page.get_by_role("dialog", name="Cobrar"))
    venta_registrada(page)
    assert consulta("SELECT count(*) FROM formula")[0][0] == "1"

    # Prueba 11: se cae la red; la venta queda en la cola y se envía al volver
    conexion = page.locator("[data-prueba=conexion]")
    page.context.set_offline(True)
    expect(conexion).to_contain_text("Sin conexión")
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    finalizar_exacto(tocar_cobrar(page))
    expect(page.get_by_text(re.compile(r"Venta guardada sin conexión")).last).to_be_visible()
    expect(conexion).to_have_text("Sin conexión · 1 venta por sincronizar")
    finalizadas = int(consulta("SELECT count(*) FROM venta WHERE estado <> 'abierta'")[0][0])
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(conexion).to_have_text("En línea", timeout=20000)
    assert int(consulta("SELECT count(*) FROM venta WHERE estado <> 'abierta'")[0][0]) == finalizadas + 1
    assert consulta("SELECT count(*) FROM venta WHERE creada_sin_conexion")[0][0] == "1"

    # Prueba 4: en modo POS electrónico, al pasar 5 UVT la venta es factura y Cobrar pide los datos del cliente
    ejecutar(f"UPDATE config_facturacion SET modo = 'pos_electronico', conector = 'simulado' WHERE empresa_id = '{EMPRESA}'")
    page.reload()
    expect(page.locator("[data-prueba=documento]")).to_have_text("Tiquete POS electrónico")
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    expect(page.locator("[data-prueba=documento]")).to_have_text("Tiquete POS electrónico")
    page.get_by_role("button", name="Cantidad de la línea").tap()
    teclado = page.get_by_role("dialog", name="Cantidad · Protector solar FPS 50")
    teclado.get_by_role("button", name="Borrar").tap()
    teclado.get_by_role("button", name="7", exact=True).tap()
    teclado.get_by_role("button", name="Listo").tap()
    expect(lineas(page).first).to_contain_text("7 × Tubo 60 g")
    expect(page.locator("[data-prueba=documento]")).to_have_text("Factura electrónica de venta")
    page.get_by_role("button", name=re.compile(r"^Cobrar \$")).tap()
    cliente = page.get_by_role("dialog", name="Cliente")
    expect(cliente).to_contain_text("Para la factura electrónica faltan: datos del cliente.")
    cliente.get_by_label("Cédula o NIT").fill("900.482.117")
    cliente.get_by_role("button", name=re.compile("^Buscar")).tap()
    expect(cliente).to_contain_text("Hogar Geriátrico Los Almendros S.A.S.")
    cliente.get_by_label(re.compile("^Correo para la factura")).fill("compras@almendros.co")
    cliente.get_by_label(re.compile("^Municipio")).fill("Medellín")
    cliente.get_by_role("button", name="Guardar y asignar a la venta").tap()
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_contain_text("Hogar Geriátrico Los Almendros S.A.S.")
    finalizar_exacto(cobro, "QR en pantalla")
    expect(page.get_by_role("dialog", name="Comprobante digital")).to_be_visible()
    shot(page, f"tc04-{MOTOR}-factura-qr")
    page.get_by_role("dialog", name="Comprobante digital").get_by_role("button", name=re.compile("^Listo")).tap()
    assert consulta("SELECT d.tipo FROM documento_venta d JOIN venta v ON v.id = d.venta_id ORDER BY v.finalizada_en DESC LIMIT 1")[0][0] == "factura"


    # Prueba 12: otra caja se llevó la última unidad mientras el cliente esperaba
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    ejecutar("UPDATE existencia SET unidades = 0 WHERE producto_id IN (SELECT id FROM producto WHERE nombre = 'Protector solar FPS 50')")
    cobro = tocar_cobrar(page)
    finalizar_exacto(cobro)
    expect(cobro.get_by_role("alert")).to_contain_text("Ya no hay existencia de Protector solar FPS 50.")
    cobro.get_by_role("button", name=re.compile("^Cancelar")).tap()
    lineas(page).first.get_by_role("button", name=re.compile("^Quitar")).tap()
    expect(lineas(page)).to_have_count(0)

    for pantalla, malos in pequenos.items():
        print(f"TOQUE {pantalla}: {malos}")
    assert not pequenos, f"Controles de menos de 44 px en {', '.join(pequenos)}"

    # Sin red el navegador registra errores de conexión: son esperados. Safari avisa que no conoce interactive-widget (es de Chrome)
    terminar(("409", "ERR_INTERNET_DISCONNECTED", "WebSocket", "[vite]", "Vite server", "Failed to load resource", "network", "interactive-widget"))
