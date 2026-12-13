"""Recorrido del tablero (fase 3, bloque 7; 10-tablero, boceto 09): el cajero vende una caja de loratadina y la administradora
ve en el tablero la venta del día, la utilidad, el efectivo esperado y las cajas abiertas; las alertas operativas (el lote
vencido en exhibición) y "Para revisar esta semana" (un producto que piden y no hay); los vencimientos con su semáforo y la
acción de cada lote (liquidar, pasar a exhibición); el inventario que pide acción, del que arma el pedido sugerido y lo baja
en PDF; ventas por hora, próximos 7 días y farmacia. Resuelve una alerta. En el celular todo va en una columna. Bodega cae
en su inicio (compras por recibir, lotes por ubicar, conteos) y el cajero, directo en la caja."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, ingresar, APP

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}

# Esta semana preguntaron 6 veces por la Vitamina C y no había (venta perdida): pasa el mínimo de 5 de "Para revisar"
ejecutar("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id, creado_en)
            SELECT gen_random_uuid(), p.empresa_id, s.id, p.id, 1, 'nada', u.id, now() - interval '1 day'
            FROM producto p JOIN sede s ON s.empresa_id = p.empresa_id AND s.nombre = 'Sede Centro' JOIN usuario u ON u.correo = 'cajero@lasalud.demo',
                 generate_series(1, 6)
            WHERE p.nombre = 'Vitamina C 1 g x 12'""")
# La amoxicilina tiene 100 unidades y su mínimo pasa a 200: entra al pedido sugerido
ejecutar("UPDATE producto SET minimo_u = 200, maximo_u = 400 WHERE nombre = 'Amoxicilina 500 mg'")

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))

    # El cajero entra directo a la caja (no ve el tablero) y vende una caja de loratadina: $6.900
    emparejar_caja(page)
    entrar_a_caja(page)
    page.keyboard.type(CODIGOS["Loratadina 10 mg|Caja x10"], delay=4)
    page.keyboard.press("Enter")
    expect(page.locator("[data-prueba=total]")).to_have_text("$6.900")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    page.context.close()

    # La administradora ve su tablero (boceto 09)
    admin = contexto(b)
    admin.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(admin, "admin@lasalud.demo")
    expect(admin.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    kpis = admin.locator(".kpis")
    expect(kpis.locator("article").filter(has_text="Ventas hoy")).to_contain_text("$6.900")
    # Costo de la caja de loratadina $4.100 → utilidad $2.800 (la loratadina no lleva IVA)
    expect(kpis.locator("article").filter(has_text="Utilidad bruta")).to_contain_text("$2.800")
    expect(kpis.locator("article").filter(has_text="Utilidad bruta")).to_contain_text("Margen 40,6 %")
    expect(kpis.locator("article").filter(has_text="Ventas registradas")).to_contain_text("Ticket promedio $6.900")
    expect(kpis.locator("article").filter(has_text="Efectivo esperado en caja")).to_contain_text("$6.900")
    expect(kpis.locator("article").filter(has_text="Efectivo esperado en caja")).to_contain_text(re.compile(r"1 de \d+ caja"))

    # Lo que pide atención hoy: el lote vencido en exhibición y el que vence pronto
    atencion = admin.get_by_role("region", name="Pide atención hoy")
    expect(atencion).to_contain_text("1 lote vencido en exhibición")
    expect(atencion).to_contain_text("vence en 30 días o menos")

    # Para revisar esta semana: piden Vitamina C y no hay
    revisar = admin.get_by_role("region", name="Para revisar esta semana")
    expect(revisar).to_contain_text("Piden Vitamina C 1 g x 12 y no hay")
    expect(revisar).to_contain_text("Se dejó de vender 6 veces esta semana")

    # Vencimientos: el semáforo y la acción de cada lote
    venc = admin.get_by_role("region", name="Vencimientos")
    expect(venc.locator(".mosaico.rojo")).to_contain_text("1 lote")
    expect(venc.get_by_role("row", name=re.compile("Lote L2309"))).to_contain_text("12 días")
    expect(venc.get_by_role("row", name=re.compile("Lote L2309")).get_by_role("link", name="Liquidar")).to_be_visible()
    expect(venc.get_by_role("row", name=re.compile("Lote AX774")).get_by_role("link", name="Pasar a exhibición")).to_be_visible()

    # Inventario que pide acción, ventas por hora, próximos 7 días y farmacia
    inv = admin.get_by_role("region", name="Inventario que pide acción")
    expect(inv).to_contain_text("Vitamina C 1 g x 12")
    expect(inv).to_contain_text("6 búsquedas")
    expect(inv.get_by_role("listitem").filter(has_text="Amoxicilina 500 mg")).to_contain_text("100 de mín. 200")
    expect(atencion).to_contain_text("1 bajo el mínimo")
    horas = admin.get_by_role("region", name="Ventas por hora · hoy")
    expect(horas).to_contain_text("Pico de")
    expect(admin.get_by_role("region", name="Próximos 7 días")).to_be_visible()
    farmacia = admin.get_by_role("region", name="Farmacia y cumplimiento")
    expect(farmacia).to_contain_text("llega en la fase 4")
    expect(farmacia).to_contain_text("Ventas con fórmula hoy")
    admin.wait_for_timeout(300)
    shot(admin, "t01-tablero")

    # Armar pedido sugerido desde el tablero y bajarlo en PDF (F3-01 tarea 7.8)
    inv.get_by_role("button", name="Armar pedido sugerido").click()
    pedido = admin.get_by_role("dialog", name="Pedido sugerido")
    expect(pedido.get_by_role("row", name=re.compile("Amoxicilina 500 mg"))).to_be_visible()
    with admin.expect_download() as descarga:
        pedido.get_by_role("button", name="Descargar PDF").click()
    archivo = descarga.value
    assert re.match(r"pedido-sugerido-\d{4}-\d{2}-\d{2}\.pdf$", archivo.suggested_filename), archivo.suggested_filename
    assert open(archivo.path(), "rb").read(8) == b"%PDF-1.4"
    shot(admin, "t02-pedido-sugerido")
    pedido.get_by_role("button", name="Cerrar").click()

    # La acción de una alerta lleva a su pantalla con el filtro puesto; volver y resolverla a mano
    atencion.get_by_role("listitem").filter(has_text="1 lote vencido en exhibición").get_by_role("button", name="Ver lotes").click()
    expect(admin).to_have_url(re.compile("/lotes\\?filtro=vencidos"))
    expect(admin.get_by_role("row", name=re.compile("Lote L1999"))).to_be_visible()
    admin.go_back()
    revisar = admin.get_by_role("region", name="Para revisar esta semana")
    revisar.get_by_role("button", name=re.compile("^Marcar como revisada: Piden Vitamina C")).click()
    expect(revisar).not_to_contain_text("Piden Vitamina C")
    estado = consulta("SELECT estado, resuelta_por IS NOT NULL FROM alerta WHERE tipo = 'ventas_perdidas'")
    assert estado == [["resuelta", "True"]], estado
    admin.reload()
    expect(admin.get_by_role("region", name="Para revisar esta semana")).to_contain_text("Nada fuera de lo normal")

    # En el celular: una columna, primero los indicadores y lo que pide atención (tarea 7.7)
    cel = contexto(b, 390, 844)
    ingresar(cel, "admin@lasalud.demo")
    expect(cel.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    expect(cel.get_by_role("region", name="Pide atención hoy")).to_be_visible()
    ancho = cel.evaluate("document.documentElement.scrollWidth")
    assert ancho <= 390, ancho  # nada se sale por el costado
    shot(cel, "t03-tablero-celular")
    cel.context.close()

    # Bodega cae en su inicio (tarea 7.5)
    bodega = contexto(b)
    ingresar(bodega, "bodega@lasalud.demo")
    expect(bodega).to_have_url(re.compile("/inicio$"))
    for titulo in ("Compras por recibir", "Lotes por ubicar", "Conteos pendientes"):
        expect(bodega.get_by_role("heading", name=titulo)).to_be_visible()
    expect(bodega.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Tablero")).to_have_count(0)
    shot(bodega, "t04-inicio-bodega")
    b.close()

terminar()
