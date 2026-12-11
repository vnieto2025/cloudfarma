"""Recorrido de créditos (fase 3, bloque 3; boceto 12): el cajero le vende a crédito a María en 2 cuotas quincenales; con el cupo
agotado la segunda venta a crédito pide al supervisor; recibe un abono en efectivo desde la caja (entra al turno); en el módulo
Créditos ve el plan de pagos, el recordatorio por WhatsApp y anula el abono con motivo y supervisor (el abono no se borra);
el comprobante público del abono se abre por su enlace."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, APP

CODIGO = consulta("SELECT c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id JOIN producto pr ON pr.id = pe.producto_id "
                  "JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456' AND pr.nombre = 'Ibuprofeno 400 mg' AND pe.nombre = 'Caja x50'")[0][0]
MARIA = "52381904"


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=4)
    page.keyboard.press("Enter")


def asignar_maria(page):
    page.keyboard.press("F4")
    cliente = page.get_by_role("dialog", name="Cliente")
    cliente.get_by_label("Cédula o NIT").fill(MARIA)
    page.keyboard.press("Enter")
    expect(cliente.get_by_role("region", name="Ficha del cliente")).to_contain_text("María Rodríguez Pérez")
    page.keyboard.press("Enter")
    expect(cliente).to_be_hidden()


def supervisor(page, motivo):
    dialogo = page.get_by_role("dialog", name="Autorización del supervisor")
    dialogo.get_by_label("Motivo").fill(motivo)
    dialogo.get_by_label("Correo del supervisor").fill("regente@lasalud.demo")
    dialogo.get_by_label("Clave del supervisor").fill("farmacia2026")
    dialogo.get_by_role("button", name="Autorizar").click()
    expect(dialogo).to_be_hidden()


def cobrar_a_credito(page, plan, cuotas=None):
    page.keyboard.press("F8")
    cobro = page.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    expect(cobro).to_contain_text("Crédito: cupo")
    cobro.get_by_role("button", name="Crédito a cliente").click()
    cobro.get_by_role("radio", name=plan).click()
    if cuotas:
        cobro.get_by_label("Cuotas").fill(str(cuotas))
    return cobro


with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(page)
    entrar_a_caja(page)

    # Venta a crédito en 2 cuotas quincenales, dentro del cupo
    escanear(page, CODIGO)
    asignar_maria(page)
    cobro = cobrar_a_credito(page, "En cuotas", 2)
    expect(cobro).to_contain_text("disponible $300.000")
    cobro.get_by_role("button", name="Agregar pago").click()
    expect(cobro.locator("[data-prueba=falta]")).to_have_text("$0")
    cobro.get_by_role("radio", name="Ninguno").click()
    shot(page, "cr01-cobro-credito")
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(cobro).to_be_hidden()
    expect(page.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    credito = consulta("SELECT total, cuotas, periodicidad, autorizacion_id IS NULL FROM credito ORDER BY creado_en")
    assert credito == [["11500", "2", "quincenal", "True"]], credito
    # El crédito no es dinero: no entra al turno
    assert consulta("SELECT count(*) FROM movimiento_caja m JOIN metodo_pago mp ON mp.id = m.metodo_pago_id WHERE mp.tipo = 'credito'")[0][0] == "0"

    # Con el cupo agotado la venta a crédito pide al supervisor
    ejecutar(f"UPDATE cliente SET cupo_credito = 15000 WHERE documento = '{MARIA}'")
    escanear(page, CODIGO)
    asignar_maria(page)
    cobro = cobrar_a_credito(page, "Abonos libres")
    expect(cobro.get_by_text(re.compile("Supera el cupo disponible"))).to_be_visible()
    cobro.get_by_role("button", name="Agregar pago").click()
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    supervisor(page, "Cliente de confianza")
    expect(cobro).to_be_hidden()
    assert consulta("SELECT plan, autorizacion_id IS NOT NULL FROM credito ORDER BY creado_en DESC LIMIT 1") == [["libre", "True"]]

    # Abono en efectivo desde la caja: entra al turno abierto
    asignar_maria(page)
    page.get_by_role("button", name="Abono a crédito").click()
    abono = page.get_by_role("dialog", name="Registrar abono")
    abono.get_by_label("Valor del abono").fill("5000")
    abono.get_by_role("button", name="Registrar abono").click()
    hecho = page.get_by_role("dialog", name="Abono registrado")
    expect(hecho).to_contain_text("$6.500")
    shot(page, "cr02-abono-caja")
    hecho.get_by_role("button", name="Listo").click()
    assert consulta("SELECT valor FROM movimiento_caja WHERE tipo = 'abono'") == [["5000"]]

    # Módulo Créditos: plan de pagos, abonos y recordatorio
    page.goto(f"{APP}/creditos")
    expect(page.get_by_role("heading", name="Créditos a clientes")).to_be_visible()
    expect(page.get_by_text("Cartera total")).to_be_visible()
    page.get_by_role("row", name=re.compile("2 cuotas")).click()
    panel = page.get_by_role("complementary")
    expect(panel).to_contain_text("Plan de pagos")
    expect(panel.get_by_role("list", name="Cuotas").get_by_role("listitem")).to_have_count(2)
    expect(panel.get_by_role("list", name="Abonos")).to_contain_text("$5.000")
    expect(panel.get_by_role("link", name="Recordatorio por WhatsApp")).to_have_attribute("href", re.compile(r"^https://wa\.me/573104821190\?text="))
    shot(page, "cr03-creditos")

    # Anular el abono: con motivo y supervisor; no se borra y el dinero sale del turno abierto
    panel.get_by_role("button", name="Anular").click()
    anular = page.get_by_role("dialog", name="Anular abono")
    anular.get_by_label("Motivo").fill("Se digitó en el crédito equivocado")
    anular.get_by_role("button", name="Anular abono").click()
    supervisor(page, "Abono mal registrado")
    expect(panel.get_by_text(re.compile("Anulado: Se digitó"))).to_be_visible()
    assert consulta("SELECT count(*) FROM abono")[0][0] == "1"
    assert consulta("SELECT count(*) FROM abono_anulacion")[0][0] == "1"
    assert consulta("SELECT valor FROM movimiento_caja WHERE tipo = 'abono' ORDER BY creado_en") == [["5000"], ["-5000"]]

    # Comprobante público del abono
    token = consulta("SELECT token_publico FROM abono")[0][0]
    page.goto(f"{APP}/a/{token}")
    expect(page.get_by_text("Comprobante de abono")).to_be_visible()
    expect(page.get_by_text("Abono anulado")).to_be_visible()
    expect(page.get_by_text("María Rodríguez Pérez")).to_be_visible()

    b.close()
terminar()
