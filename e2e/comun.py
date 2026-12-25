""" Utilidades de los recorridos de interfaz: direcciones, navegador, capturas, códigos TOTP y correos de desarrollo """
import base64
import hashlib
import hmac
import json
import os
import re
import struct
import time
from pathlib import Path
from playwright.sync_api import expect

APP = os.getenv("E2E_APP", "http://localhost:5180")
OUT = Path(__file__).resolve().parent / "capturas"
OUT.mkdir(exist_ok=True)
BANDEJA = Path(os.getenv("BANDEJA_DEV") or Path(__file__).resolve().parent.parent / "backend" / "correos_dev.jsonl")
CLAVE = "farmacia2026"
SECRETOS = {}
errores = []


def abrir_navegador(p):
    """ Edge por defecto; E2E_MOTOR=webkit corre el mismo recorrido en el motor de Safari (iPad) """
    if os.getenv("E2E_MOTOR") == "webkit":
        return p.webkit.launch()
    return p.chromium.launch(channel=os.getenv("E2E_NAVEGADOR", "msedge"))


def es_webkit():
    return os.getenv("E2E_MOTOR") == "webkit"


def revisar_accesibilidad(page, nombre, dentro=None, ignorar=()):
    """ Revisión automática con axe-core (WCAG 2.1 A y AA): falla con cualquier problema serio o crítico """
    import axe_playwright_python
    if not page.evaluate("Boolean(window.axe)"):
        # evaluate y no una etiqueta <script>: la política de contenido de producción la bloquearía
        page.evaluate((Path(axe_playwright_python.__file__).parent / "axe.min.js").read_text(encoding="utf-8") + ";0")
    resultado = page.evaluate("""([dentro, ignorar]) => axe.run({ include: [dentro || 'html'], exclude: [['#__vue-devtools-container__'], ['.panel-entry-btn'], ['vite-error-overlay']] }, {
        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
        rules: Object.fromEntries(ignorar.map((r) => [r, { enabled: false }])),
      }).then((r) => r.violations.filter((v) => ['serious', 'critical'].includes(v.impact))
        .map((v) => ({ id: v.id, impacto: v.impact, ayuda: v.help, nodos: v.nodes.slice(0, 6).map((n) => n.target.join(' ') + ' :: ' + n.failureSummary.replace(/\\s+/g, ' ').slice(0, 160)) })))""",
        [dentro, list(ignorar)])
    for v in resultado:
        print(f"AXE {nombre} · {v['id']} ({v['impacto']}): {v['ayuda']}")
        for n in v["nodos"]:
            print("   ", n)
    if os.getenv("E2E_AXE_REPORTE"):
        return resultado
    assert not resultado, f"axe encontró {len(resultado)} problemas serios en {nombre}"


def contexto(browser, ancho=1440, alto=900, tactil=False):
    """ Pestaña nueva con su propio contexto (cookies). tactil=True emula una pantalla táctil (tablet) """
    page = browser.new_context(viewport={"width": ancho, "height": alto}, has_touch=tactil).new_page()
    page.on("console", lambda m: errores.append(f"{m.text} [{m.location.get('url', '')}]") if m.type == "error" else None)
    return page


def shot(page, nombre):
    page.screenshot(path=str(OUT / f"{nombre}.png"), full_page=True)


def totp(secreto: str, desfase: int = 0) -> str:
    llave = base64.b32decode(secreto + "=" * (-len(secreto) % 8))
    paso = int(time.time() // 30) + desfase
    resumen = hmac.new(llave, struct.pack(">Q", paso), hashlib.sha1).digest()
    i = resumen[-1] & 0x0F
    return str((struct.unpack(">I", resumen[i:i + 4])[0] & 0x7FFFFFFF) % 1000000).zfill(6)


def esperar_paso_nuevo():
    """ Un código TOTP no sirve dos veces: espera a que empiece el siguiente medio minuto """
    time.sleep(30 - time.time() % 30 + 0.5)


def ultimo_correo(para: str) -> dict:
    for _ in range(20):
        if BANDEJA.exists():
            correos = [json.loads(l) for l in BANDEJA.read_text(encoding="utf-8").splitlines() if l.strip()]
            mios = [c for c in correos if c["para"] == para]
            if mios:
                return mios[-1]
        time.sleep(0.25)
    raise AssertionError(f"No llegó correo a {para}")


def enlace(correo: dict) -> str:
    return re.search(r"https?://\S+", correo["texto"]).group(0).replace("http://localhost:5173", APP)


def ingresar(page, correo, clave=CLAVE):
    """ Ingresa; si el rol exige 2FA lo configura la primera vez (guardando el secreto) o escribe el código """
    page.goto(f"{APP}/ingresar")
    page.get_by_label("Correo").fill(correo)
    page.get_by_label("Clave").fill(clave)
    page.get_by_role("button", name="Ingresar").click()
    paso = page.get_by_role("heading", name=re.compile("verificación en dos pasos", re.I))
    menu = page.get_by_role("navigation", name="Menú principal")
    # Quien vende entra directo a la caja (su primera pantalla del menú), que ocupa toda la pantalla y no tiene menú
    caja = page.get_by_role("contentinfo", name="Atajos de teclado")
    expect(paso.or_(menu).or_(caja)).to_be_visible()
    if paso.is_visible():
        segundo_paso(page, correo)
    expect(menu.or_(caja)).to_be_visible()


def segundo_paso(page, correo):
    # La primera vez (sin secreto guardado) la pantalla es la de configurar: se espera a que cargue el QR
    if not SECRETOS.get(correo):
        expect(page.get_by_text("No puedo escanear")).to_be_visible()
    if page.get_by_text("No puedo escanear").is_visible():
        page.get_by_text("No puedo escanear").click()
        SECRETOS[correo] = page.locator(".manual code").inner_text()
    elif SECRETOS.get(correo) and getattr(segundo_paso, "ultimo", {}).get(correo) == int(time.time() // 30):
        esperar_paso_nuevo()
    # Un código generado en los últimos segundos de su medio minuto puede vencer antes de llegar: se espera al siguiente
    if time.time() % 30 > 26:
        esperar_paso_nuevo()
    page.get_by_label("Código de 6 dígitos").fill(totp(SECRETOS[correo]))
    segundo_paso.ultimo = {**getattr(segundo_paso, "ultimo", {}), correo: int(time.time() // 30)}
    page.get_by_role("button", name=re.compile("^(Entrar|Activar y entrar)$")).click()


def terminar(esperados=()):
    inesperados = [e for e in errores if not any(x in e for x in ("401", "403", *esperados))]
    assert not inesperados, inesperados
    print("ok")


def digito_nit(nit: str) -> int:
    pesos = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    residuo = sum(int(d) * pesos[i] for i, d in enumerate(reversed(nit))) % 11
    return residuo if residuo < 2 else 11 - residuo


def consulta(sql: str) -> list:
    """ Lee la base de los recorridos con el Python del backend (códigos de barras, existencias): para verificar efectos """
    import subprocess
    raiz = Path(__file__).resolve().parent.parent / "backend"
    python = raiz / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    codigo = ("import json; from sqlalchemy import text; from Config.db import admin_engine\n"
              f"with admin_engine.connect() as c: print(json.dumps([[str(x) for x in r] for r in c.execute(text({sql!r})).all()]))")
    r = subprocess.run([str(python), "-c", codigo], cwd=raiz, capture_output=True, text=True, check=True,
                       env={**os.environ, "DB_NAME": os.getenv("DB_NAME_E2E", "cloudfarma_e2e")})
    return json.loads(r.stdout.strip().splitlines()[-1])


def ejecutar(sql: str):
    """ Cambia la base de los recorridos (p. ej. el modo de facturación) con el Python del backend """
    import subprocess
    raiz = Path(__file__).resolve().parent.parent / "backend"
    python = raiz / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    codigo = ("from sqlalchemy import text; from Config.db import admin_engine\n"
              f"with admin_engine.begin() as c: c.execute(text({sql!r}))")
    subprocess.run([str(python), "-c", codigo], cwd=raiz, capture_output=True, text=True, check=True,
                   env={**os.environ, "DB_NAME": os.getenv("DB_NAME_E2E", "cloudfarma_e2e")})


def emparejar_caja(page, nombre="Caja 1 · mostrador", tipo=None):
    """ La administradora deja este navegador emparejado como terminal de la Caja 1 y sale """
    import re as _re  # noqa: F401
    from playwright.sync_api import expect
    ingresar(page, "admin@lasalud.demo")
    page.goto(f"{APP}/configuracion/terminales")
    page.get_by_role("button", name="+ Nueva terminal").click()
    page.get_by_role("dialog").get_by_label("Nombre").fill(nombre)
    page.get_by_role("dialog").get_by_label("Caja").select_option(label="Sede Centro · Caja 1")
    if tipo:
        page.get_by_role("dialog").get_by_label("Tipo").select_option(label=tipo)
    page.get_by_role("dialog").get_by_role("button", name="Crear y generar código").click()
    codigo = page.get_by_role("dialog", name=f"Código para {nombre}").locator(".codigo-grande").inner_text()
    page.get_by_role("button", name="Listo").click()
    page.get_by_label("Código de emparejamiento").fill(codigo)
    page.get_by_role("button", name="Emparejar este equipo").click()
    expect(page.get_by_text("Este navegador está emparejado como")).to_be_visible()
    page.get_by_role("button", name="Salir", exact=True).click()


def entrar_a_caja(page, correo="cajero@lasalud.demo"):
    """ El cajero entra (cae directo en la caja) y abre su turno """
    import re as _re
    from playwright.sync_api import expect
    page.goto(f"{APP}/ingresar")
    page.get_by_label("Correo").fill(correo)
    page.get_by_label("Clave").fill(CLAVE)
    page.get_by_role("button", name="Ingresar").click()
    expect(page).to_have_url(_re.compile("/caja$"))
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()
    expect(page.get_by_text("Abra el turno para empezar a vender.")).to_be_visible()
    page.get_by_role("button", name="Abrir turno").click()
    page.get_by_role("dialog", name="Abrir turno").get_by_role("button", name="Abrir turno").click()
    expect(page.get_by_text("Turno de ")).to_be_visible()
