"""Recorrido de SISMED (fase 4, bloque 4; 11-12, boceto 22): la cajera vende un blíster x10 de ibuprofeno y un tubo de vitamina C
(sin CUM); las ventas pasan al mes anterior. La regente ve en su inicio el reporte pendiente, abre SISMED, revisa las validaciones
(la vitamina C sin CUM), ve en la vista previa el blíster convertido a cajas del CUM, excluye la venta de la vitamina C con motivo,
genera los archivos y descarga el de ventas desde el historial."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, ingresar, APP

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456' AND c.activo")}
MES_PASADO = consulta("SELECT (date_trunc('month', now() AT TIME ZONE 'America/Bogota') - interval '1 month' + interval '14 days')::date")[0][0]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
ETIQUETA = f"{MESES[int(MES_PASADO[5:7]) - 1].capitalize()} {MES_PASADO[:4]}"


def sin_avisos(page):
    avisos = page.get_by_role("button", name="Cerrar aviso")
    while avisos.count():
        avisos.first.click()


def cobrar(caja):
    caja.keyboard.press("F8")
    cobro = caja.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    caja.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(caja.get_by_text(re.compile("Venta registrada"))).to_be_visible()


with sync_playwright() as p:
    b = abrir_navegador(p)

    # ---------- Ventas del periodo ----------
    caja = contexto(b)
    caja.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(caja)
    entrar_a_caja(caja)
    antes = consulta("SELECT coalesce(max(finalizada_en), now() - interval '1 day')::text FROM venta")[0][0]
    caja.keyboard.type(CODIGOS["Ibuprofeno 400 mg|Blíster x10"], delay=4)
    caja.keyboard.press("Enter")
    cobrar(caja)
    caja.keyboard.type(CODIGOS["Vitamina C 1 g x 12|Tubo x12"], delay=4)
    caja.keyboard.press("Enter")
    cobrar(caja)
    # Las dos ventas pasan al mes anterior (el periodo terminado que se reporta)
    ejecutar(f"UPDATE venta SET finalizada_en = '{MES_PASADO} 11:00-05' WHERE finalizada_en > '{antes}'")
    vendido = consulta(f"""SELECT pr.nombre, vl.unidades FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id JOIN producto pr ON pr.id = vl.producto_id
                           WHERE v.finalizada_en = '{MES_PASADO} 11:00-05' ORDER BY pr.nombre""")
    assert [n for n, _ in vendido] == ["Ibuprofeno 400 mg", "Vitamina C 1 g x 12"], vendido
    unidades_ibu = int(vendido[0][1])

    # ---------- La regente revisa el reporte ----------
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    expect(page).to_have_url(re.compile(r"/inicio$"))
    pendiente = page.get_by_role("listitem").filter(has_text=f"Reporte SISMED · {ETIQUETA}")
    expect(pendiente).to_contain_text("Pendiente")
    pendiente.get_by_role("link", name="Pendiente").click()
    expect(page.get_by_role("heading", name="Reporte SISMED")).to_be_visible()
    expect(page.get_by_role("note")).to_contain_text("por verificar")
    expect(page.get_by_label("Periodo", exact=True)).to_have_value(f"{MES_PASADO[:8]}01")
    expect(page.get_by_text("Registros de venta")).to_be_visible()
    validaciones = page.get_by_role("region", name="Validaciones antes de generar")
    fila_cum = validaciones.get_by_role("row").filter(has_text="Productos sin código CUM")
    expect(fila_cum).to_contain_text("Corregir")
    fila_cum.get_by_role("button", name="Asignar CUM").click()
    expect(validaciones.get_by_role("link", name="Vitamina C 1 g x 12")).to_be_visible()
    sin_avisos(page)
    shot(page, "sm01-validaciones")

    # Vista previa: el blíster de 10 tabletas sale como 0,20 cajas x50 del CUM
    page.get_by_role("button", name="Vista previa").click()
    previa = page.get_by_role("dialog", name=re.compile("^Vista previa"))
    fila = previa.get_by_role("row").filter(has_text="19934567-2")
    expect(fila).to_contain_text("Caja x50")
    expect(fila).to_contain_text(f"{unidades_ibu / 50:.2f}")
    expect(previa).not_to_contain_text("Vitamina C")
    shot(page, "sm02-vista-previa")
    previa.get_by_role("button", name="Cerrar").first.click()

    # Excluir la venta de la vitamina C con su motivo
    validaciones.get_by_role("button", name="Excluir una venta").click()
    docs = page.get_by_role("dialog", name="Ventas del periodo")
    fila_doc = docs.get_by_role("row").filter(has_text="Vitamina C 1 g x 12").first
    fila_doc.get_by_role("button", name=re.compile("^Excluir")).click()
    excluir = page.get_by_role("dialog", name="Excluir del reporte")
    excluir.get_by_label("Motivo").fill("Venta de prueba al instalar la caja")
    excluir.get_by_role("button", name="Excluir").click()
    expect(page.get_by_text("Documento excluido del reporte.")).to_be_visible()
    expect(docs.get_by_role("row").filter(has_text="Vitamina C 1 g x 12").first).to_contain_text("Excluido: Venta de prueba al instalar la caja")
    docs.get_by_role("button", name="Cerrar").first.click()
    expect(validaciones.get_by_role("row").filter(has_text="Documentos excluidos manualmente")).to_contain_text("Revisar")

    # Generar: si quedan observaciones (compras de otros recorridos sin CUM), se confirma
    page.get_by_role("button", name="Generar archivos").click()
    confirmar = page.get_by_role("dialog", name="Generar con observaciones")
    generado = page.get_by_text(f"Archivos de {ETIQUETA.lower()} generados.")
    expect(confirmar.or_(generado)).to_be_visible()
    if confirmar.is_visible():
        confirmar.get_by_role("button", name="Generar así").click()
    expect(generado).to_be_visible()
    historial = page.get_by_role("complementary")
    expect(historial.get_by_role("button", name=re.compile(r"Descargar SISMED_ventas_900123456_\d{6}\.csv"))).to_be_visible()
    sin_avisos(page)
    shot(page, "sm03-generado")
    with page.expect_download() as descarga:
        historial.get_by_role("button", name=re.compile(r"Descargar SISMED_ventas_")).first.click()
    contenido = open(descarga.value.path(), encoding="utf-8").read()
    assert "19934567-2" in contenido and "Vitamina" not in contenido, contenido

    # En el celular la página también funciona
    movil = contexto(b, ancho=390, alto=844)
    ingresar(movil, "regente@lasalud.demo")
    movil.goto(f"{APP}/sismed")
    expect(movil.get_by_role("heading", name="Reporte SISMED")).to_be_visible()
    shot(movil, "sm04-celular")

    terminar(esperados=("409",))
