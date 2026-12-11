"""Recorrido de la factura electrónica y el pedido sugerido (fase 3, bloque 2; modulos/11-04, flujos 2 y 3): la regente importa el
XML de Distribuidora Andina; el ibuprofeno se reconoce por el código de barras y la loratadina, que el proveedor factura sin
código de barras, se relaciona a mano. Se completan el lote que no trae y la ubicación y se confirma la recepción. La misma factura ya no se puede
volver a importar. Después se abre el pedido sugerido, se cambia una cantidad y se exporta a Excel."""
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from comun import contexto, shot, abrir_navegador, terminar, consulta, ejecutar, ingresar, digito_nit

HOY = date.today()
EMPRESA_NIT = "900123456"
PROVEEDOR_NIT = "830512778"
UBIC = {n: i for n, i in consulta("SELECT u.nombre, u.id FROM ubicacion u JOIN empresa e ON e.id = u.empresa_id WHERE e.nit = '900123456'")}
GTIN_IBU = consulta("SELECT cb.codigo FROM codigo_barras cb JOIN presentacion pr ON pr.id = cb.presentacion_id JOIN producto p ON p.id = pr.producto_id "
                    "WHERE p.nombre = 'Ibuprofeno 400 mg' AND pr.nombre = 'Caja x50'")[0][0]
NUMERO = f"FEA{uuid.uuid4().hex[:5].upper()}"


def linea(i, descripcion, cantidad, costo, iva=0, gtin=None, codigo=None, lote=None, vence=None):
    valor = cantidad * costo
    codigos = (f'<cac:StandardItemIdentification><cbc:ID schemeID="010">{gtin}</cbc:ID></cac:StandardItemIdentification>' if gtin else "")
    codigos += f'<cac:SellersItemIdentification><cbc:ID>{codigo}</cbc:ID></cac:SellersItemIdentification>' if codigo else ""
    instancia = (f'<cac:ItemInstance><cac:LotIdentification><cbc:LotNumberID>{lote}</cbc:LotNumberID><cbc:ExpiryDate>{vence}</cbc:ExpiryDate>'
                 '</cac:LotIdentification></cac:ItemInstance>') if lote else ""
    return (f'<cac:InvoiceLine><cbc:ID>{i}</cbc:ID><cbc:InvoicedQuantity unitCode="94">{cantidad}</cbc:InvoicedQuantity>'
            f'<cbc:LineExtensionAmount currencyID="COP">{valor}.00</cbc:LineExtensionAmount>'
            f'<cac:TaxTotal><cac:TaxSubtotal><cac:TaxCategory><cbc:Percent>{iva}.00</cbc:Percent><cac:TaxScheme><cbc:ID>01</cbc:ID></cac:TaxScheme>'
            f'</cac:TaxCategory></cac:TaxSubtotal></cac:TaxTotal><cac:Item><cbc:Description>{descripcion}</cbc:Description>{codigos}{instancia}</cac:Item>'
            f'</cac:InvoiceLine>'), valor


def factura():
    l1, v1 = linea(1, "IBUPROFENO 400 MG TAB CJ X 50 GENFAR", 6, 9050, gtin=GTIN_IBU, codigo="AND-1001", lote="IBX77",
                   vence=HOY + timedelta(days=700))
    l2, v2 = linea(2, "LORATADINA 10MG X10 TAB MK", 12, 4100, codigo="AND-2044")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cac:Attachment><cac:ExternalReference><cbc:Description><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cbc:ID>{NUMERO}</cbc:ID><cbc:UUID schemeName="CUFE-SHA384">{uuid.uuid4().hex * 2}</cbc:UUID>
<cbc:IssueDate>{HOY}</cbc:IssueDate><cbc:DueDate>{HOY + timedelta(days=30)}</cbc:DueDate>
<cac:AccountingSupplierParty><cac:Party><cac:PartyTaxScheme><cbc:RegistrationName>DISTRIBUIDORA ANDINA S.A.S.</cbc:RegistrationName>
<cbc:CompanyID schemeID="{digito_nit(PROVEEDOR_NIT)}" schemeName="31">{PROVEEDOR_NIT}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingSupplierParty>
<cac:AccountingCustomerParty><cac:Party><cac:PartyTaxScheme><cbc:CompanyID schemeName="31">{EMPRESA_NIT}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingCustomerParty>
<cac:PaymentMeans><cbc:ID>2</cbc:ID></cac:PaymentMeans>
<cac:LegalMonetaryTotal><cbc:PayableAmount currencyID="COP">{v1 + v2}.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
{l1}{l2}
</Invoice>]]></cbc:Description></cac:ExternalReference></cac:Attachment></AttachedDocument>"""


carpeta = Path(tempfile.mkdtemp())
archivo = carpeta / f"ad{PROVEEDOR_NIT}{NUMERO}.xml"
archivo.write_text(factura(), encoding="utf-8")

with sync_playwright() as p:
    b = abrir_navegador(p)
    page = contexto(b)
    page.on("pageerror", lambda e: print("PAGEERROR", e))
    ingresar(page, "regente@lasalud.demo")
    page.get_by_role("navigation", name="Menú principal").get_by_role("link", name="Compras").click()
    expect(page.get_by_role("heading", name="Compras", exact=True)).to_be_visible()

    # Importar: el ibuprofeno llega reconocido con su lote; la loratadina queda por relacionar y bloquea la confirmación
    page.get_by_label("Archivo XML de la factura").set_input_files(str(archivo))
    expect(page.get_by_text("Factura importada desde el XML del proveedor")).to_be_visible()
    expect(page.get_by_role("heading", name=f"Compra en registro · Distribuidora Andina S.A.S. · factura {NUMERO}")).to_be_visible()
    expect(page.get_by_label("Cantidad de Ibuprofeno 400 mg")).to_have_value("6")
    expect(page.get_by_label("Lote de Ibuprofeno 400 mg")).to_have_value("IBX77")
    expect(page.get_by_text("En la factura: IBUPROFENO 400 MG TAB CJ X 50 GENFAR")).to_be_visible()
    seccion = page.get_by_role("region", name="Productos de la factura sin relacionar (1)")
    expect(seccion).to_contain_text("LORATADINA 10MG X10 TAB MK")
    expect(page.get_by_text("1 producto de la factura sin relacionar con el catálogo")).to_be_visible()
    expect(page.get_by_role("button", name="Confirmar recepción")).to_be_disabled()
    expect(page.get_by_label("Forma de pago")).to_have_value("credito")
    shot(page, "f3-xml-importado")

    seccion.get_by_role("button", name="Relacionar LORATADINA 10MG X10 TAB MK").click()
    buscador = seccion.get_by_label("¿Cuál producto del catálogo es?")
    buscador.fill("Loratadina")
    page.get_by_role("option", name="Loratadina 10 mg").first.click()
    expect(seccion.get_by_label("Loratadina 10 mg · llega en")).to_be_visible()
    seccion.get_by_role("button", name="Relacionar", exact=True).click()
    expect(page.get_by_text("Producto relacionado")).to_be_visible()
    expect(page.get_by_role("region", name="Productos de la factura sin relacionar (1)")).to_have_count(0)
    expect(page.get_by_label("Cantidad de Loratadina 10 mg")).to_have_value("12")

    # Lo que la factura no trae: la ubicación, y el lote de la loratadina (este proveedor no lo manda en el XML)
    expect(page.get_by_text("1 producto sin lote ni vencimiento")).to_be_visible()
    page.get_by_label("Lote de Loratadina 10 mg").fill("LR904")
    page.get_by_label("Vencimiento de Loratadina 10 mg").fill(str(HOY + timedelta(days=500)))
    page.get_by_label("Ubicación de Ibuprofeno 400 mg").select_option(UBIC["Bodega"])
    page.get_by_label("Ubicación de Loratadina 10 mg").select_option(UBIC["Vitrina A · nivel 2"])
    expect(page.get_by_text("Guardado", exact=True)).to_be_visible()
    confirmar = page.get_by_role("button", name="Confirmar recepción")
    expect(confirmar).to_be_enabled()
    shot(page, "f3-xml-relacionado")
    confirmar.click()
    expect(page.get_by_text("Recepción confirmada")).to_be_visible()
    assert consulta(f"SELECT origen FROM compra WHERE factura_numero = '{NUMERO}'")[0][0] == "xml"
    assert consulta("SELECT count(*) FROM producto_proveedor WHERE codigo = 'AND-2044'")[0][0] == "1"

    # La misma factura no entra dos veces
    page.get_by_label("Archivo XML de la factura").set_input_files(str(archivo))
    expect(page.get_by_text("Esa factura electrónica ya se registró.")).to_be_visible()

    # Pedido sugerido: con un mínimo por encima de lo que hay de loratadina y un máximo 80 tabletas más arriba faltan 80 = 8 cajas x10,
    # y su proveedor habitual es el de la última compra. La cantidad se ajusta y se exporta (sin costos para el proveedor)
    hay = int(consulta("SELECT COALESCE(SUM(e.unidades), 0) FROM existencia e JOIN producto p ON p.id = e.producto_id "
                       "JOIN ubicacion u ON u.id = e.ubicacion_id JOIN lote l ON l.id = e.lote_id "
                       "WHERE p.nombre = 'Loratadina 10 mg' AND u.vendible AND (l.vence_en IS NULL OR l.vence_en >= CURRENT_DATE)")[0][0])
    ejecutar(f"UPDATE producto SET minimo_u = {hay + 20}, maximo_u = {hay + 80} WHERE nombre = 'Loratadina 10 mg'")
    page.get_by_role("button", name="Pedido sugerido").click()
    dialogo = page.get_by_role("dialog", name="Pedido sugerido")
    cantidad = dialogo.get_by_label("Cantidad a pedir de Loratadina 10 mg")
    expect(cantidad).to_have_value("8")
    fila = dialogo.get_by_role("row").filter(has_text="Loratadina 10 mg")
    expect(fila).to_contain_text("Distribuidora Andina S.A.S.")
    cantidad.fill("20")
    expect(fila).to_contain_text("= 200 u")
    with page.expect_download() as descarga:
        dialogo.get_by_role("button", name="Exportar a Excel").click()
    assert descarga.value.suggested_filename.startswith("pedido-sugerido-")
    shot(page, "f3-pedido-sugerido")
    b.close()

terminar(esperados=("status of 409",))
