from sqlalchemy import func
from Querys.base import Querys
from Utils.tools import CustomException, como_uuid
from Utils.contexto import exigir_terminal
from Models.caja_model import CajaModel
from Models.turno_model import TurnoModel
from Models.metodo_pago_model import MetodoPagoModel
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.venta_model import VentaModel


class CajaQuerys(Querys):
    """ Consultas de caja: la caja de la terminal, el turno abierto y el dinero del turno por método """

    def caja_de_terminal(self) -> CajaModel:
        exigir_terminal(self.ctx)
        caja_id = (self.ctx.get("terminal") or {}).get("caja_id")
        if not caja_id:
            raise CustomException("Esta terminal no está asignada a una caja. Asígnala en Configuración → Terminales.", 409)
        caja = self.scoped(CajaModel).filter(CajaModel.id == caja_id).first()
        if not caja or not caja.activo:
            raise CustomException("La caja de esta terminal está inactiva.", 409)
        return caja

    def turno_abierto_de_usuario(self, usuario_id=None, lock=False) -> TurnoModel:
        query = self.scoped(TurnoModel).filter(TurnoModel.usuario_id == (usuario_id or self.usuario_id), TurnoModel.estado == "abierto")
        if lock:
            query = query.with_for_update()
        return query.first()

    def turno_abierto_de_caja(self, caja_id) -> TurnoModel:
        return self.scoped(TurnoModel).filter(TurnoModel.caja_id == caja_id, TurnoModel.estado == "abierto").first()

    def turno_para_vender(self, caja) -> TurnoModel:
        """ Sin turno abierto del cajero en ESTA caja no se vende (RN-TUR-01) """
        turno = self.turno_abierto_de_usuario(lock=True)
        if not turno:
            raise CustomException("Abre tu turno antes de cobrar.", 409, {"codigo": "sin_turno"})
        if turno.caja_id != caja.id:
            raise CustomException("Tu turno está abierto en otra caja: ciérralo allá o cobra desde esa caja.", 409, {"codigo": "turno_otra_caja"})
        return turno

    def metodos(self, solo_activos=True) -> list:
        query = self.scoped(MetodoPagoModel)
        if solo_activos:
            query = query.filter(MetodoPagoModel.activo.is_(True))
        return query.order_by(MetodoPagoModel.orden, MetodoPagoModel.nombre).all()

    def efectivo(self) -> MetodoPagoModel:
        metodo = self.scoped(MetodoPagoModel).filter(MetodoPagoModel.tipo == "efectivo", MetodoPagoModel.activo.is_(True)).order_by(
            MetodoPagoModel.orden).first()
        if not metodo:
            raise CustomException("Activa el método de pago Efectivo en Configuración → Métodos de pago.", 409)
        return metodo

    def metodo(self, metodo_pago_id) -> MetodoPagoModel:
        metodo = self.scoped(MetodoPagoModel).filter(MetodoPagoModel.id == como_uuid(metodo_pago_id)).first()
        if not metodo or not metodo.activo:
            raise CustomException("El método de pago no existe o está inactivo.")
        return metodo

    def dinero_por_metodo(self, turno_id) -> dict:
        """ {metodo_pago_id: {tipo_movimiento: suma}} del turno """
        filas = self.db.query(MovimientoCajaModel.metodo_pago_id, MovimientoCajaModel.tipo, func.sum(MovimientoCajaModel.valor),
                              func.count()).filter(MovimientoCajaModel.empresa_id == self.empresa_id, MovimientoCajaModel.turno_id == turno_id
                                                   ).group_by(MovimientoCajaModel.metodo_pago_id, MovimientoCajaModel.tipo).all()
        resultado = {}
        for metodo_id, tipo, suma, cuenta in filas:
            resultado.setdefault(metodo_id, {})[tipo] = {"valor": int(suma or 0), "cantidad": cuenta}
        return resultado

    def ventas_abiertas(self, caja_id, estados=("borrador", "en_espera")):
        return self.scoped(VentaModel).filter(VentaModel.caja_id == caja_id, VentaModel.estado.in_(estados)).order_by(
            VentaModel.actualizado_en.desc()).all()
