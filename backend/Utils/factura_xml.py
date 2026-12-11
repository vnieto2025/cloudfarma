"""
Lector de la factura electrónica de un proveedor (11-04, flujo 2): UBL 2.1 de la DIAN.

Acepta la factura sola (<Invoice>), el contenedor que llega por correo (<AttachedDocument>, con la factura dentro de
cac:Attachment/cac:ExternalReference/cbc:Description) o el .zip del correo con el XML adentro.

El archivo es un dato no confiable: se rechaza cualquier DOCTYPE o ENTITY (sin entidades externas ni expansiones), se
limita el tamaño (también descomprimido) y solo se leen los campos que se necesitan. Los valores llegan con decimales;
aquí se redondean a pesos enteros (RG-05).
"""
import io
import re
import unicodedata
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from xml.etree import ElementTree
from Utils.tools import CustomException

MAX_XML = 5 * 1024 * 1024
NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}
INVOICE = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
ATTACHED = "{urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2}AttachedDocument"
GTIN = {"010", "GTIN", "EAN", "EAN13"}


def _xml_del_zip(contenido: bytes) -> bytes:
    try:
        archivo = zipfile.ZipFile(io.BytesIO(contenido))
    except zipfile.BadZipFile:
        raise CustomException("El .zip está dañado.")
    xmls = [i for i in archivo.infolist() if i.filename.lower().endswith(".xml") and not i.is_dir()]
    if not xmls:
        raise CustomException("El .zip no trae ningún archivo XML.")
    elegido = max(xmls, key=lambda i: i.file_size)
    if elegido.file_size > MAX_XML:
        raise CustomException("El XML dentro del .zip pesa más de 5 MB.")
    with archivo.open(elegido) as f:
        datos = f.read(MAX_XML + 1)
    if len(datos) > MAX_XML:
        raise CustomException("El XML dentro del .zip pesa más de 5 MB.")
    return datos


def _parsear(contenido: bytes):
    cabeza = contenido[:4096].decode("utf-8", "ignore").upper()
    if "<!DOCTYPE" in cabeza or "<!ENTITY" in contenido.decode("utf-8", "ignore").upper():
        raise CustomException("El XML trae declaraciones no permitidas (DOCTYPE o ENTITY); no se procesa.")
    try:
        return ElementTree.fromstring(contenido)
    except ElementTree.ParseError:
        raise CustomException("El archivo no es un XML válido.")


def _texto(nodo, ruta):
    if nodo is None:
        return None
    encontrado = nodo.find(ruta, NS)
    if encontrado is None or encontrado.text is None:
        return None
    return encontrado.text.strip() or None


def _numero(valor):
    if valor in (None, ""):
        return None
    try:
        return Decimal(str(valor).strip())
    except InvalidOperation:
        return None


def _pesos(valor) -> int:
    numero = _numero(valor)
    return int(numero.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if numero is not None else 0


def _fecha(valor):
    try:
        return date.fromisoformat(valor[:10]) if valor else None
    except ValueError:
        return None


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", texto)).strip()


def solo_digitos(valor) -> str:
    return "".join(c for c in str(valor or "") if c.isdigit())


def leer(contenido: bytes) -> dict:
    """ Devuelve {numero, cufe, fecha, vence, forma_pago, proveedor: {nit, dv, nombre}, cliente_nit, lineas: [...], total, retenciones} """
    if contenido[:2] == b"PK":
        contenido = _xml_del_zip(contenido)
    if len(contenido) > MAX_XML:
        raise CustomException("El XML pesa más de 5 MB.")
    raiz = _parsear(contenido)
    if raiz.tag == ATTACHED:
        interno = _texto(raiz, "cac:Attachment/cac:ExternalReference/cbc:Description")
        if not interno:
            raise CustomException("El contenedor (AttachedDocument) no trae la factura adentro.")
        raiz = _parsear(interno.encode("utf-8"))
    if raiz.tag != INVOICE:
        raise CustomException("El XML no es una factura electrónica (se esperaba Invoice de la DIAN). Las notas crédito no se importan como compra.")

    proveedor = raiz.find("cac:AccountingSupplierParty/cac:Party", NS)
    esquema = proveedor.find("cac:PartyTaxScheme", NS) if proveedor is not None else None
    nit_nodo = esquema.find("cbc:CompanyID", NS) if esquema is not None else None
    if nit_nodo is None and proveedor is not None:
        nit_nodo = proveedor.find("cac:PartyLegalEntity/cbc:CompanyID", NS)
    nit = solo_digitos(nit_nodo.text if nit_nodo is not None else None)
    if not nit:
        raise CustomException("La factura no trae el NIT del proveedor.")
    dv = nit_nodo.get("schemeID") if nit_nodo is not None else None
    nombre = (_texto(esquema, "cbc:RegistrationName") or _texto(proveedor, "cac:PartyLegalEntity/cbc:RegistrationName")
              or _texto(proveedor, "cac:PartyName/cbc:Name") or f"Proveedor {nit}")
    cliente = raiz.find("cac:AccountingCustomerParty/cac:Party", NS)
    cliente_nit = solo_digitos(_texto(cliente, "cac:PartyTaxScheme/cbc:CompanyID") or _texto(cliente, "cac:PartyLegalEntity/cbc:CompanyID"))

    medio = raiz.find("cac:PaymentMeans", NS)
    forma = _texto(medio, "cbc:ID")
    vence = _fecha(_texto(raiz, "cbc:DueDate") or _texto(medio, "cbc:PaymentDueDate"))
    lineas = []
    for nodo in raiz.findall("cac:InvoiceLine", NS):
        cantidad = _numero(_texto(nodo, "cbc:InvoicedQuantity"))
        valor = _numero(_texto(nodo, "cbc:LineExtensionAmount")) or Decimal(0)
        item = nodo.find("cac:Item", NS)
        codigos = []
        estandar = item.find("cac:StandardItemIdentification/cbc:ID", NS) if item is not None else None
        if estandar is not None and estandar.text:
            codigos.append(("gtin" if (estandar.get("schemeID") or "").upper() in GTIN or estandar.get("schemeID") is None else "estandar",
                            estandar.text.strip()))
        vendedor = _texto(item, "cac:SellersItemIdentification/cbc:ID")
        if vendedor:
            codigos.append(("proveedor", vendedor))
        porcentaje = None
        for sub in nodo.findall("cac:TaxTotal/cac:TaxSubtotal", NS):
            if _texto(sub, "cac:TaxCategory/cac:TaxScheme/cbc:ID") in (None, "01"):
                porcentaje = _numero(_texto(sub, "cac:TaxCategory/cbc:Percent"))
        entera = cantidad is not None and cantidad > 0 and cantidad == cantidad.to_integral_value()
        lineas.append({
            "numero": _texto(nodo, "cbc:ID"),
            "descripcion": _texto(item, "cbc:Description") or "Sin descripción",
            "codigo_proveedor": vendedor,
            "codigos": codigos,
            "cantidad": int(cantidad) if entera else None,
            "cantidad_texto": str(cantidad.normalize()) if cantidad is not None else None,
            # Costo por unidad de la factura, después de descuentos de la línea y antes de IVA
            "costo": int((valor / cantidad).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if entera else None,
            "valor": _pesos(valor),
            "iva_pct": float(porcentaje) if porcentaje is not None else 0.0,
            "lote": _texto(item, "cac:ItemInstance/cac:LotIdentification/cbc:LotNumberID"),
            "vence_en": str(_fecha(_texto(item, "cac:ItemInstance/cac:LotIdentification/cbc:ExpiryDate")) or "") or None,
        })
    if not lineas:
        raise CustomException("La factura no trae productos.")
    retenciones = sum(_pesos(_texto(r, "cbc:TaxAmount")) for r in raiz.findall("cac:WithholdingTaxTotal", NS))
    return {
        "numero": _texto(raiz, "cbc:ID"), "cufe": _texto(raiz, "cbc:UUID"), "fecha": _fecha(_texto(raiz, "cbc:IssueDate")),
        "vence": vence, "forma_pago": "credito" if forma == "2" else "contado",
        "proveedor": {"nit": nit, "dv": int(dv) if dv and dv.isdigit() else None, "nombre": nombre},
        "cliente_nit": cliente_nit or None, "lineas": lineas,
        "total": _pesos(_texto(raiz, "cac:LegalMonetaryTotal/cbc:PayableAmount")), "retenciones": retenciones,
    }
