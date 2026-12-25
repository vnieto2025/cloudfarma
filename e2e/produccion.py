"""
Preparación para producción (F4-01 bloque 7): llave de acceso (entrar, supervisor, perderla), terminal con la huella del equipo,
diagnóstico, página de estado y consola de soporte con el rescate del segundo factor.
"""
import os
import re
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import (APP, CLAVE, SECRETOS, abrir_navegador, contexto, consulta, enlace, esperar_paso_nuevo, ingresar, revisar_accesibilidad,
                   shot, terminar, totp, ultimo_correo)

ADMIN = "admin@lasalud.demo"
BACKEND = Path(__file__).resolve().parent.parent / "backend"
PYTHON = BACKEND / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def poner_llave(page):
    """ Autenticador virtual del navegador: se comporta como Windows Hello """
    cdp = page.context.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    return cdp, cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
        "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True,
        "automaticPresenceSimulation": True}})["authenticatorId"]


def salir(page):
    page.goto(f"{APP}/cuenta")
    page.get_by_role("button", name="Salir", exact=True).click()
    expect(page.get_by_role("heading", name="Ingresa a tu droguería")).to_be_visible()


def clave(page, correo):
    page.goto(f"{APP}/ingresar")
    page.get_by_label("Correo").fill(correo)
    page.get_by_label("Clave").fill(CLAVE)
    page.get_by_role("button", name="Ingresar").click()


def escanear(page, codigo):
    page.keyboard.type(codigo, delay=2)
    page.keyboard.press("Enter")


with sync_playwright() as p:
    browser = abrir_navegador(p)
    page = contexto(browser)
    cdp, equipo = poner_llave(page)

    # ---------- Llave de acceso ----------
    ingresar(page, ADMIN)
    menu = page.get_by_role("navigation", name="Menú principal")
    page.goto(f"{APP}/cuenta")
    page.get_by_role("button", name="Agregar llave").click()
    page.get_by_label("Nombre de la llave").fill("Portátil de Paula")
    page.get_by_label("Tu clave", exact=True).fill(CLAVE)
    page.get_by_role("button", name="Registrar llave").click()
    expect(page.get_by_text("Portátil de Paula")).to_be_visible()
    revisar_accesibilidad(page, "mi cuenta con llave")
    shot(page, "produccion-llaves")
    salir(page)
    clave(page, ADMIN)
    revisar_accesibilidad(page, "segundo paso con llave")
    page.get_by_role("button", name="Usar mi llave de acceso").click()
    expect(menu).to_be_visible()

    # ---------- Terminal con la huella del equipo ----------
    page.goto(f"{APP}/configuracion/terminales")
    page.get_by_role("button", name="+ Nueva terminal").click()
    page.get_by_role("dialog").get_by_label("Nombre").fill("PC con huella")
    page.get_by_role("dialog").get_by_label("Caja").select_option(label="Sede Centro · Caja 1")
    page.get_by_role("dialog").get_by_role("button", name="Crear y generar código").click()
    codigo = page.locator(".codigo-grande").inner_text()
    page.get_by_role("button", name="Listo").click()
    page.get_by_label("Código de emparejamiento").fill(codigo)
    page.get_by_label("Pedir la huella").check()
    page.get_by_role("button", name="Emparejar este equipo").click()
    expect(page.get_by_text("Tu sesión está verificada en esta terminal.")).to_be_visible()
    expect(page.get_by_text("Computador · llave de acceso")).to_be_visible()

    # ---------- Diagnóstico ----------
    page.get_by_role("link", name="Diagnóstico").click()
    page.get_by_label("Escanea aquí").focus()
    escanear(page, "7701234567890")
    expect(page.get_by_text("Lector listo")).to_be_visible()
    expect(page.get_by_text("7701234567890")).to_be_visible()
    page.get_by_label("Escanea aquí").press_sequentially("77012", delay=120)
    page.keyboard.press("Enter")
    expect(page.get_by_text("Revisar el lector")).to_be_visible()
    page.get_by_role("button", name="Imprimir prueba").click()
    expect(page.get_by_text("Revisa en el papel:")).to_be_visible()
    assert "PRUEBA DE IMPRESIÓN" in page.locator("#tiquete-impresion").get_attribute("srcdoc")
    page.get_by_role("button", name="Medir conexión").click()
    expect(page.get_by_text(re.compile(r"^\D*\d+ ms$"))).to_be_visible()
    revisar_accesibilidad(page, "diagnóstico")
    shot(page, "produccion-diagnostico")
    salir(page)

    # ---------- El cajero: la terminal pide la huella y, si se cancela, se puede repetir desde la caja ----------
    cdp.send("WebAuthn.setUserVerified", {"authenticatorId": equipo, "isUserVerified": False})
    clave(page, "cajero@lasalud.demo")
    verificar = page.get_by_role("button", name="Verificar este equipo")
    expect(verificar).to_be_visible(timeout=20000)
    cdp.send("WebAuthn.setUserVerified", {"authenticatorId": equipo, "isUserVerified": True})
    verificar.click()
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()
    page.get_by_role("button", name="Abrir turno").click()
    page.get_by_role("dialog", name="Abrir turno").get_by_role("button", name="Abrir turno").click()
    expect(page.get_by_text("Turno de ")).to_be_visible()

    # Supervisor con su llave: abrir el cajón
    page.get_by_role("button", name="Abrir cajón").click()
    cajon = page.get_by_role("dialog", name="Abrir cajón")
    cajon.get_by_label("Motivo").fill("Cambio de billetes")
    cajon.get_by_role("button", name="Abrir cajón").click()
    ventana = page.get_by_role("dialog", name="Autorización del supervisor")
    ventana.get_by_label("Motivo").fill("Cambio de billetes")
    ventana.get_by_label("Correo del supervisor").fill(ADMIN)
    shot(page, "produccion-supervisor")
    ventana.get_by_role("button", name="Usar la llave de acceso del supervisor").click()
    expect(ventana).to_be_hidden()
    expect(page.get_by_text("Apertura del cajón registrada.")).to_be_visible()
    assert consulta("SELECT count(*) FROM autorizacion_supervisor")[0][0] == "1"

    # ---------- Perdió la llave: entra con el código ----------
    otra = contexto(browser)
    clave(otra, ADMIN)
    esperar_paso_nuevo()
    otra.get_by_label("Código de 6 dígitos").fill(totp(SECRETOS[ADMIN]))
    otra.get_by_role("button", name="Entrar", exact=True).click()
    expect(otra.get_by_role("navigation", name="Menú principal")).to_be_visible()
    otra.goto(f"{APP}/cuenta")
    otra.get_by_role("button", name="Quitar Portátil de Paula").click()
    otra.get_by_label("Tu clave para quitar").fill(CLAVE)
    otra.get_by_role("button", name="Quitar llave").click()
    expect(otra.get_by_text("Portátil de Paula")).to_have_count(0)

    # ---------- Estado del servicio ----------
    fuera = contexto(browser)
    fuera.goto(f"{APP}/estado")
    expect(fuera.get_by_role("heading", name="Todo funciona")).to_be_visible()
    revisar_accesibilidad(fuera, "estado")
    shot(fuera, "produccion-estado")
    fuera.route("**/api/estado", lambda r: r.abort())
    fuera.get_by_role("button", name="Revisar de nuevo").click()
    expect(fuera.get_by_role("heading", name="No hay conexión con CloudFarma")).to_be_visible()

    # ---------- Consola de soporte ----------
    salida = subprocess.run([str(PYTHON), "soporte.py", "crear", "--correo", "ana@soporte.co", "--nombre", "Ana Soporte"], cwd=BACKEND,
                            env={**os.environ, "SOPORTE_CLAVE": "una frase de soporte"}, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    secreto = re.search(r"Clave manual: (\w+)", salida).group(1)
    fuera.goto(f"{APP}/soporte")
    revisar_accesibilidad(fuera, "ingreso a la consola")
    fuera.get_by_label("Correo").fill("ana@soporte.co")
    fuera.get_by_label("Clave").fill("una frase de soporte")
    fuera.get_by_label("Código de 6 dígitos").fill(totp(secreto))
    fuera.get_by_role("button", name="Ingresar").click()
    expect(fuera.get_by_text("Droguería San Jorge")).to_be_visible()
    revisar_accesibilidad(fuera, "consola")
    shot(fuera, "produccion-consola")
    fuera.get_by_role("button", name="Salud", exact=True).click()
    expect(fuera.get_by_text("Al día")).to_be_visible()
    fuera.get_by_role("button", name="Errores", exact=True).click()
    expect(fuera.get_by_text("No hay errores sin resolver.")).to_be_visible()
    fuera.get_by_role("button", name="Droguerías", exact=True).click()
    fuera.get_by_role("button", name="Rescatar 2FA en Droguería La Salud").click()
    ventana = fuera.get_by_role("dialog")
    ventana.get_by_label("Administrador").select_option(index=1)
    ventana.get_by_label("Motivo").fill("Perdió el celular")
    ventana.get_by_label("Cómo verificaste quién es").fill("Llamada al teléfono registrado y datos de la última compra")
    esperar_paso_nuevo()
    ventana.get_by_label("Tu código de 6 dígitos").fill(totp(secreto))
    shot(fuera, "produccion-rescate")
    ventana.get_by_role("button", name="Enviar enlace").click()
    expect(ventana).to_be_hidden()
    otra.goto(enlace(ultimo_correo(ADMIN)))
    expect(otra.get_by_role("heading", name="Quitar la verificación en dos pasos")).to_be_visible()
    revisar_accesibilidad(otra, "rescate")
    otra.get_by_label("Tu clave").fill(CLAVE)
    otra.get_by_role("button", name="Confirmar y quitar").click()
    expect(otra.get_by_role("heading", name="Verificación retirada")).to_be_visible()
    clave(otra, ADMIN)
    expect(otra.get_by_role("heading", name="Activa la verificación en dos pasos")).to_be_visible()
    browser.close()

terminar(esperados=("ERR_FAILED",))
