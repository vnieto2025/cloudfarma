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
BANDEJA = Path(__file__).resolve().parent.parent / "backend" / "correos_dev.jsonl"
CLAVE = "farmacia2026"
SECRETOS = {}
errores = []


def abrir_navegador(p):
    return p.chromium.launch(channel=os.getenv("E2E_NAVEGADOR", "msedge"))


def contexto(browser, ancho=1440, alto=900):
    page = browser.new_page(viewport={"width": ancho, "height": alto})
    page.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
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
    if page.get_by_text("No puedo escanear").is_visible():
        page.get_by_text("No puedo escanear").click()
        SECRETOS[correo] = page.locator(".manual code").inner_text()
    elif SECRETOS.get(correo) and getattr(segundo_paso, "ultimo", {}).get(correo) == int(time.time() // 30):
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
