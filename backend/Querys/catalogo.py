from sqlalchemy import func, or_, and_, exists, select
from Querys.base import Querys
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.codigo_barras_model import CodigoBarrasModel
from Models.producto_principio_model import ProductoPrincipioModel
from Models.principio_activo_model import PrincipioActivoModel
from Models.categoria_model import CategoriaModel, GRUPOS_MEDICAMENTO
from Models.laboratorio_model import LaboratorioModel
from Models.foto_producto_model import FotoProductoModel
from Models.lista_precios_model import ListaPreciosModel
from Models.precio_lista_model import PrecioListaModel
from Models.equivalencia_manual_model import EquivalenciaManualModel
from Models.secuencia_model import SecuenciaModel
from Utils.tools import clean_text, nuevo_id


class CatalogoQuerys(Querys):
    """ Consultas del catálogo de la empresa (F1-03) """

    # ---------- Auxiliares que se crean "ahí mismo" (RN-PRO-03) ----------

    def laboratorio(self, laboratorio_id=None, nombre=None):
        if laboratorio_id:
            return self.get_own(LaboratorioModel, laboratorio_id, "laboratorio")
        nombre = clean_text(nombre)
        if not nombre:
            return None
        existente = self.scoped(LaboratorioModel).filter(func.lower(LaboratorioModel.nombre) == nombre.lower()).first()
        if existente:
            return existente
        laboratorio = LaboratorioModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "nombre": nombre})
        self.db.add(laboratorio)
        self.db.flush()
        return laboratorio

    def principio(self, nombre: str):
        nombre = clean_text(nombre)
        existente = self.scoped(PrincipioActivoModel).filter(PrincipioActivoModel.nombre_normalizado == nombre.lower()).first()
        if existente:
            return existente
        principio = PrincipioActivoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "nombre": nombre})
        self.db.add(principio)
        self.db.flush()
        return principio

    def lista_defecto(self):
        return self.scoped(ListaPreciosModel).filter(ListaPreciosModel.defecto.is_(True)).first()

    # Consecutivo de la empresa con bloqueo de fila: dos cajeros a la vez no reciben el mismo código interno
    def siguiente(self, clave: str) -> int:
        fila = self.db.query(SecuenciaModel).filter(SecuenciaModel.empresa_id == self.empresa_id,
                                                     SecuenciaModel.clave == clave).with_for_update().first()
        if not fila:
            fila = SecuenciaModel({"empresa_id": self.empresa_id, "clave": clave, "valor": 0})
            self.db.add(fila)
        fila.valor += 1
        self.db.flush()
        return fila.valor

    # ---------- Producto ----------

    def presentaciones(self, producto_ids: list, solo_activas=True) -> dict:
        query = self.scoped(PresentacionModel).filter(PresentacionModel.producto_id.in_(producto_ids)) if producto_ids else None
        if query is None:
            return {}
        if solo_activas:
            query = query.filter(PresentacionModel.activo.is_(True))
        resultado = {}
        for p in query.order_by(PresentacionModel.factor_unidades.desc(), PresentacionModel.nombre).all():
            resultado.setdefault(p.producto_id, []).append(p)
        return resultado

    def codigos(self, presentacion_ids: list) -> dict:
        if not presentacion_ids:
            return {}
        resultado = {}
        for c in self.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.presentacion_id.in_(presentacion_ids),
                                                       CodigoBarrasModel.activo.is_(True)).order_by(CodigoBarrasModel.principal.desc()).all():
            resultado.setdefault(c.presentacion_id, []).append(c)
        return resultado

    def principios_de(self, producto_ids: list) -> dict:
        if not producto_ids:
            return {}
        filas = self.db.query(ProductoPrincipioModel, PrincipioActivoModel.nombre).join(
            PrincipioActivoModel, PrincipioActivoModel.id == ProductoPrincipioModel.principio_activo_id).filter(
            ProductoPrincipioModel.producto_id.in_(producto_ids)).order_by(PrincipioActivoModel.nombre).all()
        resultado = {}
        for fila, nombre in filas:
            resultado.setdefault(fila.producto_id, []).append({"nombre": nombre, "valor": fila.concentracion_valor,
                                                               "unidad": fila.concentracion_unidad})
        return resultado

    def fotos_principales(self, producto_ids: list) -> dict:
        if not producto_ids:
            return {}
        return {f.producto_id: f for f in self.scoped(FotoProductoModel).filter(
            FotoProductoModel.producto_id.in_(producto_ids), FotoProductoModel.principal.is_(True), FotoProductoModel.activo.is_(True)).all()}

    def codigo_existente(self, codigo: str):
        return self.scoped(CodigoBarrasModel).filter(CodigoBarrasModel.codigo == codigo).first()

    def precios_lista(self, presentacion_ids: list) -> dict:
        if not presentacion_ids:
            return {}
        resultado = {}
        for fila in self.scoped(PrecioListaModel).filter(PrecioListaModel.presentacion_id.in_(presentacion_ids)).all():
            resultado.setdefault(fila.presentacion_id, {})[fila.lista_precios_id] = fila.precio
        return resultado

    def buscar(self, filtros: dict):
        """ Productos según los filtros de la pantalla (F1-03 §9): nombre, principio activo o código """
        query = self.scoped(ProductoModel).outerjoin(CategoriaModel, CategoriaModel.id == ProductoModel.categoria_id)
        estado = filtros.get("estado") or "activos"
        if estado == "activos":
            query = query.filter(ProductoModel.activo.is_(True))
        elif estado == "inactivos":
            query = query.filter(ProductoModel.activo.is_(False))
        q = clean_text(filtros.get("q"))
        if q:
            patron = f"%{q}%"
            por_principio = exists().where(and_(
                ProductoPrincipioModel.producto_id == ProductoModel.id,
                ProductoPrincipioModel.principio_activo_id == PrincipioActivoModel.id,
                PrincipioActivoModel.nombre.ilike(patron)))
            por_codigo = exists().where(and_(
                CodigoBarrasModel.presentacion_id == PresentacionModel.id, PresentacionModel.producto_id == ProductoModel.id,
                CodigoBarrasModel.codigo == q.replace(" ", ""), CodigoBarrasModel.activo.is_(True)))
            query = query.filter(or_(ProductoModel.nombre.ilike(patron), ProductoModel.marca.ilike(patron), por_principio, por_codigo))
        filtro = filtros.get("filtro")
        if filtro in ("etico", "popular"):
            query = query.filter(CategoriaModel.grupo == filtro)
        elif filtro == "controlados":
            query = query.filter(ProductoModel.tipo_venta == "controlado")
        elif filtro == "refrigerados":
            query = query.filter(ProductoModel.refrigerado.is_(True))
        elif filtro == "sin_foto":
            query = query.filter(~self.con_foto())
        elif filtro == "sin_invima":
            query = query.filter(self.medicamento(), or_(ProductoModel.registro_invima.is_(None), ProductoModel.registro_invima == ""))
        elif filtro == "incompletos":
            query = query.filter(self.incompleto())
        if filtros.get("categoria_id"):
            query = query.filter(ProductoModel.categoria_id == filtros["categoria_id"])
        return query

    def con_foto(self):
        return exists().where(and_(FotoProductoModel.producto_id == ProductoModel.id, FotoProductoModel.activo.is_(True)))

    def medicamento(self):
        return or_(ProductoModel.categoria_id.in_(select(CategoriaModel.id).where(CategoriaModel.grupo.in_(GRUPOS_MEDICAMENTO))),
                   ProductoModel.tipo_venta != "libre")

    def incompleto(self):
        """ Datos incompletos: sin foto, sin precio en alguna presentación de venta, o medicamento sin INVIMA """
        sin_precio = exists().where(and_(PresentacionModel.producto_id == ProductoModel.id, PresentacionModel.activo.is_(True),
                                         PresentacionModel.es_venta.is_(True), PresentacionModel.precio_base.is_(None)))
        sin_invima = and_(self.medicamento(), or_(ProductoModel.registro_invima.is_(None), ProductoModel.registro_invima == ""))
        return and_(ProductoModel.tipo != "servicio", or_(~self.con_foto(), sin_precio, sin_invima))

    def conteos(self):
        base = self.scoped(ProductoModel).filter(ProductoModel.activo.is_(True))
        sin_invima = and_(self.medicamento(), or_(ProductoModel.registro_invima.is_(None), ProductoModel.registro_invima == ""))
        return {
            "total": self.scoped(ProductoModel).count(),
            "activos": base.count(),
            "sin_foto": base.filter(~self.con_foto(), ProductoModel.tipo != "servicio").count(),
            "sin_invima": base.filter(sin_invima).count(),
            "incompletos": base.filter(self.incompleto()).count(),
        }

    def equivalentes_automaticos(self, producto):
        if not producto.firma_equivalencia:
            return []
        return self.scoped(ProductoModel).filter(ProductoModel.firma_equivalencia == producto.firma_equivalencia,
                                                 ProductoModel.id != producto.id, ProductoModel.activo.is_(True)).all()

    def reglas_manuales(self, producto_id) -> dict:
        return {r.equivalente_id: r.tipo for r in self.scoped(EquivalenciaManualModel).filter(
            EquivalenciaManualModel.producto_id == producto_id).all()}
