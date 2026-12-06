from Utils.tools import Tools
from Utils.facturacion import modo_de, documento_previsto, topes, NOMBRES, LEYENDA_BASICO
from Querys.base import Querys
from Models.config_facturacion_model import ConfigFacturacionModel
from Models.numeracion_model import NumeracionModel
from Models.sede_model import SedeModel


class Facturacion:
    """ Consulta del modo de operación y del documento que saldrá (F2-00 §12). La configuración completa
        (proveedor, cambio de modo, numeraciones DIAN, bandeja de documentos) llega en el bloque 5 """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def config(self, data: dict):
        config = self.db.get(ConfigFacturacionModel, self.ctx["empresa_id"])
        sedes = {s.id: s.nombre for s in self.querys.scoped(SedeModel).all()}
        numeraciones = self.querys.scoped(NumeracionModel).order_by(NumeracionModel.sede_id, NumeracionModel.tipo).all()
        return self.tools.output(200, "Facturación.", {
            "modo": modo_de(self.db, self.ctx["empresa_id"]),
            # Nunca las credenciales: solo si hay y cuándo se probaron
            "conector": config.conector if config else None, "credenciales_configuradas": bool(config and config.credenciales_cifradas),
            "conector_probado_en": config.conector_probado_en if config else None, **topes(self.db, self.ctx["empresa_id"]),
            "leyenda_basico": LEYENDA_BASICO,
            "numeraciones": [{"id": n.id, "sede": sedes.get(n.sede_id), "sede_id": n.sede_id, "caja_id": n.caja_id, "tipo": n.tipo,
                              "nombre": NOMBRES.get(n.tipo), "prefijo": n.prefijo, "desde": n.desde, "hasta": n.hasta, "siguiente": n.siguiente,
                              "vigente_hasta": n.vigente_hasta, "activo": n.activo} for n in numeraciones],
        })

    def documento_previsto(self, data: dict):
        return self.tools.output(200, "Documento previsto.", documento_previsto(
            self.db, self.ctx["empresa_id"], int(data.get("total") or 0), data.get("pide_factura") is True))
