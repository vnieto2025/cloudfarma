"""Recorrido del catálogo: la regente ve los productos y sus filtros, abre la ficha, crea un producto escaneando un código del
catálogo maestro, le sube foto, imprime etiquetas, importa un Excel y hace un cambio masivo de precios con vista previa;
bodega crea productos pero no toca precios."""
import io
import re
from openpyxl import Workbook
from PIL import Image
from playwright.sync_api import sync_playwright, expect
from comun import APP, OUT, contexto, shot, abrir_navegador, ingresar, terminar


def archivo_png():
    ruta = OUT / "foto-producto.png"
    Image.new("RGB", (800, 800), "#2BB596").save(ruta)
    return str(ruta)


def archivo_xlsx():
    libro = Workbook()
    hoja = libro.active
    hoja.append(["Descripción", "Molécula", "Forma", "Grupo", "PVP"])
    hoja.append(["Cetirizina 10 mg", "Cetirizina 10 mg", "tableta", "Populares", "5900"])
    hoja.append(["Crema humectante", "", "", "Cuidado personal", "22000"])
    hoja.append(["Sin forma", "Ibuprofeno 400 mg", "", "Populares", "1000"])
    ruta = OUT / "importar.xlsx"
    libro.save(ruta)
    return str(ruta)


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    ingresar(page, "regente@lasalud.demo")
    page.get_by_role("link", name="Productos", exact=True).click()
    expect(page.get_by_role("heading", name="Productos", exact=True)).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Ibuprofeno 400 mg"))).to_contain_text("Caja x50")
    expect(page.get_by_role("row", name=re.compile("Vitamina C"))).to_contain_text("Sin registro cargado")
    expect(page.get_by_role("row", name=re.compile("Protector solar"))).to_contain_text("No aplica")
    shot(page, "c01-productos")

    # Filtros
    page.get_by_role("button", name="Refrigerados").click()
    expect(page.get_by_role("row", name=re.compile("Insulina"))).to_contain_text("Refrigerado")
    expect(page.get_by_role("row", name=re.compile("Ibuprofeno"))).to_have_count(0)
    page.get_by_role("button", name="Todos", exact=True).click()
    page.get_by_role("searchbox", name="Buscar productos").fill("clonazepam")
    expect(page.get_by_role("row", name=re.compile("Clonazepam"))).to_contain_text("Controlado")
    page.get_by_role("searchbox", name="Buscar productos").fill("")

    # Ficha con pestañas
    page.get_by_role("row", name=re.compile("Ibuprofeno 400 mg")).click()
    ficha = page.get_by_role("complementary", name="Ficha de Ibuprofeno 400 mg")
    expect(ficha).to_contain_text("Sí · unidad mínima tableta")
    expect(ficha).to_contain_text("3 / 12 Caja x50")
    ficha.get_by_role("tab", name="Presentaciones").click()
    expect(ficha).to_contain_text("Caja cerrada")
    shot(page, "c02-ficha")
    # Etiquetas: se captura la impresión en vez de abrir el diálogo
    page.evaluate("window.print = () => { window.__etiquetas = document.querySelectorAll('.etiquetas-impresion svg').length }")
    ficha.get_by_role("button", name="Imprimir etiquetas").click()
    page.wait_for_function("() => window.__etiquetas !== undefined")
    assert page.evaluate("window.__etiquetas") == 2  # caja y blíster tienen código; la unidad no

    # Nuevo producto escaneando un código del catálogo maestro
    page.get_by_role("button", name="+ Nuevo producto").click()
    dialogo = page.get_by_role("dialog", name="Nuevo producto")
    dialogo.get_by_label("Código de barras").fill("7709990000016")
    dialogo.get_by_role("button", name="Continuar").click()
    expect(dialogo.get_by_text("Datos tomados del catálogo maestro")).to_be_visible()
    expect(dialogo.get_by_label("Nombre", exact=True)).to_have_value("Diclofenaco 50 mg tableta")
    expect(dialogo.get_by_label("Principio activo 1")).to_have_value("Diclofenaco")
    dialogo.get_by_label("Nombre de la presentación 1").fill("Caja x30")
    dialogo.get_by_label("Unidades de la presentación 1").fill("30")
    dialogo.get_by_label("Precio de la presentación 1").fill("9000")
    dialogo.get_by_role("button", name="+ Agregar presentación").click()
    dialogo.get_by_label("Nombre de la presentación 2").fill("Blíster x10")
    dialogo.get_by_label("Unidades de la presentación 2").fill("10")
    dialogo.get_by_role("button", name=re.compile("Sugerido")).click()
    expect(dialogo.get_by_label("Precio de la presentación 2")).to_have_value("3000")
    shot(page, "c03-nuevo-desde-maestro")
    dialogo.get_by_role("button", name="Crear producto").click()
    ficha = page.get_by_role("complementary", name="Ficha de Diclofenaco 50 mg tableta")
    expect(ficha).to_contain_text("datos del catálogo maestro")
    # Foto
    ficha.locator("input[type=file]").set_input_files(archivo_png())
    expect(ficha.get_by_role("img", name="Foto principal")).to_be_visible()

    # El mismo código otra vez: ya existe
    page.get_by_role("button", name="+ Nuevo producto").click()
    dialogo = page.get_by_role("dialog", name="Nuevo producto")
    dialogo.get_by_label("Código de barras").fill("7709990000016")
    dialogo.get_by_role("button", name="Continuar").click()
    expect(dialogo.get_by_role("alert")).to_contain_text("ya es de Diclofenaco 50 mg tableta")
    dialogo.get_by_role("button", name="Cerrar").click()

    # Importación
    page.get_by_role("button", name="Importar Excel").click()
    importar = page.get_by_role("dialog", name="Importar productos desde Excel")
    importar.locator("input[type=file]").set_input_files(archivo_xlsx())
    expect(importar.get_by_label("Dato de la columna Descripción")).to_have_value("nombre")
    expect(importar.get_by_label("Dato de la columna PVP")).to_have_value("precio")
    importar.get_by_role("button", name="Revisar el archivo").click()
    expect(importar.get_by_text("2 correctas")).to_be_visible()
    expect(importar.get_by_text("1 con error")).to_be_visible()
    shot(page, "c04-importacion")
    importar.get_by_role("button", name="Importar 2 productos").click()
    expect(importar.get_by_role("status")).to_contain_text("Se importaron 2 productos")
    importar.get_by_role("button", name="Listo").click()
    page.get_by_role("searchbox", name="Buscar productos").fill("cetirizina")
    expect(page.get_by_role("row", name=re.compile("Cetirizina 10 mg"))).to_contain_text("$5.900")

    # Importación de precios por presentación
    libro = Workbook()
    hoja = libro.active
    hoja.append(["Producto", "Presentación", "PVP"])
    hoja.append(["Ibuprofeno 400 mg", "Blíster x10", "2950"])
    ruta_precios = OUT / "precios.xlsx"
    libro.save(ruta_precios)
    page.get_by_role("searchbox", name="Buscar productos").fill("")
    page.get_by_role("button", name="Importar precios").click()
    precios = page.get_by_role("dialog", name="Importar precios desde Excel")
    precios.locator("input[type=file]").set_input_files(str(ruta_precios))
    precios.get_by_role("button", name="Revisar el archivo").click()
    precios.get_by_role("button", name=re.compile("Importar 1 precios")).click()
    expect(precios.get_by_role("status")).to_contain_text("Se importaron 1 precios")
    precios.get_by_role("button", name="Listo").click()

    # Cambio masivo con vista previa
    page.get_by_role("link", name="Configuración").click()
    page.get_by_role("link", name="Impuestos y precios").click()
    page.get_by_label("Porcentaje (negativo para bajar)").fill("10")
    page.get_by_label("Laboratorio").select_option(label="Lab. Andes")
    page.get_by_label("Redondear a").select_option(label="$100")
    page.get_by_role("button", name="Ver cómo quedan").click()
    vista = page.get_by_role("dialog", name="Así quedarían los precios")
    expect(vista.get_by_role("row", name=re.compile("Loratadina"))).to_contain_text("$7.600")
    shot(page, "c05-cambio-masivo")
    vista.get_by_role("button", name=re.compile("Aplicar")).click()
    expect(page.get_by_text(re.compile("Se cambiaron \\d+ precios"))).to_be_visible()
    page.context.close()

    # Bodega: crea productos, pero el precio no se le habilita
    page = contexto(b)
    ingresar(page, "bodega@lasalud.demo")
    page.get_by_role("link", name="Productos", exact=True).click()
    page.get_by_role("button", name="+ Nuevo producto").click()
    dialogo = page.get_by_role("dialog", name="Nuevo producto")
    dialogo.get_by_role("button", name="No tiene código").click()
    expect(dialogo.get_by_label("Precio de la presentación 1")).to_be_disabled()
    expect(dialogo.get_by_text("Tu rol no cambia precios")).to_be_visible()
    page.context.close()

    cel = contexto(b, 390, 844)
    ingresar(cel, "regente@lasalud.demo")
    cel.goto(f"{APP}/productos")
    expect(cel.get_by_role("heading", name="Productos", exact=True)).to_be_visible()
    shot(cel, "c06-celular-productos")
    b.close()

terminar(esperados=("status of 400",))
