"""Recorrido de clientes (fase 3, bloque 3; boceto 11): la administradora ve la lista con documento y teléfono enmascarados,
filtra los de convenio, revisa la ficha con autorizaciones fechadas, abre el historial de fórmulas (dato sensible: queda en la
auditoría), crea un cliente con tipo «Adulto mayor» y cupo de crédito, e importa clientes desde un CSV con reporte de errores."""
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ingresar, APP

CSV = Path(__file__).resolve().parent / "capturas" / "clientes-importar.csv"

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "admin@lasalud.demo")
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Clientes").click()
    expect(page.get_by_role("heading", name="Clientes", exact=True)).to_be_visible()
    maria = page.get_by_role("row", name=re.compile("María Rodríguez Pérez"))
    # En la tabla el documento y el teléfono van enmascarados
    expect(maria).to_contain_text("52•••904")
    expect(maria).to_contain_text("310•••1190")
    expect(maria).to_contain_text("Adulto mayor")
    maria.click()
    panel = page.get_by_role("complementary")
    expect(panel.get_by_role("heading", name="María Rodríguez Pérez")).to_be_visible()
    expect(panel).to_contain_text("52381904")
    expect(panel).to_contain_text("Autorizaciones (Ley 1581)")
    shot(page, "cl01-clientes")

    # Filtro de convenio: el hogar geriátrico
    page.get_by_role("button", name="Convenio empresas").click()
    expect(page.get_by_role("row", name=re.compile("Hogar Geriátrico"))).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("María Rodríguez"))).to_have_count(0)
    page.get_by_role("button", name="Todos", exact=True).click()

    # Historial de fórmulas: dato sensible; la consulta queda en la auditoría
    page.get_by_role("row", name=re.compile("María Rodríguez Pérez")).click()
    panel.get_by_role("button", name=re.compile("Ver historial de fórmulas")).click()
    formulas = page.get_by_role("dialog", name=re.compile("Historial de fórmulas"))
    expect(formulas).to_contain_text("queda registrada en la auditoría")
    page.keyboard.press("Escape")
    assert consulta("SELECT count(*) FROM auditoria WHERE accion = 'cliente.formulas.consultar'")[0][0] == "1"

    # Nuevo cliente con tipo y cupo
    page.get_by_role("button", name="+ Nuevo cliente").click()
    dialogo = page.get_by_role("dialog", name="Nuevo cliente")
    dialogo.get_by_label("Documento", exact=True).fill("1020304050")
    dialogo.get_by_label("Nombre o razón social").fill("Camilo Restrepo")
    dialogo.get_by_label("Teléfono", exact=True).fill("3013390000")
    dialogo.get_by_label("Tipo de cliente · lista de precios").select_option(label="Adulto mayor")
    dialogo.get_by_label("Cupo de crédito").fill("200000")
    dialogo.get_by_label("Promociones y ofertas").check()
    dialogo.get_by_role("button", name="Guardar cliente").click()
    expect(dialogo).to_be_hidden()
    expect(panel.get_by_role("heading", name="Camilo Restrepo")).to_be_visible()
    camilo = consulta("SELECT c.cupo_credito, l.nombre FROM cliente c JOIN lista_precios l ON l.id = c.lista_precios_id WHERE c.documento = '1020304050'")
    assert camilo == [["200000", "Adulto mayor"]], camilo
    assert consulta("SELECT count(*) FROM autorizacion_datos a JOIN cliente c ON c.id = a.cliente_id "
                    "WHERE c.documento = '1020304050' AND a.otorgada")[0][0] == "2"

    # Importar desde CSV: una fila buena y una con errores
    CSV.parent.mkdir(exist_ok=True)
    CSV.write_text("Tipo de documento;Documento;Nombre;Teléfono;Correo;Tipo de cliente;Cupo de crédito\n"
                   "CC;1098765432;Luz Dary Cano;3150092000;luz@correo.co;Adulto mayor;0\n"
                   "CC;1098765433;;3150092001;no-es-correo;Inventado;\n", encoding="utf-8")
    page.get_by_role("button", name="Importar", exact=True).click()
    importar = page.get_by_role("dialog", name="Importar clientes desde Excel")
    importar.get_by_label("Archivo de clientes").set_input_files(str(CSV))
    expect(importar.get_by_text("1 correctas")).to_be_visible()
    expect(importar.get_by_text("1 con error")).to_be_visible()
    errores = importar.get_by_role("table", name="Errores del archivo")
    expect(errores).to_contain_text("Nombre")
    expect(errores).to_contain_text("Tipo de cliente")
    shot(page, "cl02-importar")
    importar.get_by_role("button", name="Importar 1 cliente").click()
    expect(importar).to_contain_text("1 cliente importado")
    importar.get_by_role("button", name="Listo").click()
    assert consulta("SELECT count(*) FROM cliente WHERE documento IN ('1098765432', '1098765433')")[0][0] == "1"
    page.get_by_label("Buscar clientes").fill("Luz Dary")
    expect(page.get_by_role("row", name=re.compile("Luz Dary Cano"))).to_be_visible()

    b.close()
terminar()
