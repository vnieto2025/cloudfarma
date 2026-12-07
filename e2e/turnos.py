"""Recorrido de Turnos y arqueos (11-07, boceto 17): el cajero vende y cierra su turno desde la caja contando billetes
(faltante bajo el umbral, con nota); la caja vuelve a pedir abrir turno; el regente ve el cierre en el módulo con su
diferencia, el contador de billetes, la nota y las ventas del turno, y exporta a Excel."""
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja, ingresar, APP

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)
    entrar_a_caja(page)

    # Una venta de $9.800 en efectivo
    page.keyboard.type(CODIGOS["Vitamina C 1 g x 12|Tubo x12"], delay=4)
    page.keyboard.press("Enter")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()

    # Cierre desde la caja: billetes y monedas suman $9.300 (faltan $500, bajo el umbral de $5.000)
    page.get_by_role("button", name="Cerrar turno").click()
    cierre = page.get_by_role("dialog", name="Cerrar mi turno")
    expect(cierre).to_contain_text("$9.800")
    cierre.get_by_text("Contador de billetes (efectivo)").click()
    cierre.get_by_label("Cantidad de $5.000").fill("1")
    cierre.get_by_label("Monedas y billetes menores").fill("4300")
    expect(cierre).to_contain_text("Total contado en efectivo: $9.300")
    cierre.get_by_label(re.compile("^Nota del cajero")).fill("Faltó cambio en una venta")
    shot(page, "c10-cerrar-turno")
    cierre.get_by_role("button", name="Cerrar turno").click()
    hecho = page.get_by_role("dialog", name="Turno cerrado")
    expect(hecho).to_contain_text("500")
    hecho.get_by_role("button", name="Listo").click()
    expect(page.get_by_text("Abra el turno para empezar a vender.")).to_be_visible()
    fila = consulta("SELECT a.esperado, a.contado, a.diferencia, a.billetes::text FROM arqueo a JOIN metodo_pago m ON m.id = a.metodo_pago_id "
                    "WHERE m.tipo = 'efectivo'")[0]
    assert fila[:3] == ["9800", "9300", "-500"] and '"5000": 1' in fila[3], fila

    # El regente revisa el cierre en el módulo
    regente = contexto(b)
    ingresar(regente, "regente@lasalud.demo")
    regente.goto(f"{APP}/turnos")
    expect(regente.get_by_role("heading", name="Turnos y arqueos")).to_be_visible()
    expect(regente.get_by_text("1 de 1 cierres con diferencia")).to_be_visible()
    tabla = regente.get_by_role("region", name="Turnos y cierres")
    expect(tabla).to_contain_text("−$500")
    panel = regente.get_by_role("complementary", name="Detalle del cierre")
    expect(panel).to_contain_text("Contador de billetes")
    expect(panel).to_contain_text("Monedas y billetes menores")
    expect(panel).to_contain_text("Nota del cajero: «Faltó cambio en una venta».")
    shot(regente, "c11-turnos-y-arqueos")
    panel.get_by_role("button", name="Ver ventas del turno").click()
    ventas = regente.get_by_role("dialog", name=re.compile("^Ventas del turno"))
    expect(ventas).to_contain_text("Comprobante de venta CV-01-1")
    expect(ventas).to_contain_text("$9.800")
    regente.keyboard.press("Escape")
    with regente.expect_download() as descarga:
        regente.get_by_role("button", name="Exportar").click()
    assert descarga.value.suggested_filename.startswith("turnos-") and descarga.value.suggested_filename.endswith(".xlsx")
    # Se espera a que termine la descarga antes de cerrar el navegador
    assert Path(descarga.value.path()).read_bytes()[:2] == b"PK"

    terminar()
