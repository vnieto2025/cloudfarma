"""
Comprobante de una venta: los mismos datos para el tiquete impreso, la página pública /c/{token} y la reimpresión (Ctrl+R).

Textos por modo (F2-00 §3): en Básico el documento es "Comprobante de venta" y lleva la leyenda obligatoria; ningún otro
texto del modo dice "factura". En los modos con DIAN el estado del documento se muestra hasta que queda validado.
"""
import os
import segno
from Models.empresa_model import EmpresaModel
from Models.sede_model import SedeModel
from Models.caja_model import CajaModel
from Models.usuario_model import UsuarioModel
from Models.venta_linea_model import VentaLineaModel
from Models.venta_linea_lote_model import VentaLineaLoteModel
from Models.lote_model import LoteModel, SIN_LOTE
from Models.pago_model import PagoModel
from Models.metodo_pago_model import MetodoPagoModel
from Models.documento_venta_model import DocumentoVentaModel
from Utils.facturacion import NOMBRES, LEYENDA_BASICO, LEYENDA_CONTINGENCIA, numero_visible
from Utils.tools import to_local

ESTADOS_VISIBLES = {
    "pendiente": "Pendiente de envío a la DIAN", "enviado": "Enviado a la DIAN", "validado": "Validado por la DIAN",
    "rechazado": "Rechazado: la droguería lo está corrigiendo", "error_temporal": "Pendiente de envío a la DIAN",
    "contingencia": "En contingencia", "emitido": None,
}


def pesos(valor) -> str:
    return "$" + f"{int(valor or 0):,}".replace(",", ".")


def enlace(token: str) -> str:
    return f"{(os.getenv('PUBLIC_URL') or '').rstrip('/')}/c/{token}"


def enlace_abono(token: str) -> str:
    """ Comprobante público de un abono a crédito (11-02) """
    return f"{(os.getenv('PUBLIC_URL') or '').rstrip('/')}/a/{token}"


def qr_svg(texto: str) -> str:
    """ QR del enlace del comprobante (09-caja §9.12: el QR solo lleva el enlace, nunca los datos) """
    return segno.make(texto, error="m").svg_inline(scale=4, border=2, omitsize=True) if texto else None


def enmascarar(documento: str) -> str:
    """ 52381904 -> ****1904 """
    texto = str(documento or "")
    return "*" * max(0, len(texto) - 4) + texto[-4:]


def datos_comprobante(db, venta) -> dict:
    empresa = db.get(EmpresaModel, venta.empresa_id)
    sede = db.get(SedeModel, venta.sede_id)
    caja = db.get(CajaModel, venta.caja_id)
    cajero = db.get(UsuarioModel, venta.usuario_id)
    documento = db.query(DocumentoVentaModel).filter(DocumentoVentaModel.venta_id == venta.id,
                                                     DocumentoVentaModel.documento_origen_id.is_(None)).first()
    lineas = db.query(VentaLineaModel).filter(VentaLineaModel.venta_id == venta.id).order_by(VentaLineaModel.numero).all()
    lotes = {}
    for fila, lote in db.query(VentaLineaLoteModel, LoteModel).join(LoteModel, LoteModel.id == VentaLineaLoteModel.lote_id).filter(
            VentaLineaLoteModel.venta_linea_id.in_([l.id for l in lineas] or [None])).all():
        if lote.numero != SIN_LOTE:
            lotes.setdefault(fila.venta_linea_id, []).append({"numero": lote.numero, "vence_en": lote.vence_en, "unidades": fila.unidades})
    pagos = db.query(PagoModel, MetodoPagoModel).join(MetodoPagoModel, MetodoPagoModel.id == PagoModel.metodo_pago_id).filter(
        PagoModel.venta_id == venta.id).all()
    modo = documento.modo if documento else "basico"
    estado = documento.estado if documento else None
    leyendas = []
    if modo == "basico":
        leyendas.append(LEYENDA_BASICO)
    elif estado == "contingencia":
        leyendas.append(LEYENDA_CONTINGENCIA)
    nit = f"{empresa.nit}-{empresa.dv}" if empresa.dv is not None else empresa.nit
    cliente = None
    if venta.cliente_id:
        from Models.cliente_model import ClienteModel
        c = db.get(ClienteModel, venta.cliente_id)
        if c:
            # En la página pública solo va el nombre y el documento enmascarado (Ley 1581)
            documento_cliente = f"{c.documento}-{c.dv}" if c.dv is not None else c.documento
            cliente = {"nombre": c.nombre, "tipo_documento": c.tipo_documento, "documento": enmascarar(documento_cliente)}
    return {
        "empresa": {"nombre": empresa.nombre_comercial, "razon_social": empresa.razon_social, "nit": nit, "logo_url": empresa.logo_url},
        "sede": {"nombre": sede.nombre, "direccion": sede.direccion, "municipio": sede.municipio},
        "caja": caja.nombre if caja else None, "cajero": cajero.nombre if cajero else None,
        "fecha": to_local(venta.finalizada_en) if venta.finalizada_en else None,
        "estado_venta": venta.estado, "cliente": cliente,
        "documento": {
            "modo": modo, "tipo": documento.tipo if documento else None, "nombre": NOMBRES.get(documento.tipo) if documento else None,
            "numero": numero_visible(documento), "estado": estado, "estado_texto": ESTADOS_VISIBLES.get(estado),
            "cufe": documento.cufe_cude if documento else None, "qr_dian": documento.qr_dian if documento else None,
        },
        "lineas": [{"descripcion": l.descripcion, "cantidad": l.cantidad, "precio_unitario": l.precio_unitario, "bruto": l.bruto,
                    "descuento": l.descuento, "impuesto": l.impuesto_nombre, "impuesto_valor": l.impuesto_valor, "total": l.total,
                    "lotes": lotes.get(l.id, [])} for l in lineas],
        "subtotal": venta.subtotal, "descuentos": venta.descuentos, "impuestos": venta.impuestos, "total": venta.total,
        "pagos": [{"metodo": m.nombre, "tipo": m.tipo, "valor": p.valor, "referencia": p.referencia} for p, m in pagos],
        "recibido_efectivo": venta.recibido_efectivo, "cambio": venta.cambio,
        "leyendas": leyendas, "enlace": enlace(venta.token_publico) if venta.token_publico else None,
        "qr": qr_svg(enlace(venta.token_publico)) if venta.token_publico else None,
    }


def tiquete_texto(datos: dict, ancho: int = 42) -> str:
    """ Tiquete de 80 mm en texto plano (42 columnas): lo usa la impresión por navegador y lo revisan las pruebas """
    def centro(t):
        return (t or "")[:ancho].center(ancho).rstrip()

    def par(izq, der):
        izq = str(izq)[: ancho - len(der) - 1]
        return izq + " " * (ancho - len(izq) - len(der)) + der

    r = [centro(datos["empresa"]["nombre"]), centro(datos["empresa"]["razon_social"]), centro(f"NIT {datos['empresa']['nit']}"),
         centro(" · ".join(x for x in [datos["sede"]["nombre"], datos["sede"]["direccion"]] if x)), "-" * ancho]
    doc = datos["documento"]
    r.append(centro(doc["nombre"] or ""))
    if doc["numero"]:
        r.append(centro(f"No. {doc['numero']}"))
    if doc["estado_texto"]:
        r.append(centro(doc["estado_texto"]))
    if datos["fecha"]:
        r.append(centro(datos["fecha"].strftime("%d/%m/%Y %I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")))
    r.append(par(f"Caja: {datos['caja'] or ''}", f"Atendió: {(datos['cajero'] or '').split(' ')[0]}"))
    if datos.get("cliente"):
        r.append(f"Cliente: {datos['cliente']['nombre']} · {datos['cliente']['tipo_documento']} {datos['cliente']['documento']}")
    r.append("-" * ancho)
    for l in datos["lineas"]:
        r.append(l["descripcion"][:ancho])
        r.append(par(f"  {l['cantidad']} x {pesos(l['precio_unitario'])}", pesos(l["bruto"])))
        if l["descuento"]:
            r.append(par("  Descuento", "-" + pesos(l["descuento"])))
        for lote in l["lotes"]:
            vence = lote["vence_en"].strftime("%m/%Y") if lote["vence_en"] else ""
            r.append(f"  Lote {lote['numero']} vence {vence}"[:ancho])
    r.append("-" * ancho)
    r.append(par("Subtotal", pesos(datos["subtotal"])))
    if datos["descuentos"]:
        r.append(par("Descuentos", "-" + pesos(datos["descuentos"])))
    if datos["impuestos"]:
        r.append(par("Impuestos incluidos", pesos(datos["impuestos"])))
    r.append(par("TOTAL", pesos(datos["total"])))
    for p in datos["pagos"]:
        r.append(par(p["metodo"], pesos(p["valor"])))
    if datos["recibido_efectivo"]:
        r.append(par("Recibido en efectivo", pesos(datos["recibido_efectivo"])))
        r.append(par("Cambio", pesos(datos["cambio"])))
    r.append("-" * ancho)
    for leyenda in datos["leyendas"]:
        palabras, linea = leyenda.split(), ""
        for p in palabras:
            if len(linea) + len(p) + 1 > ancho:
                r.append(centro(linea))
                linea = p
            else:
                linea = f"{linea} {p}".strip()
        r.append(centro(linea))
    if datos["enlace"]:
        r.append(centro("Comprobante digital:"))
        r.append(centro(datos["enlace"]))
    return "\n".join(r)
