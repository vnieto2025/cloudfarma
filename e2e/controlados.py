"""Recorrido de controlados (fase 4, bloque 1; 11-10, boceto 20): la cajera vende una caja de clonazepam con su fórmula (médico nuevo,
recetario y foto) y la regente la ve en Controlados con el paciente y el registro enmascarados; la busca por el documento del
paciente, abre la fórmula completa y su foto (consultas que quedan auditadas como sensibles) y exporta el PDF. En Médicos
prescriptores agrega un médico, inactiva otro y lo encuentra entre los inactivos. La cajera no tiene el módulo.
Bloque 2: en el libro de movimientos ve la dispensación con su fórmula y cierra el mes anterior; en Saldos abre el conteo del
gabinete, cuenta dos unidades menos, el cierre le pide el motivo y el producto queda con la diferencia."""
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
# Si otro recorrido ya vendió clonazepam, que alcance para una caja más: el saldo viene del mes pasado (así el libro tiene un mes
# por cerrar)
MES_PASADO = consulta("SELECT (date_trunc('month', now() AT TIME ZONE 'America/Bogota') - interval '1 month')::date")[0][0]
ejecutar("UPDATE existencia SET unidades = unidades + 60 FROM lote WHERE lote.id = existencia.lote_id AND lote.numero = 'CZ118'")
ejecutar(f"""INSERT INTO movimiento_inventario (id, empresa_id, sede_id, producto_id, lote_id, ubicacion_id, tipo, unidades, documento_tipo,
                                               documento_id, motivo, usuario_id, ocurrido_en, creado_en)
             SELECT gen_random_uuid(), e.empresa_id, e.sede_id, e.producto_id, e.lote_id, e.ubicacion_id, 'carga_inicial', 60, 'ajuste',
                    gen_random_uuid(), 'Saldo del mes anterior', gen_random_uuid(), '{MES_PASADO} 09:00-05', '{MES_PASADO} 09:00-05'
             FROM existencia e JOIN lote l ON l.id = e.lote_id WHERE l.numero = 'CZ118' LIMIT 1""")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
ETIQUETA = f"{MESES[int(MES_PASADO[5:7]) - 1].capitalize()} {MES_PASADO[:4]}"
HOY = consulta("SELECT (now() AT TIME ZONE 'America/Bogota')::date")[0][0]


def sin_avisos(page):
    """ Los avisos se acumulan durante el recorrido: se cierran antes de cada captura """
    avisos = page.get_by_role("button", name="Cerrar aviso")
    while avisos.count():
        avisos.first.click()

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
    # Panel del libro del producto (boceto 20) y diferencias en conteo
    panel = page.get_by_role("complementary")
    expect(panel.get_by_role("heading", name="Libro · Clonazepam 2 mg")).to_be_visible()
    expect(panel).to_contain_text("Saldo en sistema")
    expect(panel).to_contain_text("Sin conteo")
    expect(page.get_by_text("Diferencias en conteo")).to_be_visible()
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
    sin_avisos(page)
    shot(page, "ct03-medicos")

    # ---------- Libro de movimientos (bloque 2) ----------
    page.get_by_role("tab", name="Libro de movimientos").click()
    libro = page.get_by_role("region", name="Libro de movimientos")
    page.get_by_label("Medicamento").select_option(label="Clonazepam 2 mg")
    articulo = libro.get_by_role("article", name="Libro de Clonazepam 2 mg")
    dispensacion = articulo.get_by_role("row").filter(has_text="Dispensación").filter(has_text="Fórmula N.º 7731")
    expect(dispensacion).to_contain_text("CC ****5123")
    expect(dispensacion).to_contain_text("Paula Mejía Soto")
    expect(articulo).not_to_contain_text("Carlos")
    sin_avisos(page)
    shot(page, "ct05-libro")
    # El mes pasado terminó: se cierra y sus saldos quedan firmados
    page.get_by_label("Periodo").select_option(label=f"{ETIQUETA} · por cerrar")
    expect(libro.get_by_role("status")).to_contain_text("terminó y está por cerrar")
    expect(articulo.get_by_role("row").filter(has_text="Saldo cargado")).to_contain_text("Saldo del mes anterior")
    libro.get_by_role("button", name=f"Cerrar {ETIQUETA.lower()}").click()
    cierre = page.get_by_role("dialog", name=f"Cerrar {ETIQUETA.lower()}")
    cierre.get_by_label("Nota (opcional)").fill("Revisado contra el gabinete")
    cierre.get_by_role("button", name="Cerrar periodo").click()
    expect(page.get_by_text(f"Libro de {ETIQUETA.lower()} cerrado")).to_be_visible()
    expect(libro.get_by_role("status")).to_contain_text(f"{ETIQUETA}: cerrado")
    expect(libro.get_by_role("status")).to_contain_text("Revisado contra el gabinete")
    sin_avisos(page)
    shot(page, "ct06-cierre")
    page.get_by_role("button", name="Exportar libro").click()
    exportar = page.get_by_role("dialog", name="Exportar libro")
    with page.expect_download() as descarga:
        exportar.get_by_role("button", name="Exportar").click()
    assert descarga.value.suggested_filename.endswith(".pdf"), descarga.value.suggested_filename

    # ---------- Saldos y conteo: la diferencia pide motivo ----------
    page.get_by_role("tab", name="Saldos por producto").click()
    saldos = page.get_by_role("region", name="Saldos por producto")
    expect(saldos.get_by_role("row").filter(has_text="Clonazepam 2 mg")).to_contain_text("Sin conteo")
    page.get_by_role("button", name="Contar Gabinete con llave").click()
    expect(page.get_by_role("heading", name="Conteo de Gabinete con llave")).to_be_visible()
    hay = int(consulta("SELECT sum(e.unidades) FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id "
                       "WHERE l.numero = 'CZ118' AND u.codigo = 'CEN-CTRL'")[0][0])
    cajas, sueltas = divmod(hay - 2, 30)
    page.get_by_label("Producto", exact=True).fill("Clonazepam")
    page.get_by_role("option", name=re.compile("Clonazepam 2 mg")).click()
    page.get_by_label("Cajas", exact=True).fill(str(cajas))
    page.get_by_label("Sueltas (unidad)").fill(str(sueltas))
    page.get_by_role("button", name="Registrar").click()
    expect(page.get_by_role("row", name=re.compile("CZ118"))).to_be_visible()
    page.get_by_role("button", name="Cerrar conteo").click()
    cerrar = page.get_by_role("dialog", name="Cerrar el conteo")
    cerrar.get_by_role("button", name="Cerrar y ajustar").click()
    expect(cerrar).to_contain_text("Hay diferencias en medicamentos con libro: ¿qué pasó?")
    cerrar.get_by_role("textbox").fill("Dos unidades rotas dentro del gabinete")
    cerrar.get_by_role("button", name="Cerrar y ajustar").click()
    resultado = page.get_by_role("dialog", name="Conteo cerrado")
    expect(resultado).to_contain_text("-2 u")
    resultado.get_by_role("button", name="Listo").click()
    page.goto(f"{APP}/controlados?t=saldos")
    fila = page.get_by_role("region", name="Saldos por producto").get_by_role("row").filter(has_text="Clonazepam 2 mg")
    expect(fila).to_contain_text("Diferencia")
    expect(fila).to_contain_text("Dos unidades rotas dentro del gabinete")
    sin_avisos(page)
    shot(page, "ct07-saldos")

    # En el celular la página también funciona
    movil = contexto(b, ancho=390, alto=844)
    ingresar(movil, "regente@lasalud.demo")
    movil.goto(f"{APP}/controlados")
    expect(movil.get_by_role("heading", name="Medicamentos controlados")).to_be_visible()
    shot(movil, "ct04-celular")

    terminar(esperados=("409",))  # el registro repetido del médico y el conteo sin motivo
