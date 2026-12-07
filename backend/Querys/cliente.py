from sqlalchemy import func
from Querys.base import Querys
from Models.cliente_model import ClienteModel
from Models.autorizacion_datos_model import AutorizacionDatosModel
from Models.venta_model import VentaModel


class ClienteQuerys(Querys):
    """ Consultas de clientes: por documento, autorizaciones vigentes y última compra """

    def por_documento(self, documento: str, tipo_documento: str = None) -> list:
        query = self.scoped(ClienteModel).filter(ClienteModel.documento == documento)
        if tipo_documento:
            query = query.filter(ClienteModel.tipo_documento == tipo_documento)
        return query.order_by(ClienteModel.activo.desc(), ClienteModel.creado_en).all()

    def buscar_texto(self, texto: str, limite: int = 10) -> list:
        patron = f"%{texto}%"
        return self.scoped(ClienteModel).filter(ClienteModel.activo.is_(True), (ClienteModel.nombre.ilike(patron)) | (
            ClienteModel.documento.like(f"{texto}%")) | (ClienteModel.telefono.like(f"%{texto}%"))).order_by(ClienteModel.nombre).limit(limite).all()

    def autorizaciones(self, cliente_id) -> dict:
        """ La vigente de cada finalidad es la última (RN-CLI-02) """
        filas = self.scoped(AutorizacionDatosModel).filter(AutorizacionDatosModel.cliente_id == cliente_id).order_by(
            AutorizacionDatosModel.creado_en, AutorizacionDatosModel.id).all()
        vigentes = {}
        for f in filas:
            vigentes[f.finalidad] = {"otorgada": f.otorgada, "fecha": f.creado_en, "canal": f.canal}
        return vigentes

    def ultima_compra(self, cliente_id):
        return self.scoped(VentaModel).filter(VentaModel.cliente_id == cliente_id, VentaModel.estado.in_(("finalizada", "con_devolucion"))).order_by(
            VentaModel.finalizada_en.desc()).first()

    def compras(self, cliente_id) -> int:
        return self.scoped(VentaModel).with_entities(func.count(VentaModel.id)).filter(
            VentaModel.cliente_id == cliente_id, VentaModel.estado.in_(("finalizada", "con_devolucion"))).scalar() or 0
