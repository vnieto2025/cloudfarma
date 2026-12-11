from sqlalchemy import func
from Querys.catalogo import CatalogoQuerys
from Models.compra_model import CompraModel
from Models.compra_linea_model import CompraLineaModel
from Models.devolucion_proveedor_model import DevolucionProveedorModel, DevolucionProveedorLineaModel


class ComprasQuerys(CatalogoQuerys):
    """ Consultas de compras y proveedores (11-04) """

    def ultimo_costo(self, producto_ids: list, antes_de=None) -> dict:
        """ {producto_id: costo_unitario_milesimas} de la última compra confirmada de cada producto (RN-COM-04) """
        if not producto_ids:
            return {}
        query = self.scoped(CompraLineaModel).with_entities(CompraLineaModel.producto_id, CompraLineaModel.costo_unitario_milesimas,
                                                            CompraLineaModel.creado_en).filter(CompraLineaModel.producto_id.in_(producto_ids))
        if antes_de is not None:
            query = query.filter(CompraLineaModel.creado_en < antes_de)
        resultado = {}
        for producto_id, costo, _ in query.order_by(CompraLineaModel.creado_en).all():
            resultado[producto_id] = costo
        return resultado

    def factura_repetida(self, proveedor_id, factura_numero: str):
        return self.scoped(CompraModel).filter(CompraModel.proveedor_id == proveedor_id,
                                               func.upper(CompraModel.factura_numero) == (factura_numero or "").upper()).first()

    def devuelto_por_linea(self, compra_id) -> dict:
        """ {compra_linea_id: (unidades, valor)} ya devueltos al proveedor """
        filas = self.scoped(DevolucionProveedorLineaModel).join(
            DevolucionProveedorModel, DevolucionProveedorModel.id == DevolucionProveedorLineaModel.devolucion_id).with_entities(
            DevolucionProveedorLineaModel.compra_linea_id, func.sum(DevolucionProveedorLineaModel.unidades),
            func.sum(DevolucionProveedorLineaModel.valor)).filter(DevolucionProveedorModel.compra_id == compra_id).group_by(
            DevolucionProveedorLineaModel.compra_linea_id).all()
        return {linea: (int(u or 0), int(v or 0)) for linea, u, v in filas}

    def devuelto_por_compra(self, compra_ids: list) -> dict:
        if not compra_ids:
            return {}
        filas = self.scoped(DevolucionProveedorModel).with_entities(DevolucionProveedorModel.compra_id, func.sum(DevolucionProveedorModel.total)).filter(
            DevolucionProveedorModel.compra_id.in_(compra_ids)).group_by(DevolucionProveedorModel.compra_id).all()
        return {c: int(t or 0) for c, t in filas}
