""" Fase 3, bloque 2 (F3-01): factura electrónica del proveedor (XML UBL de la DIAN) y pedido sugerido (11-04, flujos 2 y 3) """
import base64
import io
import uuid
import zipfile
from datetime import timedelta
from xml.sax.saxutils import escape
import pytest
from sqlalchemy import text
from conftest import post, token_de
from Config.db import admin_engine
from Utils.tools import fecha_local
from Utils.nit import digito_verificacion
from Utils.codigos import valido_gs1

HOY = fecha_local()
NS = ('xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
      'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
      'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"')


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def escribir(client, path, body, token):
    return client.post(path, json=body, headers={"accept": "application/json", "Authorization": f"Bearer {token}",
                                                 "Idempotency-Key": uuid.uuid4().hex})


def ean13(base12: str) -> str:
    for d in range(10):
        if valido_gs1(base12 + str(d)):
            return base12 + str(d)


def nit_nuevo():
    return str(800000000 + uuid.uuid4().int % 99999999)


def factura(proveedor_nit, cliente_nit, lineas, numero=None, cufe=None, nombre="Distribuidora XML S.A.S.", credito_dias=30, retencion=0):
    """ Una factura UBL 2.1 mínima, con lo que trae una real: NIT con DV, CUFE, medio de pago, líneas con IVA y totales """
    numero = numero or f"FEX{uuid.uuid4().hex[:6].upper()}"
    cufe = cufe or uuid.uuid4().hex * 2
    xml_lineas, base, iva = [], 0, 0
    for i, l in enumerate(lineas, start=1):
        valor = l["cantidad"] * l["costo"] - l.get("descuento", 0)
        impuesto = round(valor * l.get("iva", 0) / 100)
        base += valor
        iva += impuesto
        codigos = ""
        if l.get("gtin"):
            codigos += f'<cac:StandardItemIdentification><cbc:ID schemeID="010">{l["gtin"]}</cbc:ID></cac:StandardItemIdentification>'
        if l.get("codigo"):
            codigos += f'<cac:SellersItemIdentification><cbc:ID>{l["codigo"]}</cbc:ID></cac:SellersItemIdentification>'
        lote = ""
        if l.get("lote"):
            lote = (f'<cac:ItemInstance><cac:LotIdentification><cbc:LotNumberID>{l["lote"]}</cbc:LotNumberID>'
                    f'<cbc:ExpiryDate>{l["vence"]}</cbc:ExpiryDate></cac:LotIdentification></cac:ItemInstance>')
        xml_lineas.append(f"""<cac:InvoiceLine><cbc:ID>{i}</cbc:ID>
  <cbc:InvoicedQuantity unitCode="94">{l["cantidad"]}</cbc:InvoicedQuantity>
  <cbc:LineExtensionAmount currencyID="COP">{valor}.00</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="COP">{impuesto}.00</cbc:TaxAmount><cac:TaxSubtotal>
    <cbc:TaxableAmount currencyID="COP">{valor}.00</cbc:TaxableAmount><cbc:TaxAmount currencyID="COP">{impuesto}.00</cbc:TaxAmount>
    <cac:TaxCategory><cbc:Percent>{l.get("iva", 0)}.00</cbc:Percent><cac:TaxScheme><cbc:ID>01</cbc:ID><cbc:Name>IVA</cbc:Name></cac:TaxScheme></cac:TaxCategory>
  </cac:TaxSubtotal></cac:TaxTotal>
  <cac:Item><cbc:Description>{escape(l["descripcion"])}</cbc:Description>{codigos}{lote}</cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="COP">{l["costo"]}.00</cbc:PriceAmount></cac:Price>
</cac:InvoiceLine>""")
    vence = HOY + timedelta(days=credito_dias)
    retenciones = (f'<cac:WithholdingTaxTotal><cbc:TaxAmount currencyID="COP">{retencion}.00</cbc:TaxAmount></cac:WithholdingTaxTotal>'
                   if retencion else "")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice {NS}>
<cbc:UBLVersionID>UBL 2.1</cbc:UBLVersionID><cbc:ID>{numero}</cbc:ID><cbc:UUID schemeName="CUFE-SHA384">{cufe}</cbc:UUID>
<cbc:IssueDate>{HOY}</cbc:IssueDate><cbc:DueDate>{vence}</cbc:DueDate>
<cac:AccountingSupplierParty><cac:Party><cac:PartyTaxScheme><cbc:RegistrationName>{escape(nombre)}</cbc:RegistrationName>
  <cbc:CompanyID schemeAgencyID="195" schemeID="{digito_verificacion(proveedor_nit)}" schemeName="31">{proveedor_nit}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingSupplierParty>
<cac:AccountingCustomerParty><cac:Party><cac:PartyTaxScheme><cbc:RegistrationName>Cliente</cbc:RegistrationName>
  <cbc:CompanyID schemeName="31">{cliente_nit}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingCustomerParty>
<cac:PaymentMeans><cbc:ID>{2 if credito_dias else 1}</cbc:ID><cbc:PaymentMeansCode>10</cbc:PaymentMeansCode></cac:PaymentMeans>
{retenciones}
<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID="COP">{base}.00</cbc:LineExtensionAmount>
  <cbc:PayableAmount currencyID="COP">{base + iva}.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
{"".join(xml_lineas)}
</Invoice>"""


def contenedor(invoice: str) -> str:
    """ El AttachedDocument que llega por correo, con la factura como CDATA """
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cac:Attachment><cac:ExternalReference><cbc:MimeCode>text/xml</cbc:MimeCode><cbc:Description><![CDATA[{invoice}]]></cbc:Description>
</cac:ExternalReference></cac:Attachment></AttachedDocument>"""


def b64(contenido) -> str:
    return base64.b64encode(contenido.encode("utf-8") if isinstance(contenido, str) else contenido).decode()


@pytest.fixture(scope="module")
def e():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    regente = token_de(client, "regente@lasalud.demo")
    bodega = token_de(client, "bodega@lasalud.demo")
    opciones = datos(post(client, "/catalogo/opciones", token=regente))
    categorias = {c["grupo"]: c["id"] for c in opciones["categorias"]}
    sufijo = uuid.uuid4().hex[-6:]
    gtin = ean13("770" + str(uuid.uuid4().int)[:9])

    def producto(nombre, codigos=None, iva=False):
        cuerpo = {"nombre": f"{nombre} {sufijo}", "categoria_id": categorias["popular"], "forma_farmaceutica": "tableta",
                  "registro_invima": "INVIMA C", "principios": [{"nombre": nombre.split()[0], "valor": 500, "unidad": "mg"}],
                  "fraccionable": True, "unidad_minima": "tableta",
                  "presentaciones": [{"nombre": "Caja x50", "factor": 50, "precio": 15000, "cerrada": True, "es_compra": True,
                                      "codigos": codigos or [], "generar_interno": not codigos},
                                     {"nombre": "Unidad", "factor": 1, "precio": 350}]}
        return datos(post(client, "/producto/save", cuerpo, token=regente))

    acetaminofen = producto("Acetaminofen xml", [gtin])
    loratadina = producto("Loratadina xml")
    with admin_engine.begin() as cx:
        empresa_nit = cx.execute(text("SELECT e.nit FROM empresa e JOIN usuario u ON u.empresa_id = e.id WHERE u.correo = 'regente@lasalud.demo'")).scalar()
    ubic = {u["codigo"].split("-", 1)[1]: u for u in datos(post(client, "/ubicacion/list", token=regente))["ubicaciones"]}
    return {"client": client, "regente": regente, "bodega": bodega, "acetaminofen": acetaminofen, "loratadina": loratadina, "gtin": gtin,
            "empresa_nit": empresa_nit, "ubic": ubic, "sufijo": sufijo, "producto": producto}


def importar(e, contenido, token=None, **extra):
    return post(e["client"], "/compra/importar_xml", {"archivo": b64(contenido), "nombre": "factura.xml", **extra}, token=token or e["regente"])


def lineas_basicas(e, lote="XA1"):
    return [{"descripcion": f"ACETAMINOFEN 500MG CJ X 50 {e['sufijo']}", "gtin": e["gtin"], "codigo": f"A-{e['sufijo']}", "cantidad": 4, "costo": 9000,
             "descuento": 1000, "lote": lote, "vence": str(HOY + timedelta(days=400))},
            {"descripcion": f"LORATADINA 10MG X 50 {e['sufijo']}", "codigo": f"L-{e['sufijo']}", "cantidad": 2, "costo": 7300, "iva": 19}]


def test_proveedor_nuevo_se_confirma_y_se_crea(e):
    nit = nit_nuevo()
    xml = factura(nit, e["empresa_nit"], lineas_basicas(e))
    r = importar(e, xml)
    assert r.status_code == 409
    detalle = r.json()["data"]
    assert detalle["codigo"] == "proveedor_nuevo" and detalle["proveedor"]["nit"] == nit and detalle["proveedor"]["dv"] == digito_verificacion(nit)
    b = datos(importar(e, xml, crear_proveedor=True))
    assert b["origen"] == "xml" and b["proveedor"]["nit"] == f"{nit}-{digito_verificacion(nit)}"
    # Crédito a 30 días según la factura, y el plazo queda en el proveedor nuevo
    assert b["forma_pago"] == "credito" and b["plazo_dias"] == 30 and b["proveedor"]["plazo_dias"] == 30


def test_importar_reconoce_relaciona_y_recuerda(e):
    c, t = e["client"], e["regente"]
    nit = nit_nuevo()
    datos(post(c, "/proveedor/save", {"nit": nit, "nombre": f"Droguería XML {e['sufijo']}", "plazo_dias": 15}, token=t))
    xml = factura(nit, e["empresa_nit"], lineas_basicas(e))
    b = datos(importar(e, contenedor(xml)))  # el AttachedDocument del correo
    # El acetaminofén se reconoce por el código de barras; la loratadina (sin código de barras) queda por relacionar
    assert len(b["lineas"]) == 1 and len(b["sin_relacionar"]) == 1
    l = b["lineas"][0]
    assert l["producto_id"] == e["acetaminofen"]["id"] and l["cantidad"] == 4 and l["lote"] == "XA1"
    # Descuento de la línea: (4 x 9.000 - 1.000) / 4 = 8.750 por caja
    assert l["costo_factura"] == 8750 and l["en_factura"].startswith("ACETAMINOFEN")
    assert b["cufe"] and b["total_xml"] == 35000 + 14600 + round(14600 * 0.19)
    assert any(a["tipo"] == "relacionar" and a["nivel"] == "bloquea" for a in b["avisos"]) and not b["puede_confirmar"]

    # La misma factura no se puede volver a importar mientras está en registro
    r = importar(e, xml)
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "en_registro" and r.json()["data"]["borrador_id"] == str(b["id"])

    # Relacionar: la loratadina de la factura es la Caja x50 nuestra
    pendiente = b["sin_relacionar"][0]
    caja = e["loratadina"]["presentaciones"][0]["id"]
    b = datos(post(c, "/compra/relacionar", {"borrador_id": b["id"], "clave": pendiente["clave"], "presentacion_id": caja}, token=t))
    assert not b["sin_relacionar"] and len(b["lineas"]) == 2
    lor = next(x for x in b["lineas"] if x["producto_id"] == e["loratadina"]["id"])
    assert lor["cantidad"] == 2 and lor["costo_factura"] == 7300
    # La factura trae IVA 19 % y el producto no tiene IVA: se avisa sin bloquear
    assert any(a["tipo"] == "iva" and a["nivel"] == "aviso" for a in b["avisos"])

    # Lo que se digita en pantalla no borra lo que vino del XML
    lineas = [{**{k: x[k] for k in ("clave", "producto_id", "presentacion_id", "cantidad", "lote", "vence_en")}, "costo": x["costo_factura"],
               "ubicacion_id": e["ubic"]["BOD"]["id"], "lote": x["lote"] or "LX1", "vence_en": x["vence_en"] or str(HOY + timedelta(days=300))}
              for x in b["lineas"]]
    b = datos(post(c, "/compra/guardar", {"borrador_id": b["id"], "datos": {
        "proveedor_id": b["proveedor"]["id"], "factura_numero": b["factura_numero"], "fecha_factura": b["fecha_factura"], "forma_pago": "credito",
        "lineas": lineas}}, token=t))
    assert b["cufe"] and b["total_xml"] and all(x["en_factura"] for x in b["lineas"])
    # El total calculado no cuadra con el de la factura (IVA distinto): aviso, no bloqueo
    assert any(a["tipo"] == "total" for a in b["avisos"]) and b["puede_confirmar"], b["avisos"]
    compra = datos(escribir(c, "/compra/confirmar", {"borrador_id": b["id"]}, t))
    detalle = datos(post(c, "/compra/get", {"compra_id": compra["compra_id"]}, token=t))
    assert detalle["origen"] == "xml"

    # La misma factura (mismo CUFE) ya no entra
    r = importar(e, xml)
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "repetida"

    # La siguiente factura de ese proveedor llega en .zip y ya reconoce la loratadina por lo recordado
    otra = factura(nit, e["empresa_nit"], lineas_basicas(e, lote="XA2"))
    archivo = io.BytesIO()
    with zipfile.ZipFile(archivo, "w") as z:
        z.writestr("ad0123.xml", contenedor(otra))
        z.writestr("leeme.txt", "x")
    b2 = datos(importar(e, archivo.getvalue()))
    assert len(b2["lineas"]) == 2 and not b2["sin_relacionar"]
    datos(post(c, "/compra/descartar", {"borrador_id": b2["id"]}, token=t))


def test_descartar_un_producto_de_la_factura(e):
    c, t = e["client"], e["regente"]
    nit = nit_nuevo()
    datos(post(c, "/proveedor/save", {"nit": nit, "nombre": f"Proveedor obsequios {e['sufijo']}"}, token=t))
    lineas = lineas_basicas(e) + [{"descripcion": "MATERIAL POP", "cantidad": 1, "costo": 0}]
    b = datos(importar(e, factura(nit, e["empresa_nit"], lineas)))
    assert len(b["sin_relacionar"]) == 2
    pop = next(x for x in b["sin_relacionar"] if x["descripcion"] == "MATERIAL POP")
    b = datos(post(c, "/compra/relacionar", {"borrador_id": b["id"], "clave": pop["clave"], "descartar": True}, token=t))
    assert len(b["sin_relacionar"]) == 1 and b["omitidas"][0]["descripcion"] == "MATERIAL POP"
    r = post(c, "/compra/relacionar", {"borrador_id": b["id"], "clave": pop["clave"], "descartar": True}, token=t)
    assert r.status_code == 404
    datos(post(c, "/compra/descartar", {"borrador_id": b["id"]}, token=t))


def test_facturas_que_no_se_aceptan(e):
    nit = nit_nuevo()
    # Para otra empresa
    r = importar(e, factura(nit, "900000001", lineas_basicas(e)), crear_proveedor=True)
    assert r.status_code == 409 and r.json()["data"]["codigo"] == "otro_cliente"
    # Con entidades (XXE / expansión): se rechaza sin procesar
    malo = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><Invoice>&e;</Invoice>'
    r = importar(e, malo)
    assert r.status_code == 400 and "DOCTYPE" in r.json()["message"]
    # Una nota crédito no es una compra
    nota = factura(nit, e["empresa_nit"], lineas_basicas(e)).replace("Invoice", "CreditNote")
    assert importar(e, nota).status_code == 400
    # Algo que no es XML
    assert importar(e, "esto no es un xml para nada").status_code == 400
    # La bodega puede crear el proveedor desde la factura; el cajero no importa facturas
    r = importar(e, factura(nit, e["empresa_nit"], lineas_basicas(e)), token=e["bodega"])
    assert r.status_code == 409 and r.json()["data"]["puede_crear"] is True
    cajero = token_de(e["client"], "cajero@lasalud.demo")
    assert importar(e, factura(nit, e["empresa_nit"], lineas_basicas(e)), token=cajero).status_code == 403


def test_pedido_sugerido(e):
    c, t = e["client"], e["regente"]
    acet = e["acetaminofen"]
    # Mínimo 1.000 tabletas, máximo 1.237: hace falta hasta el máximo más las 7 tabletas que se dejaron de vender en el mes,
    # redondeado a cajas x50 (lo que entró con la compra anterior cuenta como existencia)
    with admin_engine.begin() as cx:
        cx.execute(text("UPDATE producto SET minimo_u = 1000, maximo_u = 1237 WHERE id = :p"), {"p": acet["id"]})
        fila = cx.execute(text("SELECT u.id, u.empresa_id FROM usuario u WHERE u.correo = 'regente@lasalud.demo'")).first()
    sede = datos(post(c, "/compra/sugerencia", {}, token=t))["sede"]["id"]
    with admin_engine.begin() as cx:
        cx.execute(text("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id)
                           VALUES (gen_random_uuid(), :e, :s, :p, 7, 'nada', :u)"""), {"e": fila.empresa_id, "s": sede, "p": acet["id"], "u": fila.id})
    r = datos(post(c, "/compra/sugerencia", {}, token=t))
    item = next(i for i in r["items"] if i["producto_id"] == acet["id"])
    existencia = item["existencia"]
    assert item["ventas_perdidas"] == 7 and item["necesidad"] == max(1237 - existencia, 0) + 7
    assert item["presentacion"] == "Caja x50" and item["cantidad"] == -(-item["necesidad"] // 50) and item["unidades"] == item["cantidad"] * 50
    # La bodega no ve costos
    bodega = datos(post(c, "/compra/sugerencia", {}, token=e["bodega"]))
    assert "costo" not in next(i for i in bodega["items"] if i["producto_id"] == acet["id"])
    # Exportar con la cantidad cambiada en pantalla
    r = post(c, "/compra/sugerencia_exportar", {"items": [{"producto_id": acet["id"], "cantidad": 3}]}, token=t)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    from openpyxl import load_workbook
    hoja = load_workbook(io.BytesIO(r.content)).active
    filas = list(hoja.iter_rows(values_only=True))
    assert filas[0][0] == "Producto" and len(filas) == 2 and filas[1][3] == 3 and filas[1][4] == 150


def test_sugerencia_redondea_a_la_presentacion_de_compra(e):
    """ Sin existencia, máximo 30 tabletas y 7 que se dejaron de vender: faltan 37 = 1 caja x50 """
    c, t = e["client"], e["regente"]
    loratadina = e["producto"]("Cetirizina xml")  # nuevo: sin existencia
    with admin_engine.begin() as cx:
        cx.execute(text("UPDATE producto SET minimo_u = 10, maximo_u = 30 WHERE id = :p"), {"p": loratadina["id"]})
        fila = cx.execute(text("SELECT u.id, u.empresa_id FROM usuario u WHERE u.correo = 'regente@lasalud.demo'")).first()
    sede = datos(post(c, "/compra/sugerencia", {}, token=t))["sede"]["id"]
    with admin_engine.begin() as cx:
        cx.execute(text("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id)
                           VALUES (gen_random_uuid(), :e, :s, :p, 7, 'parcial', :u)"""), {"e": fila.empresa_id, "s": sede, "p": loratadina["id"], "u": fila.id})
        cx.execute(text("""INSERT INTO venta_perdida (id, empresa_id, sede_id, producto_id, unidades, resultado, usuario_id)
                           VALUES (gen_random_uuid(), :e, :s, :p, 5, 'equivalente', :u)"""), {"e": fila.empresa_id, "s": sede, "p": loratadina["id"], "u": fila.id})
    item = next(i for i in datos(post(c, "/compra/sugerencia", {}, token=t))["items"] if i["producto_id"] == loratadina["id"])
    # La que se resolvió con un equivalente no cuenta como venta perdida
    assert item["existencia"] == 0 and item["ventas_perdidas"] == 7 and item["necesidad"] == 37
    assert item["presentacion"] == "Caja x50" and item["cantidad"] == 1 and item["unidades"] == 50
