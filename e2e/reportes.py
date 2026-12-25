"""Recorrido de reportes (fase 4, bloque 5; 11-13, boceto 23): la cajera vende un blíster x10 de ibuprofeno y un tubo de vitamina C.
La regente abre Reportes, busca, marca un favorito, abre «Ventas por producto» de hoy, lo agrupa por laboratorio, filtra un producto
y lo exporta a Excel y PDF; revisa el margen y entra a un reporte de cumplimiento. El contador ve los reportes de su permiso
(sin libro de controlados ni auditoría) y la página funciona en el celular."""
import re
import zipfile
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja, ingresar, APP, CLAVE

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456' AND c.activo")}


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

    # ---------- Ventas de hoy ----------
    caja = contexto(b)
    caja.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(caja)
    entrar_a_caja(caja)
    caja.keyboard.type(CODIGOS["Ibuprofeno 400 mg|Blíster x10"], delay=4)
    caja.keyboard.press("Enter")
    cobrar(caja)
    caja.keyboard.type(CODIGOS["Vitamina C 1 g x 12|Tubo x12"], delay=4)
    caja.keyboard.press("Enter")
    cobrar(caja)
    vendido = dict(consulta("""SELECT pr.nombre, sum(vl.total)::bigint FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
                               JOIN producto pr ON pr.id = vl.producto_id WHERE v.estado = 'finalizada'
                               AND (v.finalizada_en AT TIME ZONE 'America/Bogota')::date = (now() AT TIME ZONE 'America/Bogota')::date
                               GROUP BY pr.nombre"""))
    ibu, vit = int(vendido["Ibuprofeno 400 mg"]), int(vendido["Vitamina C 1 g x 12"])
    pesos = lambda v: f"${v:,}".replace(",", ".")  # noqa: E731

    # ---------- La regente en Reportes ----------
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    page.get_by_role("navigation").get_by_role("link", name="Reportes").click()
    expect(page.get_by_role("heading", name="Reportes", exact=True)).to_be_visible()
    for grupo in ("Ventas", "Rentabilidad", "Inventario", "Compras", "Caja y dinero", "Cumplimiento"):
        expect(page.get_by_role("heading", name=grupo, exact=True)).to_be_visible()
    sin_avisos(page)
    shot(page, "rp01-catalogo")

    # Buscar y marcar un favorito
    page.get_by_label("Buscar un reporte").fill("margen")
    expect(page.get_by_role("link", name=re.compile("^Margen por producto"))).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("^Ventas por hora"))).to_have_count(0)
    page.get_by_label("Buscar un reporte").fill("")
    page.get_by_role("button", name="Marcar Ventas por producto, categoría y laboratorio como favorito").click()
    page.get_by_role("button", name="★ Favoritos").click()
    expect(page.get_by_role("link", name=re.compile("^Ventas por producto"))).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("^Margen por producto"))).to_have_count(0)

    # Ventas por producto de hoy: cuadra con lo vendido en la caja
    page.get_by_role("link", name=re.compile("^Ventas por producto")).click()
    expect(page.get_by_role("heading", name="Ventas por producto, categoría y laboratorio")).to_be_visible()
    page.get_by_role("group", name="Rango rápido").get_by_role("button", name="Hoy").click()
    tabla = page.get_by_role("region", name="Ventas por producto, categoría y laboratorio")
    expect(tabla.get_by_role("row").filter(has_text="Ibuprofeno 400 mg")).to_contain_text(pesos(ibu))
    expect(tabla.get_by_role("row").filter(has_text="Vitamina C 1 g x 12")).to_contain_text(pesos(vit))
    expect(tabla.locator("tfoot")).to_contain_text(pesos(ibu + vit))
    sin_avisos(page)
    shot(page, "rp02-ventas-producto")

    # Agrupado por laboratorio
    page.get_by_label("Agrupar por").select_option("laboratorio")
    page.get_by_role("button", name="Ver reporte").click()
    expect(tabla.get_by_role("columnheader", name="Laboratorio")).to_be_visible()
    expect(tabla.get_by_role("row").filter(has_text="Lab. Sur")).to_contain_text(pesos(ibu + vit))
    page.get_by_label("Agrupar por").select_option("producto")

    # Un producto: solo su fila
    page.get_by_label("Producto (opcional)").fill("Vitamina")
    page.get_by_role("option", name=re.compile("Vitamina C 1 g x 12")).click()
    expect(tabla.get_by_role("row").filter(has_text="Ibuprofeno 400 mg")).to_have_count(0)
    expect(tabla.get_by_role("row").filter(has_text="Vitamina C 1 g x 12")).to_be_visible()
    expect(page.get_by_text(re.compile("Producto: Vitamina C 1 g x 12"))).to_be_visible()

    # Excel y PDF con las mismas filas
    with page.expect_download() as descarga:
        page.get_by_role("button", name="Exportar a Excel").click()
    assert descarga.value.suggested_filename.startswith("ventas-producto-") and descarga.value.suggested_filename.endswith(".xlsx")
    with zipfile.ZipFile(descarga.value.path()) as libro:
        textos = libro.read("xl/sharedStrings.xml").decode("utf-8") if "xl/sharedStrings.xml" in libro.namelist() else \
            "".join(libro.read(n).decode("utf-8") for n in libro.namelist() if n.startswith("xl/worksheets/"))
    assert "Vitamina C 1 g x 12" in textos and "Ibuprofeno" not in textos, textos[:500]
    with page.expect_download() as descarga:
        page.get_by_role("button", name="PDF").click()
    assert open(descarga.value.path(), "rb").read(4) == b"%PDF"
    page.get_by_role("button", name="Quitar el filtro Vitamina C 1 g x 12").click()
    expect(tabla.get_by_role("row").filter(has_text="Ibuprofeno 400 mg")).to_be_visible()

    # Margen: venta sin IVA, costo y margen
    page.get_by_role("link", name="← Todos los reportes").click()
    page.get_by_role("link", name=re.compile("^Margen por producto")).click()
    page.get_by_role("group", name="Rango rápido").get_by_role("button", name="Hoy").click()
    margen = page.get_by_role("region", name="Margen por producto, laboratorio y categoría")
    expect(margen.get_by_role("columnheader", name="Margen")).to_be_visible()
    expect(margen.get_by_role("row").filter(has_text="Ibuprofeno 400 mg")).to_contain_text("%")
    sin_avisos(page)
    shot(page, "rp03-margen")

    # Cumplimiento lleva a su pantalla
    page.get_by_role("link", name="← Todos los reportes").click()
    page.get_by_role("link", name="Archivos SISMED").click()
    expect(page.get_by_role("heading", name="Reporte SISMED")).to_be_visible()

    # ---------- El contador ----------
    contador = contexto(b)
    contador.goto(f"{APP}/ingresar")
    contador.get_by_label("Correo").fill("contador@demo.co")
    contador.get_by_label("Clave").fill(CLAVE)
    contador.get_by_role("button", name="Ingresar").click()
    contador.get_by_role("button", name="Droguería La Salud").click()
    contador.get_by_role("navigation").get_by_role("link", name="Reportes").click()
    expect(contador.get_by_role("link", name=re.compile("^Margen por producto"))).to_be_visible()
    expect(contador.get_by_role("link", name="Libro de controlados")).to_have_count(0)
    expect(contador.get_by_role("link", name="Auditoría de usuarios")).to_have_count(0)
    contador.get_by_role("link", name=re.compile("^Ventas por vendedor")).click()
    contador.get_by_role("group", name="Rango rápido").get_by_role("button", name="Hoy").click()
    expect(contador.get_by_role("region", name="Ventas por vendedor y cajero").locator("tfoot")).to_contain_text(pesos(ibu + vit))

    # En el celular
    movil = contexto(b, ancho=390, alto=844)
    ingresar(movil, "regente@lasalud.demo")
    movil.goto(f"{APP}/reportes/ventas_periodo")
    expect(movil.get_by_role("heading", name="Ventas por día, semana y mes")).to_be_visible()
    expect(movil.get_by_role("region", name="Ventas por día, semana y mes").locator("tfoot")).to_contain_text(pesos(ibu + vit))
    shot(movil, "rp04-celular")

    terminar()
