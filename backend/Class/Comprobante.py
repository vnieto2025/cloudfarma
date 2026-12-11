from sqlalchemy import text
from Utils.tools import Tools, CustomException
from Utils.contexto import fijar_empresa
from Utils.comprobante import datos_comprobante, tiquete_texto
from Models.venta_model import VentaModel


class Comprobante:
    """ Comprobante digital público (/c/{token}, F2-01 §3.6). Sin sesión: el token de 144 bits es la llave.
        Primero se averigua la empresa con venta_por_token (SECURITY DEFINER) y luego se lee con RLS de esa empresa """

    def __init__(self, db):
        self.db = db
        self.tools = Tools()

    def abono(self, data: dict):
        """ Comprobante público de un abono (/a/{token}) """
        from Models.credito_model import AbonoModel
        from Class.Credito import Credito
        token = (data.get("token") or "").strip()
        fila = self.db.execute(text("SELECT empresa_id, abono_id FROM abono_por_token(:t)"), {"t": token}).first() if 16 <= len(token) <= 64 else None
        self.db.rollback()
        if not fila:
            raise CustomException("El comprobante no existe.", 404)
        fijar_empresa(self.db, fila.empresa_id)
        abono = self.db.query(AbonoModel).filter(AbonoModel.id == fila.abono_id).first()
        datos = Credito(self.db, {"empresa_id": fila.empresa_id, "usuario_id": None, "permisos": {}}).comprobante_de(abono)
        return self.tools.output(200, "Comprobante del abono.", datos)

    def ver(self, data: dict):
        token = (data.get("token") or "").strip()
        fila = self.db.execute(text("SELECT empresa_id, venta_id FROM venta_por_token(:t)"), {"t": token}).first() if 16 <= len(token) <= 64 else None
        self.db.rollback()
        if not fila:
            raise CustomException("El comprobante no existe.", 404)
        fijar_empresa(self.db, fila.empresa_id)
        venta = self.db.query(VentaModel).filter(VentaModel.id == fila.venta_id).first()
        datos = datos_comprobante(self.db, venta)
        # Lo mismo que el tiquete impreso (que solo lleva el primer nombre de quien atendió), sin referencias de pago
        for pago in datos["pagos"]:
            pago.pop("referencia", None)
        texto = tiquete_texto(datos)
        datos.pop("cajero", None)
        return self.tools.output(200, "Comprobante.", {**datos, "texto": texto})
