"""Recorrido de facturación electrónica (F2-00 §9, §6 y §13, bloque 5): la administradora configura el proveedor simulado,
carga las numeraciones y pasa a POS electrónico con su código 2FA; con el proveedor caído la venta sale igual y la caja
muestra la contingencia; al volver el proveedor se reenvía desde la bandeja y el comprobante público queda validado con CUFE."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import (APP, contexto, shot, abrir_navegador, terminar, consulta, emparejar_caja, entrar_a_caja, ingresar, totp,
                   esperar_paso_nuevo, SECRETOS)

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
HOY = consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date")[0][0]
EN_UN_ANIO = consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date + 365")[0][0]


def guardar_proveedor(admin, comportamiento):
    admin.get_by_label("Proveedor", exact=True).select_option("simulado")
    admin.get_by_label("Clave de la API").fill("clave-de-prueba-123")
    admin.get_by_label("Respuesta del simulado").select_option(comportamiento)
    admin.get_by_role("button", name="Guardar proveedor").click()
    expect(admin.get_by_text("Proveedor guardado. Ahora pruebe la conexión.")).to_be_visible()


def nueva_numeracion(admin, tipo, prefijo, hasta):
    admin.get_by_role("button", name="+ Nueva numeración").click()
    d = admin.get_by_role("dialog", name="Nueva numeración")
    d.get_by_label("Documento").select_option(tipo)
    d.get_by_label("Prefijo").fill(prefijo)
    d.get_by_label("Hasta", exact=True).fill(str(hasta))
    d.get_by_label("Número de resolución DIAN").fill("18764000000001")
    d.get_by_label("Fecha de la resolución").fill(HOY)
    d.get_by_label("Vigente hasta").fill(EN_UN_ANIO)
    d.get_by_role("button", name="Guardar numeración").click()
    expect(admin.get_by_text("Numeración guardada.")).to_be_visible()


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)

    # La administradora configura la facturación
    admin = contexto(b)
    admin.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(admin, "admin@lasalud.demo")
    admin.goto(f"{APP}/configuracion/facturacion")
    modos = admin.get_by_role("region", name="Modo de operación")
    expect(modos).to_contain_text("Configure el proveedor de facturación electrónica.")
    expect(modos.get_by_role("button", name="Cambiar a POS electrónico")).to_be_disabled()
    guardar_proveedor(admin, "validado")
    admin.get_by_role("button", name="Probar conexión").click()
    expect(admin.get_by_text("Conexión con el proveedor correcta.")).to_be_visible()
    nueva_numeracion(admin, "tiquete_pos", "POS", 5000)
    nueva_numeracion(admin, "factura", "FE", 1000)
    expect(modos.get_by_role("button", name="Cambiar a POS electrónico")).to_be_enabled()
    modos.get_by_role("button", name="Cambiar a POS electrónico").click()
    cambio = admin.get_by_role("dialog", name="Cambiar a POS electrónico")
    cambio.get_by_label("Motivo").fill("Empezamos a facturar electrónicamente")
    esperar_paso_nuevo()
    cambio.get_by_label("Código de verificación en dos pasos").fill(totp(SECRETOS["admin@lasalud.demo"]))
    cambio.get_by_role("button", name="Cambiar modo").click()
    expect(admin.get_by_text("Modo cambiado a POS electrónico.")).to_be_visible()
    expect(modos.locator(".modo.actual")).to_contain_text("POS electrónico")
    shot(admin, "f01-config-facturacion")
    # El proveedor se cae
    guardar_proveedor(admin, "caido")

    # El cajero vende igual: el tiquete sale y el documento queda en contingencia
    entrar_a_caja(page)
    expect(page.locator("[data-prueba=documento]")).to_have_text("Tiquete POS electrónico")
    page.keyboard.type(CODIGOS["Vitamina C 1 g x 12|Tubo x12"], delay=4)
    page.keyboard.press("Enter")
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    page.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(page.get_by_text(re.compile(r"Venta registrada · Tiquete POS electrónico POS-1"))).to_be_visible()
    token = consulta("SELECT token_publico FROM venta WHERE estado = 'finalizada' ORDER BY finalizada_en DESC LIMIT 1")[0][0]
    for _ in range(40):
        if consulta(f"SELECT d.estado FROM documento_venta d JOIN venta v ON v.id = d.venta_id WHERE v.token_publico = '{token}'")[0][0] == "contingencia":
            break
        page.wait_for_timeout(250)
    page.reload()
    expect(page.locator("[data-prueba=contingencia]")).to_contain_text("Contingencia · 1 doc.")
    shot(page, "f02-caja-contingencia")

    # Vuelve el proveedor: la administradora reenvía desde la bandeja
    admin.reload()
    expect(admin.get_by_role("alert").filter(has_text="sin transmitir")).to_contain_text("1 documento sin transmitir.")
    bandeja = admin.get_by_role("region", name="Documentos con problema")
    expect(bandeja).to_contain_text("Contingencia")
    guardar_proveedor(admin, "validado")
    bandeja.get_by_role("button", name="Reenviar").click()
    expect(admin.get_by_text("Documento validado.")).to_be_visible()
    expect(bandeja).to_contain_text("No hay documentos pendientes")
    estado, cufe = consulta(f"SELECT d.estado, d.cufe_cude FROM documento_venta d JOIN venta v ON v.id = d.venta_id WHERE v.token_publico = '{token}'")[0]
    assert estado == "validado" and len(cufe) == 96

    # El comprobante público (QR del tiquete) ya muestra la validación
    publico = contexto(b)
    publico.goto(f"{APP}/c/{token}")
    expect(publico.get_by_text("Validado por la DIAN")).to_be_visible()
    expect(publico.get_by_role("article", name="Comprobante")).to_contain_text(cufe)
    shot(publico, "f03-comprobante-publico")

    terminar()
