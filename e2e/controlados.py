"""Recorrido de controlados (fase 4, bloque 1; 11-10, boceto 20): la cajera vende una caja de clonazepam con su fórmula (médico nuevo,
recetario y foto) y la regente la ve en Controlados con el paciente y el registro enmascarados; la busca por el documento del
paciente, abre la fórmula completa y su foto (consultas que quedan auditadas como sensibles) y exporta el PDF. En Médicos
prescriptores agrega un médico, inactiva otro y lo encuentra entre los inactivos. La cajera no tiene el módulo."""
import re
import tempfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, emparejar_caja, entrar_a_caja, ingresar, APP

CODIGOS = {f"{n}|{p}": c for n, p, c in consulta(
    "SELECT pr.nombre, pe.nombre, c.codigo FROM codigo_barras c JOIN presentacion pe ON pe.id = c.presentacion_id "
    "JOIN producto pr ON pr.id = pe.producto_id JOIN empresa e ON e.id = pr.empresa_id WHERE e.nit = '900123456'")}
FOTO = Path(tempfile.gettempdir()) / "formula_7731.jpg"
Image.new("RGB", (800, 600), (235, 240, 236)).save(FOTO, "JPEG")
# Si otro recorrido ya vendió clonazepam, que alcance para una caja más
ejecutar("UPDATE existencia SET unidades = unidades + 60 FROM lote WHERE lote.id = existencia.lote_id AND lote.numero = 'CZ118'")
HOY = consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date")[0][0]

with sync_playwright() as p:
    b = abrir_navegador(p)

    # ---------- La cajera vende el controlado con su fórmula ----------
    caja = contexto(b)
    caja.on("pageerror", lambda e: print("PAGEERROR", e))
    emparejar_caja(caja)
    entrar_a_caja(caja)
    caja.keyboard.type(CODIGOS["Clonazepam 2 mg|Caja x30"], delay=4)
    caja.keyboard.press("Enter")
    caja.keyboard.press("F8")
    formula = caja.get_by_role("dialog", name="Fórmula médica y controlados")
    formula.get_by_label("Documento *").fill("79.555.123")
    formula.get_by_label("Nombre completo *").fill("Carlos Ruiz Mora")
    formula.get_by_role("button", name="+ Nuevo médico").click()
    formula.get_by_label("Nombre del médico *").fill("Paula Mejía Soto")
    formula.get_by_label("Registro profesional *").fill("RM-55001")
    formula.get_by_label("Especialidad").fill("Psiquiatría")
    formula.get_by_label("Número de fórmula").fill("7731")
    formula.get_by_label("Fecha de expedición *").fill(HOY)
    formula.get_by_label("Cantidad formulada *").fill("30")
    formula.get_by_label("Recetario oficial N.º *").fill("RO-7731")
    formula.get_by_label("Archivo de la fórmula").set_input_files(str(FOTO))
    expect(formula).to_contain_text("formula_7731.jpg")
    formula.get_by_role("button", name="Guardar y continuar al cobro").click()
    cobro = caja.get_by_role("dialog", name="Cobrar")
    expect(cobro).to_be_visible()
    caja.keyboard.press("F9")
    cobro.get_by_role("radio", name="Ninguno").click()
    cobro.get_by_role("button", name="Finalizar venta").click()
    expect(caja.get_by_text(re.compile("Venta registrada"))).to_be_visible()
    # La cajera no tiene el módulo de controlados
    caja.goto(f"{APP}/controlados")
    expect(caja.get_by_role("heading", name="Medicamentos controlados")).to_have_count(0)

    # ---------- La regente revisa la dispensación ----------
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Controlados").click()
    expect(page.get_by_role("heading", name="Medicamentos controlados")).to_be_visible()
    expect(page.get_by_role("note")).to_contain_text("norma vigente de medicamentos de control especial")
    tabla = page.get_by_role("region", name="Dispensaciones")
    fila = tabla.get_by_role("row").filter(has_text="Clonazepam 2 mg").filter(has_text="Paula Mejía Soto")
    expect(fila).to_contain_text("CC ****5123")
    expect(fila).to_contain_text("Lote CZ118")
    expect(fila).to_contain_text("30 unidades")
    expect(fila).to_contain_text("Reg. ****001")
    expect(fila).to_contain_text("Foto adjunta")
    expect(fila).not_to_contain_text("Carlos")
    expect(page.get_by_text("Médicos en el directorio")).to_be_visible()
    shot(page, "ct01-dispensaciones")

    # Buscar por el documento del paciente (se guarda como huella, no en claro), con o sin puntos
    page.get_by_label("Buscar dispensación").fill("79555123")
    expect(tabla.get_by_role("row")).to_have_count(2)  # encabezado + la dispensación
    page.get_by_label("Buscar dispensación").fill("79.555.123")
    expect(tabla.get_by_role("row")).to_have_count(2)

    # La fórmula completa y su foto: dato sensible, queda en la auditoría
    tabla.get_by_role("button", name=re.compile("Ver fórmula 7731")).click()
    detalle = page.get_by_role("dialog", name="Fórmula médica")
    expect(detalle).to_contain_text("Carlos Ruiz Mora")
    expect(detalle).to_contain_text("CC 79555123")
    expect(detalle).to_contain_text("RO-7731")
    detalle.get_by_role("button", name="Ver foto").click()
    expect(detalle.get_by_role("img", name="Foto de la fórmula")).to_be_visible()
    shot(page, "ct02-formula")
    detalle.get_by_role("button", name="Cerrar", exact=True).last.click()
    acciones = [x[0] for x in consulta("SELECT accion FROM auditoria WHERE sensible AND accion IN ('formula.consultar', 'formula.ver_foto') "
                                       "AND creado_en > now() - interval '5 minutes'")]
    assert sorted(set(acciones)) == ["formula.consultar", "formula.ver_foto"], acciones

    # Exportar en PDF
    page.get_by_role("button", name="Exportar").click()
    exportar = page.get_by_role("dialog", name="Exportar dispensaciones")
    exportar.get_by_role("radio", name="PDF").click()
    with page.expect_download() as descarga:
        exportar.get_by_role("button", name="Exportar").click()
    assert descarga.value.suggested_filename.endswith(".pdf"), descarga.value.suggested_filename
    expect(exportar).to_be_hidden()

    # ---------- Médicos prescriptores ----------
    page.get_by_role("tab", name="Médicos prescriptores").click()
    medicos = page.get_by_role("region", name="Médicos prescriptores")
    expect(medicos.get_by_role("row").filter(has_text="Paula Mejía Soto")).to_contain_text("RM-55001")
    page.get_by_role("button", name="+ Agregar médico").click()
    nuevo = page.get_by_role("dialog", name="Agregar médico")
    nuevo.get_by_label("Nombre completo").fill("Sergio Duarte León")
    nuevo.get_by_label("Registro profesional").fill("RM-55002")
    nuevo.get_by_label("Especialidad").fill("Neurología")
    nuevo.get_by_role("button", name="Guardar").click()
    expect(medicos.get_by_role("row").filter(has_text="Sergio Duarte León")).to_be_visible()
    # El mismo registro no se repite
    page.get_by_role("button", name="+ Agregar médico").click()
    nuevo.get_by_label("Nombre completo").fill("Otro Médico")
    nuevo.get_by_label("Registro profesional").fill("rm-55002")
    nuevo.get_by_role("button", name="Guardar").click()
    expect(page.get_by_text(re.compile("El registro RM-55002 ya es de Sergio Duarte León"))).to_be_visible()
    nuevo.get_by_role("button", name="Cancelar").click()
    # Inactivar: deja de aparecer en la caja; sigue en la lista de inactivos
    medicos.get_by_role("button", name="Editar Sergio Duarte León").click()
    editar = page.get_by_role("dialog", name="Editar médico")
    editar.get_by_label("Activo").uncheck()
    expect(editar).to_contain_text("deja de aparecer en la caja")
    editar.get_by_role("button", name="Guardar").click()
    expect(medicos.get_by_role("row").filter(has_text="Sergio Duarte León")).to_have_count(0)
    page.get_by_role("button", name="Inactivos").click()
    expect(medicos.get_by_role("row").filter(has_text="Sergio Duarte León")).to_contain_text("Inactivo")
    page.get_by_role("button", name="Todos").click()
    expect(medicos.get_by_role("row").filter(has_text="Paula Mejía Soto")).to_be_visible()
    expect(medicos.get_by_role("row").filter(has_text="Andrés Mejía Ruiz")).to_be_visible()  # del directorio de ejemplo
    shot(page, "ct03-medicos")

    # En el celular la página también funciona
    movil = contexto(b, ancho=390, alto=844)
    ingresar(movil, "regente@lasalud.demo")
    movil.goto(f"{APP}/controlados")
    expect(movil.get_by_role("heading", name="Medicamentos controlados")).to_be_visible()
    shot(movil, "ct04-celular")

    terminar(esperados=("409",))  # el registro repetido del médico
