"""Recorrido de fórmula médica y controlados (F2-01 §12 pruebas 5 y 6, boceto 06): con un Rx y un controlado, F8 abre primero
la fórmula; sin recetario ni foto no se puede guardar; con todo completo sigue al cobro y la venta queda con su fórmula
(datos del paciente cifrados). En la segunda venta el médico sale del directorio y la fórmula se abre desde la etiqueta."""
import re
import tempfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
FOTO = Path(tempfile.gettempdir()) / "formula_0412.jpg"
Image.new("RGB", (800, 600), (240, 240, 230)).save(FOTO, "JPEG")


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def lineas(page):
    return page.get_by_role("list", name="Líneas de la venta").locator("li.linea")


def finalizar_exacto(page):
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    try:
        expect(page.get_by_text(re.compile("Venta registrada · Comprobante de venta"))).to_be_visible()
    except AssertionError:
        print("COBRO:", cobro.inner_text() if cobro.is_visible() else "(cerrado)")
        raise


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)
    entrar_a_caja(page)

    escanear(page, CODIGOS["Amoxicilina 500 mg|Caja x50"])
    escanear(page, CODIGOS["Clonazepam 2 mg|Caja x30"])
    escanear(page, CODIGOS["Loratadina 10 mg|Caja x10"])
    expect(lineas(page).nth(0)).to_contain_text("Rx · fórmula pendiente")
    expect(lineas(page).nth(1)).to_contain_text("Controlado · registro pendiente")

    # Prueba 5: F8 abre la fórmula primero
    page.keyboard.press("F8")
    formula = page.get_by_role("dialog", name="Fórmula médica y controlados")
    expect(formula).to_contain_text("Dato sensible · acceso auditado")
    expect(formula.get_by_label("Documento *")).to_be_focused()
    guardar = formula.get_by_role("button", name="Guardar y continuar al cobro")
    expect(guardar).to_be_disabled()
    formula.get_by_label("Documento *").fill("52.381.904")
    formula.get_by_label("Nombre completo *").fill("María Rodríguez Pérez")
    formula.get_by_label("Teléfono").fill("3104821190")
    formula.get_by_role("button", name="+ Nuevo médico").click()
    formula.get_by_label("Nombre del médico *").fill("Jorge Andrés Gómez")
    formula.get_by_label("Registro profesional *").fill("1024338")
    formula.get_by_label("Especialidad").fill("Medicina general")
    formula.get_by_label("Número de fórmula").fill("0412-88")
    formula.get_by_label("Fecha de expedición *").fill(consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date - 2")[0][0])
    formula.get_by_label("Entidad / EPS").fill("Sura")
    formula.get_by_label("Cantidad formulada *").fill("90")
    # Prueba 6: el controlado sin recetario ni foto no deja seguir
    expect(formula.get_by_text("Falta 2 campos obligatorios").or_(formula.get_by_text("Faltan 2 campos obligatorios"))).to_be_visible()
    expect(guardar).to_be_disabled()
    formula.get_by_label("Recetario oficial N.º *").fill("RO-0099812")
    formula.get_by_label("Archivo de la fórmula").set_input_files(str(FOTO))
    expect(formula).to_contain_text("formula_0412.jpg")
    shot(page, "c09-formula")
    guardar.click()
    expect(formula).to_be_hidden()
    finalizar_exacto(page)
    fila = consulta("SELECT count(*), max(m.nombre), bool_and(f.foto_archivo IS NOT NULL) FROM formula f JOIN medico m ON m.id = f.medico_id")[0]
    assert fila == ["1", "Jorge Andrés Gómez", "True"], fila
    lineas_f = consulta("SELECT controlado, formulada_unidades, dispensada_unidades, parcial FROM formula_linea ORDER BY controlado")
    assert lineas_f == [["False", "50", "50", "False"], ["True", "90", "30", "True"]], lineas_f
    assert "52381904" not in str(consulta("SELECT encode(paciente_cifrado, 'escape') FROM formula"))

    # Segunda venta: la fórmula se abre desde la etiqueta y el médico sale del directorio
    escanear(page, CODIGOS["Amoxicilina 500 mg|Caja x50"])
    lineas(page).first.get_by_role("button", name="Rx · fórmula pendiente").click()
    formula = page.get_by_role("dialog", name="Fórmula médica y controlados")
    formula.get_by_label("Documento *").fill("1020304050")
    formula.get_by_label("Nombre completo *").fill("Pedro Pérez")
    formula.get_by_label("Buscar por nombre o registro").fill("Jorge")
    formula.get_by_role("button", name=re.compile("Jorge Andrés Gómez")).click()
    expect(formula).to_contain_text("1 fórmulas previas")
    formula.get_by_label("Fecha de expedición *").fill(consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date")[0][0])
    formula.get_by_role("button", name="Guardar fórmula").click()
    expect(lineas(page).first).to_contain_text("Rx · fórmula registrada")
    page.keyboard.press("F8")
    finalizar_exacto(page)
    assert consulta("SELECT count(*), count(DISTINCT medico_id) FROM formula")[0] == ["2", "1"]

    terminar()
