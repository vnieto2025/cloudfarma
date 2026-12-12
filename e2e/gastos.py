"""Recorrido de gastos (fase 3, bloque 5; boceto 18): el cajero vende con descuento al total y motivo, paga un domicilio con
el efectivo del turno tomando la foto del recibo y cierra cuadrado (el gasto baja lo esperado); la regente revisa Gastos,
registra un recibo grande desde el banco (sin soporte no se deja), un gasto de caja menor y la reembolsa, y agrega una
categoría; el regente no puede anular cierres; la administradora anula el cierre con su código de dos pasos y el turno se
vuelve a cerrar."""
import re
import struct
import time
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import (contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja, ingresar, totp, esperar_paso_nuevo,
                   segundo_paso, SECRETOS, APP)

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
CAPTURAS = Path(__file__).resolve().parent / "capturas"
FOTO = CAPTURAS / "recibo-domicilio.png"
PDF = CAPTURAS / "recibo-energia.pdf"


def png(ancho=40, alto=30):
    """ Foto mínima válida (PNG gris) para el soporte, sin depender de librerías de imágenes """
    def bloque(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
    filas = b"".join(b"\x00" + bytes([180]) * ancho for _ in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 0, 0, 0, 0))
            + bloque(b"IDAT", zlib.compress(filas)) + bloque(b"IEND", b""))


def saldo_banco(nombre):
    return int(consulta(f"SELECT COALESCE(sum(m.valor), 0) FROM movimiento_bancario m JOIN cuenta_bancaria c ON c.id = m.cuenta_bancaria_id "
                        f"WHERE c.nombre = '{nombre}'")[0][0])


def cerrar_contando(page, dialogo_nombre, efectivo):
    cierre = page.get_by_role("dialog", name=dialogo_nombre)
    expect(cierre).to_contain_text(f"${efectivo:,}".replace(",", "."))
    cierre.get_by_label("Contado en Efectivo").fill(str(efectivo))
    cierre.get_by_role("button", name="Cerrar turno").click()
    hecho = page.get_by_role("dialog", name="Turno cerrado")
    expect(hecho).to_contain_text("Cuadrado")
    hecho.get_by_role("button", name="Listo").click()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    FOTO.write_bytes(png())
    PDF.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n")
    emparejar_caja(page)
    entrar_a_caja(page)

    # Venta de $9.800 con $800 de descuento al total (con motivo): se cobra $9.000
    page.keyboard.type(CODIGOS["Vitamina C 1 g x 12|Tubo x12"], delay=4)
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Descuento al total").click()
    dto = page.get_by_role("dialog", name="Descuento al total de la venta")
    dto.get_by_role("radio", name="En $").click()
    dto.get_by_label("Valor en pesos").fill("800")
    expect(dto.get_by_role("button", name="Aplicar")).to_be_disabled()  # sin motivo no se aplica
    dto.get_by_label("Motivo").fill("Cliente frecuente")
    expect(dto).to_contain_text("la venta queda en $9.000")
    dto.get_by_role("button", name="Aplicar").click()
    expect(page.locator("[data-prueba=total]")).to_have_text("$9.000")
    expect(page.locator(".fila").filter(has_text="Descuento al total")).to_contain_text("−$800")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    assert consulta("SELECT v.total, l.descuento, l.total FROM venta v JOIN venta_linea l ON l.venta_id = v.id")[0] == ["9000", "800", "9000"]

    # Gasto con el efectivo del turno: domicilio de $3.000 con la foto del recibo
    page.get_by_role("button", name="Gasto", exact=True).click()
    gasto = page.get_by_role("dialog", name="Registrar gasto")
    gasto.get_by_label("Concepto").fill("Domicilio de una fórmula")
    gasto.get_by_label("Categoría").select_option(label="Transporte")
    gasto.get_by_label("Valor").fill("3000")
    expect(gasto.get_by_role("radio", name="Caja 1 (efectivo)")).to_have_attribute("aria-checked", "true")
    expect(gasto).to_contain_text("Disponible $9.000")
    gasto.get_by_label("Tomar foto del soporte").set_input_files(str(FOTO))
    expect(gasto).to_contain_text("Foto: recibo-domicilio.png")
    shot(page, "g01-gasto-desde-caja")
    gasto.get_by_role("button", name="Registrar gasto").click()
    expect(page.get_by_text("Gasto registrado.", exact=True)).to_be_visible()
    assert consulta("SELECT valor FROM movimiento_caja WHERE tipo = 'gasto'")[0][0] == "-3000"

    # Cierre: el gasto ya bajó lo esperado en efectivo ($9.000 − $3.000)
    page.get_by_role("button", name="Cerrar turno").click()
    cerrar_contando(page, "Cerrar mi turno", 6000)
    expect(page.get_by_text("Abra el turno para empezar a vender.")).to_be_visible()

    # La regente revisa Gastos
    regente = contexto(b)
    ingresar(regente, "regente@lasalud.demo")
    regente.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Gastos").click()
    expect(regente.get_by_role("heading", name="Gastos", exact=True)).to_be_visible()
    expect(regente.locator(".kpi").filter(has_text="Gastos del mes")).to_contain_text("$3.000")
    expect(regente.locator(".kpi").filter(has_text="Saldo caja menor")).to_contain_text("$300.000")
    fila = regente.get_by_role("row", name=re.compile("Domicilio de una fórmula"))
    expect(fila).to_contain_text("Caja 1")
    expect(fila).to_contain_text("Foto")

    # Recibo de energía de $180.000 desde el banco: sin soporte no se registra
    regente.get_by_role("button", name="+ Registrar gasto").click()
    nuevo = regente.get_by_role("dialog", name="Registrar gasto")
    nuevo.get_by_label("Concepto").fill("Recibo de energía")
    nuevo.get_by_label("Categoría").select_option(label="Servicios públicos")
    nuevo.get_by_label("Valor").fill("180000")
    nuevo.get_by_role("radio", name="Banco").click()
    nuevo.get_by_label("Cuenta").select_option(label="Bancolombia · cuenta empresa")
    expect(nuevo.get_by_text("Desde $100.000 el gasto lleva soporte.")).to_be_visible()
    expect(nuevo.get_by_role("button", name="Registrar gasto")).to_be_disabled()
    nuevo.get_by_label("Adjuntar soporte").set_input_files(str(PDF))
    nuevo.get_by_role("button", name="Registrar gasto").click()
    expect(regente.get_by_text("Gasto registrado.", exact=True)).to_be_visible()
    assert saldo_banco("Bancolombia · cuenta empresa") == 4_900_000 - 180_000
    expect(regente.get_by_role("row", name=re.compile("Recibo de energía"))).to_contain_text("PDF")

    # Gasto de caja menor y reembolso desde el banco
    regente.get_by_role("button", name="+ Registrar gasto").click()
    nuevo.get_by_label("Concepto").fill("Bolsas de basura")
    nuevo.get_by_label("Categoría").select_option(label="Aseo y cafetería")
    nuevo.get_by_label("Valor").fill("25000")
    nuevo.get_by_role("radio", name="Caja menor").click()
    expect(nuevo).to_contain_text("Disponible $300.000")
    nuevo.get_by_role("button", name="Registrar gasto").click()
    expect(regente.get_by_text("Gasto registrado sin soporte.")).to_be_visible()
    panel = regente.get_by_role("complementary", name="Gastos por categoría")
    expect(panel.locator(".lista-datos")).to_contain_text("$25.000")
    expect(panel.locator(".lista-datos")).to_contain_text("$275.000")
    expect(panel.get_by_role("list", name="Gastos por categoría")).to_contain_text("Servicios públicos")
    regente.get_by_role("button", name="Sin soporte", exact=True).click()
    expect(regente.get_by_role("row", name=re.compile("Bolsas de basura"))).to_be_visible()
    expect(regente.get_by_role("row", name=re.compile("Recibo de energía"))).to_have_count(0)
    shot(regente, "g02-gastos")
    regente.get_by_role("button", name="Todos", exact=True).click()
    panel.get_by_role("button", name="Reembolsar caja menor").click()
    reembolso = regente.get_by_role("dialog", name="Reembolsar caja menor")
    reembolso.get_by_label("Cuenta").select_option(label="Bancolombia · cuenta empresa")
    reembolso.get_by_role("button", name="Reembolsar $25.000").click()
    expect(regente.get_by_text("Caja menor reembolsada: queda en $300.000.")).to_be_visible()
    assert saldo_banco("Bancolombia · cuenta empresa") == 4_900_000 - 180_000 - 25_000

    # Categoría nueva
    regente.get_by_role("button", name="Categorías").click()
    categorias = regente.get_by_role("dialog", name="Categorías de gasto")
    categorias.get_by_label("Nueva categoría").fill("Mantenimiento")
    categorias.get_by_role("button", name="Agregar").click()
    expect(categorias.get_by_label("Nombre de Mantenimiento")).to_be_visible()
    regente.keyboard.press("Escape")

    # El regente no anula cierres (RN-TUR-06)
    regente.goto(f"{APP}/turnos")
    detalle = regente.get_by_role("complementary", name="Detalle del cierre")
    expect(detalle.get_by_role("button", name="Ver ventas del turno")).to_be_visible()
    expect(detalle.get_by_role("button", name="Anular cierre")).to_have_count(0)

    # La administradora anula el cierre con su código y lo vuelve a cerrar
    admin = contexto(b)
    ingresar(admin, "admin@lasalud.demo")
    admin.goto(f"{APP}/turnos")
    detalle = admin.get_by_role("complementary", name="Detalle del cierre")
    detalle.get_by_role("button", name="Anular cierre").click()
    anular = admin.get_by_role("dialog", name="Anular cierre del turno")
    anular.get_by_label("Motivo").fill("El cajero contó mal el efectivo")
    # El código de ingreso no se puede reutilizar: se espera el siguiente medio minuto si hace falta
    if getattr(segundo_paso, "ultimo", {}).get("admin@lasalud.demo") == int(time.time() // 30) or time.time() % 30 > 26:
        esperar_paso_nuevo()
    anular.get_by_label("Código de verificación en dos pasos").fill(totp(SECRETOS["admin@lasalud.demo"]))
    anular.get_by_role("button", name="Anular cierre").click()
    expect(admin.get_by_text("Cierre anulado: el turno quedó por cerrar.")).to_be_visible()
    expect(detalle).to_contain_text("Cierres anulados")
    expect(detalle).to_contain_text("El cajero contó mal el efectivo")
    expect(admin.get_by_role("region", name="Turnos y cierres")).to_contain_text("Por cerrar")
    assert consulta("SELECT estado FROM turno")[0][0] == "por_cerrar"
    detalle.get_by_role("button", name="Volver a cerrar").click()
    cerrar_contando(admin, "Volver a cerrar el turno", 6000)
    expect(detalle).to_contain_text("Cierres anulados")
    shot(admin, "g03-cierre-anulado")
    assert consulta("SELECT estado FROM turno")[0][0] == "cerrado"
    assert consulta("SELECT count(*) FROM cierre_anulacion")[0][0] == "1"
    assert consulta("SELECT count(*) FROM arqueo a JOIN metodo_pago m ON m.id = a.metodo_pago_id WHERE m.tipo = 'efectivo'")[0][0] == "2"

    b.close()
terminar()
