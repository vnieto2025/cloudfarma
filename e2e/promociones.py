"""Recorrido de promociones (fase 3, bloque 6; 12-promociones, boceto 15): la regente activa la liquidación por vencimiento desde
Lotes con las reglas sugeridas (el lote que vence en 12 días queda en −30 %, solo ese lote) y crea un descuento por laboratorio
desde su plantilla; el cajero vende el producto y la caja aplica la mejor (la liquidación), con el precio tachado, la nota roja,
el aviso de uso crónico y la línea "Promociones aplicadas"; la venta guarda la regla; la regente ve los resultados, la revisión
del piso de precio y termina una promoción."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, ingresar, APP

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))

    # La regente activa la liquidación automática desde Lotes (boceto 15)
    regente = contexto(b)
    regente.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(regente, "regente@lasalud.demo")
    regente.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Lotes y vencimientos").click()
    panel = regente.get_by_role("complementary", name="Liquidación automática")
    expect(panel).to_contain_text("Sin liquidación activa")
    panel.get_by_role("button", name="Activar liquidación").click()
    dialogo = regente.get_by_role("dialog", name="Liquidar próximos a vencer")
    expect(dialogo.get_by_label("Nombre")).to_have_value("Liquidación por vencimiento")
    expect(dialogo.get_by_label("Días del escalón 3")).to_have_value("30")
    expect(dialogo.get_by_label("Descuento del escalón 3")).to_have_value("30")
    dialogo.get_by_role("button", name="Crear promoción").click()
    expect(regente.get_by_text("Promoción creada: la caja la aplica desde ya.")).to_be_visible()
    for texto in ("Faltan 90 días o menos", "−10 %", "Faltan 30 días o menos", "−30 %", "Controlados"):
        expect(panel).to_contain_text(texto)
    # Solo el lote que vence en 12 días lleva la liquidación; el resto de la loratadina no (RN-LOT-04)
    fila = regente.get_by_role("row", name=re.compile("Lote L2309"))
    expect(fila).to_contain_text("Liquidación −30 %")
    expect(fila.get_by_role("button", name="Ver promo")).to_be_visible()
    regente.get_by_role("button", name="Con liquidación activa").click()
    expect(regente.get_by_role("row", name=re.compile("Lote L2309"))).to_be_visible()
    expect(regente.get_by_role("row", name=re.compile("Lote IB402"))).to_have_count(0)
    shot(regente, "pr01-lotes-liquidacion")

    # Descuento por laboratorio desde su plantilla: 10 % en Lab. Andes (también alcanza la loratadina)
    regente.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Promociones").click()
    expect(regente.get_by_role("heading", name="Promociones", exact=True)).to_be_visible()
    regente.get_by_role("button", name=re.compile("^Descuento por laboratorio")).click()
    lab = regente.get_by_role("dialog", name="Descuento por laboratorio")
    lab.get_by_label("Nombre").fill("Semana Lab. Andes")
    lab.get_by_label("Descuento (%)").fill("10")
    lab.get_by_label("Laboratorios").select_option(label="Lab. Andes")
    expect(lab.locator(".elegidos")).to_contain_text("Lab. Andes")
    lab.get_by_role("button", name="Crear promoción").click()
    expect(regente.get_by_text("Promoción creada: la caja la aplica desde ya.")).to_be_visible()
    expect(regente.get_by_role("row", name=re.compile("Semana Lab. Andes"))).to_contain_text("Activa")
    assert consulta("SELECT count(*) FROM promocion WHERE estado = 'activa'")[0][0] == "2"

    # La loratadina es de uso crónico: la caja avisa que el lote liquidado vence antes del tratamiento (RN-PRM-06)
    ejecutar("UPDATE producto SET uso_cronico = true WHERE nombre = 'Loratadina 10 mg'")

    # El cajero vende una caja: gana la liquidación (−30 % = $2.070) sobre el 10 % del laboratorio (RN-PRM-01)
    emparejar_caja(page)
    entrar_a_caja(page)
    page.keyboard.type(CODIGOS["Loratadina 10 mg|Caja x10"], delay=4)
    page.keyboard.press("Enter")
    expect(page.locator(".promo-linea")).to_contain_text("Liquidación por vencimiento −30 % ($2.070 menos)")
    expect(page.locator(".tachado").first).to_have_text("$6.900")
    expect(page.locator(".aviso-cronico")).to_contain_text("Vence en menos de 30 días")
    expect(page.locator(".fila").filter(has_text="Promociones aplicadas")).to_contain_text("−$2.070")
    expect(page.locator("[data-prueba=total]")).to_have_text("$4.830")
    shot(page, "pr02-caja-liquidacion")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    # La línea guarda la regla aplicada (F3-01 tarea 6.5)
    fila = consulta("SELECT p.nombre, l.descuento_promocion, l.descuento, l.total FROM venta_linea l JOIN promocion p ON p.id = l.promocion_id")
    assert fila == [["Liquidación por vencimiento", "2070", "2070", "4830"]], fila

    # La regente ve los resultados y lo recuperado en el panel de Lotes
    regente.reload()
    expect(regente.get_by_role("row", name=re.compile("Liquidación por vencimiento"))).to_contain_text("$2.070")
    expect(regente.locator(".kpi").filter(has_text="Recuperado con liquidación")).to_contain_text("$4.830")

    # Promo de temporada del 95 %: la revisión muestra lo que queda bajo el costo antes de guardar (RN-PRM-02)
    regente.get_by_role("button", name=re.compile("^Promo de temporada")).click()
    temporada = regente.get_by_role("dialog", name="Promo de temporada")
    temporada.get_by_label("Nombre").fill("Remate de temporada")
    temporada.get_by_label("Descuento (%)").fill("95")
    temporada.get_by_label("Productos").select_option(label="Ibuprofeno 400 mg")
    temporada.get_by_role("button", name="Crear promoción").click()
    expect(temporada.get_by_role("alert")).to_contain_text("por debajo del costo")
    expect(temporada.get_by_role("alert")).to_contain_text("Ibuprofeno 400 mg")
    shot(regente, "pr03-piso-de-precio")
    # La regente autoriza directamente (su rol lo permite) y queda marcada
    temporada.get_by_role("button", name="Guardar con autorización").click()
    expect(regente.get_by_text("Promoción creada: la caja la aplica desde ya.")).to_be_visible()
    remate = regente.get_by_role("row", name=re.compile("Remate de temporada"))
    expect(remate).to_contain_text("Autorizada bajo el costo")
    # Terminar: no se borra, queda en la lista
    remate.get_by_role("button", name="Terminar Remate de temporada").click()
    terminar_dlg = regente.get_by_role("dialog", name="Terminar promoción")
    terminar_dlg.get_by_label("Motivo (opcional)").fill("Se creó por error")
    terminar_dlg.get_by_role("button", name="Terminar promoción").click()
    expect(regente.get_by_text("Promoción terminada.", exact=True)).to_be_visible()
    expect(regente.get_by_role("row", name=re.compile("Remate de temporada"))).to_contain_text("Terminada")
    assert consulta("SELECT estado, bajo_costo_autorizado FROM promocion WHERE nombre = 'Remate de temporada'") == [["terminada", "True"]]
    shot(regente, "pr04-promociones")

    regente.goto(f"{APP}/lotes")
    panel = regente.get_by_role("complementary", name="Liquidación automática")
    expect(panel).to_contain_text("$4.830")

    b.close()
terminar()
