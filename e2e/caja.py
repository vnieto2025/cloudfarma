"""Recorrido de la caja (fase 2, bloque 2; F2-01 §12 pruebas 1, 2, 3, 6 y 8): la administradora empareja el equipo como
Caja 1; el cajero abre turno, vende solo con el lector (ráfagas con el foco en cualquier lado, escaneo repetido agrupado),
usa prefijos 5u y 2b que abren una caja, cobra con Nequi y billetes, revisa FEFO y el tiquete; pago mixto Nequi + tarjeta +
efectivo; venta en espera y retomada; un controlado no deja cobrar (F8 abre la fórmula); Ctrl+R reimprime; vistas de íconos."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import APP, CLAVE, contexto, shot, abrir_navegador, ingresar, terminar, consulta

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}


def unidades(producto, lote):
    filas = consulta("SELECT COALESCE(SUM(e.unidades), 0) FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN producto p ON p.id = e.producto_id "
                     f"WHERE p.nombre = '{producto}' AND l.numero = '{lote}'")
    return int(filas[0][0])


def escanear(page, codigo):
    """ Un lector USB: caracteres a menos de 30 ms y Enter """
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def cobrar(page):
    page.keyboard.press("F8")
    dialogo = page.get_by_role("dialog", name="Cobrar")
    expect(dialogo).to_be_visible()
    return dialogo


def total_en_pantalla(page):
    return int(re.sub(r"\D", "", page.locator("[data-prueba=total]").inner_text()))


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)

    # Administradora: este navegador queda emparejado como terminal de la Caja 1
    ingresar(page, "admin@lasalud.demo")
    page.goto(f"{APP}/configuracion/terminales")
    page.get_by_role("button", name="+ Nueva terminal").click()
    page.get_by_role("dialog").get_by_label("Nombre").fill("Caja 1 · mostrador")
    page.get_by_role("dialog").get_by_label("Caja").select_option(label="Sede Centro · Caja 1")
    page.get_by_role("dialog").get_by_role("button", name="Crear y generar código").click()
    codigo = page.get_by_role("dialog", name="Código para Caja 1 · mostrador").locator(".codigo-grande").inner_text()
    page.get_by_role("button", name="Listo").click()
    page.get_by_label("Código de emparejamiento").fill(codigo)
    page.get_by_role("button", name="Emparejar este equipo").click()
    expect(page.get_by_text("Este navegador está emparejado como")).to_be_visible()
    page.get_by_role("button", name="Salir", exact=True).click()

    # Cajero en la terminal: la caja pide abrir turno
    # El cajero entra directo a la caja: es su primera pantalla del menú
    page.goto(f"{APP}/ingresar")
    page.get_by_label("Correo").fill("cajero@lasalud.demo")
    page.get_by_label("Clave").fill(CLAVE)
    page.get_by_role("button", name="Ingresar").click()
    expect(page).to_have_url(re.compile("/caja$"))
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()
    expect(page.get_by_text("Abra el turno para empezar a vender.")).to_be_visible()
    page.get_by_role("button", name="Abrir turno").click()
    page.get_by_role("dialog", name="Abrir turno").get_by_role("button", name="Abrir turno").click()
    expect(page.get_by_text("Turno de Andrés")).to_be_visible()
    buscador = page.get_by_label("Buscar · prefijos 5u, 2b, 1c")
    expect(buscador).to_be_focused()
    ib402_antes = unidades("Ibuprofeno 400 mg", "IB402")

    # Prueba 1: solo con el lector, el foco en cualquier parte; el mismo código dos veces suma en la misma línea
    page.get_by_role("button", name="Íconos pequeños").focus()
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page)).to_have_count(1)
    expect(page.get_by_text("Lector listo")).to_be_visible()
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("2 × Caja x50 a $12.500")
    # Con el foco en "Cantidad": el código no queda escrito ahí y va a la venta
    page.get_by_label("Cantidad", exact=True).click()
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    expect(lineas(page)).to_have_count(2)
    expect(page.get_by_label("Cantidad", exact=True)).to_have_value("1")
    buscador.focus()
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    expect(lineas(page)).to_have_count(4)

    # Prueba 2: prefijos escritos a mano antes de escanear (5 unidades y 2 blísteres abren una caja del lote FEFO)
    buscador.press_sequentially("5u", delay=90)
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page)).to_have_count(5)
    expect(lineas(page).nth(4)).to_contain_text("5 × Unidad a $300")
    expect(lineas(page).nth(4)).to_contain_text("Lote IB402")
    buscador.press_sequentially("2b", delay=90)
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    expect(lineas(page).nth(5)).to_contain_text("2 × Blíster x10 a $2.800")
    expect(buscador).to_have_value("")
    # Búsqueda escrita: Enter agrega el primero
    buscador.press_sequentially("lorat", delay=60)
    expect(page.get_by_role("listbox", name="Productos del catálogo").get_by_role("option")).to_have_count(1)
    buscador.fill("")
    total = total_en_pantalla(page)
    assert total == 2 * 12500 + 6900 + 9800 + 38500 + 5 * 300 + 2 * 2800, total
    expect(page.locator("[data-prueba=documento]")).to_have_text("Comprobante de venta")
    page.get_by_role("button", name="Íconos pequeños").click()
    shot(page, "c02-caja-iconos-pequenos")
    page.get_by_role("button", name="Íconos grandes").click()
    shot(page, "c03-caja-iconos-grandes")
    page.get_by_role("button", name="Lista", exact=True).click()
    shot(page, "c01-caja-lista")

    # Cobro: Nequi con referencia y el resto en efectivo con billetes que suman
    dialogo = cobrar(page)
    expect(dialogo.locator("[data-prueba=total-cobro]")).to_have_text(f"${total:,}".replace(",", "."))
    dialogo.get_by_role("button", name="Nequi").click()
    dialogo.get_by_label("Valor").fill("20.000")
    dialogo.get_by_label("Referencia (opcional)").fill("8841")
    dialogo.get_by_role("button", name="Agregar pago").click()
    expect(dialogo.locator("[data-prueba=falta]")).to_have_text(f"${total - 20000:,}".replace(",", "."))
    dialogo.get_by_role("button", name="$50.000").click()
    dialogo.get_by_role("button", name="$20.000").click()
    cambio = 70000 - (total - 20000)
    expect(dialogo.locator("[data-prueba=cambio]")).to_have_text(f"${cambio:,}".replace(",", "."))
    shot(page, "c05-cobro")
    page.get_by_label("Recibido").press("Enter")
    expect(page.get_by_text(re.compile(r"Venta registrada · Comprobante de venta CV-01-\d+"))).to_be_visible()
    expect(lineas(page)).to_have_count(0)
    expect(buscador).to_be_focused()
    tiquete = page.frame_locator("#tiquete-impresion")
    expect(tiquete.locator("body")).to_contain_text("No es factura electrónica de venta")
    expect(tiquete.locator("body")).to_contain_text("Lote IB402")
    expect(tiquete.locator(".qr svg")).to_have_count(1)
    # FEFO y cajas abiertas: 2 cajas cerradas + 25 sueltas (4 de la caja abierta y se abre otra) salen del lote que vence primero
    assert unidades("Ibuprofeno 400 mg", "IB402") == ib402_antes - 125, unidades("Ibuprofeno 400 mg", "IB402")

    # Prueba 3: pago mixto Nequi + tarjeta + efectivo con cambio
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    escanear(page, CODIGOS["Protector solar FPS 50|Tubo 60 g"])
    dialogo = cobrar(page)
    dialogo.get_by_role("button", name="Nequi").click()
    dialogo.get_by_label("Valor").fill("30.000")
    dialogo.get_by_role("button", name="Agregar pago").click()
    dialogo.get_by_role("button", name="Tarjeta débito o crédito").click()
    dialogo.get_by_label("Valor").fill("40.000")
    dialogo.get_by_label(re.compile("^Referencia")).fill("4417")
    dialogo.get_by_role("button", name="Agregar pago").click()
    expect(dialogo.locator("[data-prueba=falta]")).to_have_text("$7.000")
    # Un electrónico no puede pasar lo que falta
    dialogo.get_by_role("button", name="Daviplata").click()
    dialogo.get_by_label("Valor").fill("10.000")
    dialogo.get_by_role("button", name="Agregar pago").click()
    expect(dialogo.get_by_role("alert")).to_contain_text("Solo el efectivo puede dar cambio")
    dialogo.get_by_role("button", name="Efectivo").click()
    dialogo.get_by_role("button", name="$10.000").click()
    expect(dialogo.locator("[data-prueba=cambio]")).to_have_text("$3.000")
    dialogo.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile(r"Venta registrada .*Cambio \$3\.000"))).to_be_visible()

    # Prueba 8: venta en espera, otra venta (exacto con F9), retomar la primera
    escanear(page, CODIGOS["Ibuprofeno 400 mg|Caja x50"])
    page.keyboard.press("F6")
    page.get_by_role("dialog", name="Poner la venta en espera").get_by_label("Nombre para reconocerla (opcional)").fill("Señora de azul")
    page.get_by_role("button", name="Poner en espera").click()
    expect(page.get_by_role("button", name="1 en espera (F6)")).to_be_visible()
    expect(lineas(page)).to_have_count(0)
    escanear(page, CODIGOS["Vitamina C 1 g x 12|Tubo x12"])
    dialogo = cobrar(page)
    page.keyboard.press("F9")
    expect(dialogo.locator("[data-prueba=cambio]")).to_have_text("$0")
    page.keyboard.press("Enter")
    expect(page.get_by_text("Venta registrada · Comprobante de venta CV-01-3")).to_be_visible()
    expect(buscador).to_be_focused()
    page.keyboard.press("F6")
    espera = page.get_by_role("dialog", name="Ventas en espera")
    expect(espera).to_contain_text("Señora de azul")
    espera.get_by_role("button", name="Retomar").click()
    expect(lineas(page)).to_have_count(1)
    expect(lineas(page).first).to_contain_text("Ibuprofeno 400 mg")
    expect(page.get_by_role("button", name="0 en espera (F6)")).to_be_visible()

    # Prueba 6: un controlado sin registro no deja cobrar
    escanear(page, CODIGOS["Clonazepam 2 mg|Caja x30"])
    expect(lineas(page).nth(1)).to_contain_text("Controlado · registro pendiente")
    # F8 abre la fórmula, no el cobro
    page.keyboard.press("F8")
    expect(page.get_by_role("dialog", name="Fórmula médica y controlados")).to_be_visible()
    expect(page.get_by_role("dialog", name="Cobrar")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(buscador).to_be_focused()
    page.keyboard.press("Delete")
    expect(lineas(page)).to_have_count(1)
    expect(page.get_by_role("button", name=re.compile("^Cobrar"))).to_be_enabled()

    # Código desconocido: aviso y la venta sigue
    escanear(page, "7700000000000")
    expect(page.get_by_text("El código 7700000000000 no está en el catálogo de la sede.")).to_be_visible()
    expect(lineas(page)).to_have_count(1)

    # Ctrl+R reimprime el último comprobante
    page.keyboard.press("Control+r")
    expect(page.get_by_text("Reimprimiendo el último comprobante.")).to_be_visible()
    expect(tiquete.locator("body")).to_contain_text("Vitamina C 1 g x 12")

    # La venta en curso sobrevive a recargar la página (respaldo en el servidor)
    page.wait_for_timeout(2000)
    page.reload()
    expect(page.get_by_text("Se recuperó la venta que estaba en curso.")).to_be_visible()
    expect(lineas(page)).to_have_count(1)
    shot(page, "c06-caja-recuperada")

    terminar()
