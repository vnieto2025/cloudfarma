"""Recorrido de las operaciones de inventario: bodega carga inventario y da de baja un lote vencido con autorización del
supervisor; la regente ajusta, traslada, cuenta una vitrina (conteo ciego) y la cierra con diferencias, revisa el kardex,
lo exporta e importa inventario desde Excel."""
import re
from openpyxl import Workbook
from playwright.sync_api import sync_playwright, expect
from comun import APP, OUT, contexto, shot, abrir_navegador, ingresar, terminar


def archivo_inventario():
    libro = Workbook()
    hoja = libro.active
    hoja.append(["Producto", "Lote", "Vencimiento", "Ubicación", "Cantidad"])
    hoja.append(["Protector solar FPS 50", "PS900", "12/2029", "CEN-EXH-B-01", "6"])
    hoja.append(["No existe", "X", "12/2029", "CEN-EXH-B-01", "6"])
    ruta = OUT / "inventario.xlsx"
    libro.save(ruta)
    return str(ruta)


with sync_playwright() as p:
    b = abrir_navegador(p)

    # Bodega: carga inicial y merma con supervisor
    page = contexto(b)
    ingresar(page, "bodega@lasalud.demo")
    page.goto(f"{APP}/lotes")
    page.get_by_role("button", name="Cargar inventario").click()
    dialogo = page.get_by_role("dialog", name="Cargar inventario inicial")
    dialogo.get_by_label("Producto").fill("Loratadina")
    dialogo.get_by_role("option", name=re.compile("Loratadina 10 mg")).click()
    dialogo.get_by_label("Número de lote").fill("L3000")
    dialogo.get_by_label("Vence").fill("2028-10-31")
    dialogo.get_by_label("Ubicación").select_option(label="Vitrina A · nivel 1 · CEN-EXH-A-01")
    dialogo.get_by_label("Cajas").fill("2")
    expect(dialogo.get_by_label(re.compile("Costo por"))).to_have_count(0)  # bodega no ve costos
    shot(page, "o01-carga-inicial")
    dialogo.get_by_role("button", name="Guardar").click()
    expect(page.get_by_text("Inventario cargado.")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("L3000"))).to_contain_text("2 cajas")

    page.get_by_role("row", name=re.compile("L1999")).get_by_role("button", name="Dar de baja").click()
    dialogo = page.get_by_role("dialog", name="Dar de baja (merma)")
    expect(dialogo.get_by_label("Motivo")).to_have_value("vencido")
    dialogo.get_by_label("Unidades sueltas (unidad)").fill("4")
    dialogo.get_by_role("button", name="Dar de baja").click()
    supervisor = page.get_by_role("dialog", name="Autorización del supervisor")
    expect(supervisor).to_contain_text("Registrar una merma")
    supervisor.get_by_label("Motivo").fill("Vencido en vitrina")
    supervisor.get_by_label("Correo del supervisor").fill("regente@lasalud.demo")
    supervisor.get_by_label("Clave del supervisor").fill("farmacia2026")
    shot(page, "o02-supervisor")
    supervisor.get_by_role("button", name="Autorizar").click()
    expect(page.get_by_text("Merma registrada.")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("L1999"))).to_have_count(0)
    page.context.close()

    # Regente: ajuste, traslado, conteo, kardex e importación
    page = contexto(b)
    ingresar(page, "regente@lasalud.demo")
    page.goto(f"{APP}/lotes")
    page.get_by_role("row", name=re.compile("IB402")).get_by_role("button", name="Ajustar").click()
    dialogo = page.get_by_role("dialog", name="Ajuste de inventario")
    dialogo.get_by_label("Unidades sueltas (tableta)").fill("3")
    dialogo.get_by_role("button", name="Guardar").click()
    expect(page.get_by_text("Ajuste registrado.")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("IB402"))).to_contain_text("8 cajas + 1 u")

    page.get_by_role("row", name=re.compile("IB517")).get_by_role("button", name="Trasladar").click()
    dialogo = page.get_by_role("dialog", name="Trasladar")
    dialogo.get_by_label("Llevar a").select_option(label="Vitrina A · nivel 2 · CEN-EXH-A-02")
    dialogo.get_by_label("Cajas cerradas").fill("1")
    dialogo.get_by_role("button", name="Trasladar").click()
    expect(page.get_by_text("Traslado registrado.")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("IB517")).filter(has_text="Bodega")).to_contain_text("9 cajas")

    # Conteo ciego de la vitrina A · nivel 1
    page.get_by_role("link", name="Ubicaciones", exact=True).click()
    page.get_by_role("row", name=re.compile("^— Vitrina A · nivel 1")).click()
    page.get_by_role("button", name="Contar ahora").click()
    expect(page.get_by_role("heading", name="Conteo de Vitrina A · nivel 1")).to_be_visible()
    page.get_by_label("Producto", exact=True).fill("Vitamina")
    page.get_by_role("option", name=re.compile("Vitamina C")).click()
    page.get_by_label("Cajas", exact=True).fill("2")
    page.get_by_role("button", name="Registrar").click()
    expect(page.get_by_role("row", name=re.compile("VC015"))).to_contain_text("2 cajas")
    expect(page.get_by_role("columnheader", name="Sistema")).to_have_count(0)  # ciego
    shot(page, "o03-conteo")
    page.get_by_role("button", name="Cerrar conteo").click()
    page.get_by_role("dialog", name="Cerrar el conteo").get_by_role("button", name="Cerrar y ajustar").click()
    resultado = page.get_by_role("dialog", name="Conteo cerrado")
    expect(resultado).to_contain_text("L3000")  # las 2 cajas de Loratadina no se contaron
    expect(resultado).to_contain_text("-20 u")
    resultado.get_by_role("button", name="Listo").click()
    expect(page.get_by_role("columnheader", name="Diferencia")).to_be_visible()

    # Kardex del Ibuprofeno
    page.goto(f"{APP}/productos")
    page.get_by_role("row", name=re.compile("Ibuprofeno 400 mg")).click()
    page.get_by_role("link", name="Ver kardex").click()
    expect(page.get_by_role("heading", name=re.compile("Kardex · Ibuprofeno 400 mg"))).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Ajuste −"))).to_contain_text("Error de conteo")
    expect(page.get_by_role("row", name=re.compile(r"Traslado \(entra\)"))).to_contain_text("Vitrina A · nivel 2")
    shot(page, "o04-kardex")
    with page.expect_download() as descarga:
        page.get_by_role("button", name="Exportar a Excel").click()
    assert descarga.value.suggested_filename.startswith("kardex-ibuprofeno")

    # Importar inventario desde Excel
    page.goto(f"{APP}/lotes")
    page.get_by_role("button", name="Importar inventario").click()
    importar = page.get_by_role("dialog", name="Importar inventario inicial desde Excel")
    importar.locator("input[type=file]").set_input_files(archivo_inventario())
    importar.get_by_role("button", name="Revisar el archivo").click()
    expect(importar.get_by_text("1 correctas")).to_be_visible()
    importar.get_by_role("button", name=re.compile("Importar 1 líneas")).click()
    expect(importar.get_by_role("status")).to_contain_text("Se importaron 1 líneas de inventario")
    importar.get_by_role("button", name="Listo").click()
    expect(page.get_by_role("row", name=re.compile("PS900"))).to_be_visible()
    b.close()

terminar(esperados=("status of 400", "status of 409"))
