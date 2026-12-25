from datetime import datetime, time
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, fecha_local, now, DEFAULT_TIMEZONE
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.promociones import promociones_vigentes
from Utils.formulas import parametros_de as parametros_formula
from Utils.inventario import estado_lote
from Utils.facturacion import modo_de, topes, LEYENDA_BASICO
from Querys.caja import CajaQuerys
from Querys.catalogo import CatalogoQuerys
from Models.caja_model import CajaModel
from Models.sede_model import SedeModel
from Models.usuario_model import UsuarioModel
from Models.usuario_sede_model import UsuarioSedeModel
from Models.lista_precios_model import ListaPreciosModel
from Models.producto_model import ProductoModel
from Models.categoria_model import CategoriaModel
from Models.laboratorio_model import LaboratorioModel
from Models.impuesto_model import ImpuestoModel
from Models.ubicacion_model import UbicacionModel
from Models.venta_model import VentaModel


class Caja:
    """ Datos que la pantalla de caja necesita al abrir (09-caja §9.1 y §9.7): el contexto del puesto (caja, turno, métodos,
        modo de facturación y tope) y el catálogo de la sede para buscar en el navegador sin ir al servidor en cada tecla.
        Nada de esto escribe: vender y cobrar siguen en /venta y /turno """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)

    # ---------- Contexto del puesto ----------

    def contexto(self, data: dict):
        empresa_id = self.ctx["empresa_id"]
        terminal = self.ctx.get("terminal") or {}
        autorizada = bool(self.ctx.get("terminal_verificada"))
        caja = self.querys.scoped(CajaModel).filter(CajaModel.id == terminal.get("caja_id")).first() if autorizada and terminal.get("caja_id") else None
        if caja and not caja.activo:
            caja = None
        sede_id = caja.sede_id if caja else self.sede_sin_caja()
        sede = self.db.get(SedeModel, sede_id) if sede_id else None
        usuario = self.db.get(UsuarioModel, self.ctx["usuario_id"])
        turno = self.querys.turno_abierto_de_usuario()
        estado_turno = None
        if turno:
            estado_turno = {"id": turno.id, "abierto_en": turno.abierto_en, "base": turno.base, "caja_id": turno.caja_id,
                            "en_esta_caja": bool(caja and turno.caja_id == caja.id)}
        ocupada_por = None
        if caja:
            otro = self.querys.turno_abierto_de_caja(caja.id)
            if otro and otro.usuario_id != self.ctx["usuario_id"]:
                ocupante = self.db.get(UsuarioModel, otro.usuario_id)
                ocupada_por = ocupante.nombre if ocupante else "otro usuario"
        modo = modo_de(self.db, empresa_id)
        tp = topes(self.db, empresa_id)
        borrador = None
        en_espera = 0
        if caja:
            abiertas = self.querys.ventas_abiertas(caja.id)
            en_espera = sum(1 for v in abiertas if v.estado == "en_espera")
            propio = next((v for v in abiertas if v.estado == "borrador" and v.usuario_id == self.ctx["usuario_id"]), None)
            if propio and (propio.carrito or {}).get("lineas"):
                borrador = {"id": propio.id, "carrito": propio.carrito, "actualizado_en": propio.actualizado_en}
        mezcla = parametro(self.db, empresa_id, "precio_cantidades_mixtas") or {}
        return self.tools.output(200, "Contexto de la caja.", {
            "terminal": {"autorizada": autorizada, "id": terminal.get("id"), "nombre": terminal.get("nombre"), "con_caja": bool(caja),
                         "tipo": terminal.get("tipo") or "pc"},
            "caja": {"id": caja.id, "nombre": caja.nombre, "base_defecto": caja.base_defecto, "ocupada_por": ocupada_por} if caja else None,
            "sede": {"id": sede.id, "nombre": sede.nombre} if sede else None,
            "usuario": {"id": usuario.id, "nombre": usuario.nombre},
            "turno": estado_turno,
            "metodos": [{"id": m.id, "nombre": m.nombre, "tipo": m.tipo, "requiere_referencia": m.requiere_referencia}
                        for m in self.querys.metodos()],
            "facturacion": {"modo": modo, **tp, "leyenda": LEYENDA_BASICO if modo == "basico" else None,
                            # Barra superior: documentos sin transmitir y tiempo restante (solo en los modos con DIAN, F2-00 §6.2)
                            "contingencia": self.contingencia() if modo != "basico" else None},
            "parametros": {
                "precio_cantidades_mixtas": mezcla.get("modo", "optimizar"),
                "descuento_manual_umbral_pct": int((parametro(self.db, empresa_id, "descuento_manual_umbral_pct") or {}).get("valor", 0)),
                "semaforo": parametro(self.db, empresa_id, "semaforo_vencimiento", defecto={"rojo_dias": 30, "ambar_dias": 90}),
                "comprobante_canal": (parametro(self.db, empresa_id, "comprobante_defecto") or {}).get("canal", "impreso"),
                "ventas_espera_max": int((parametro(self.db, empresa_id, "ventas_espera_max") or {}).get("valor", 10)),
                # RN-PRM-06: aviso si el lote en liquidación vence antes de lo que dura un tratamiento crónico
                "tratamiento_cronico_dias": int((parametro(self.db, empresa_id, "tratamiento_cronico_dias",
                                                           defecto=PARAMETROS_EMPRESA["tratamiento_cronico_dias"]) or {}).get("valor", 30)),
                "formula": parametros_formula(self.db, empresa_id),
                "credito_interes": bool((parametro(self.db, empresa_id, "credito_interes") or {}).get("activo")),
            },
            "denominaciones": parametro(self.db, empresa_id, "denominaciones", defecto=[]),
            "listas": [{"id": l.id, "nombre": l.nombre, "defecto": l.defecto} for l in self.querys.scoped(ListaPreciosModel).filter(
                ListaPreciosModel.activo.is_(True)).order_by(ListaPreciosModel.defecto.desc(), ListaPreciosModel.nombre).all()],
            "vendedores": self.vendedores(sede_id),
            "en_espera": en_espera,
            "borrador": borrador,
        })

    def sede_sin_caja(self):
        sedes = self.ctx.get("sedes") or []
        return sedes[0]["id"] if sedes else None

    def vendedores(self, sede_id):
        """ Vendedor o asesor de la venta (base de comisiones): usuarios activos de la sede que no son de solo lectura """
        if not sede_id:
            return []
        filas = self.db.query(UsuarioModel).join(UsuarioSedeModel, UsuarioSedeModel.usuario_id == UsuarioModel.id).filter(
            UsuarioModel.empresa_id == self.ctx["empresa_id"], UsuarioSedeModel.sede_id == sede_id, UsuarioModel.activo.is_(True),
            UsuarioModel.es_solo_lectura.is_(False)).order_by(UsuarioModel.nombre).all()
        return [{"id": u.id, "nombre": u.nombre} for u in filas]

    # ---------- Catálogo de la sede para la búsqueda local ----------

    def catalogo(self, data: dict):
        """ Productos activos con presentaciones de venta, códigos, precios por lista, impuesto y existencias vendibles por lote
            y ubicación en la sede (orden FEFO, sin lotes vencidos ni ubicaciones de cuarentena o devoluciones).
            La caja calcula con esto el lote sugerido y lo que queda; la asignación definitiva es del servidor al finalizar """
        empresa_id = self.ctx["empresa_id"]
        caja_id = (self.ctx.get("terminal") or {}).get("caja_id") if self.ctx.get("terminal_verificada") else None
        caja = self.db.get(CajaModel, caja_id) if caja_id else None
        sede_id = caja.sede_id if caja and caja.empresa_id == empresa_id else self.sede_sin_caja()
        if not sede_id:
            raise CustomException("Tu usuario no tiene sede asignada.", 409)
        cq = CatalogoQuerys(self.db, self.ctx)
        productos = cq.scoped(ProductoModel).filter(ProductoModel.activo.is_(True)).order_by(ProductoModel.nombre).all()
        ids = [p.id for p in productos]
        presentaciones = cq.presentaciones(ids)
        venta_ids = [x.id for lista in presentaciones.values() for x in lista if x.es_venta]
        codigos = cq.codigos(venta_ids)
        especiales = cq.precios_lista(venta_ids)
        principios = cq.principios_de(ids)
        fotos = cq.fotos_principales(ids)
        categorias = {c.id: c for c in cq.scoped(CategoriaModel).all()}
        laboratorios = {l.id: l.nombre for l in cq.scoped(LaboratorioModel).all()}
        impuestos = {i.id: i for i in cq.scoped(ImpuestoModel).all()}
        ubicaciones = {u.id: u for u in cq.scoped(UbicacionModel).filter(UbicacionModel.sede_id == sede_id).all()}
        semaforo = parametro(self.db, empresa_id, "semaforo_vencimiento", defecto={"rojo_dias": 30, "ambar_dias": 90})
        hoy = fecha_local()

        existencias = {}
        for fila in self.db.execute(text("""
                SELECT e.producto_id, e.lote_id, l.numero, l.vence_en, e.ubicacion_id, e.unidades, e.unidades_caja_abierta, l.creado_en
                FROM existencia e JOIN lote l ON l.id = e.lote_id JOIN ubicacion u ON u.id = e.ubicacion_id
                WHERE e.sede_id = :s AND e.unidades > 0 AND u.activo AND u.vendible AND (l.vence_en IS NULL OR l.vence_en >= :hoy)
                ORDER BY e.producto_id, l.vence_en NULLS LAST, u.prioridad_venta, l.creado_en"""), {"s": sede_id, "hoy": hoy}).all():
            ubicacion = ubicaciones.get(fila[4])
            existencias.setdefault(fila[0], []).append({
                "lote_id": fila[1], "lote": fila[2], "vence_en": fila[3], "estado": estado_lote(fila[3], semaforo, hoy),
                "ubicacion_id": fila[4], "ubicacion": ubicacion.nombre if ubicacion else None,
                "prioridad": ubicacion.prioridad_venta if ubicacion else 100, "unidades": fila[5], "caja_abierta": fila[6]})

        # "Más vendidos" del día en la sede (09-caja §9.3: se calcula solo)
        inicio = datetime.combine(hoy, time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
        vendidos = {fila[0]: int(fila[1]) for fila in self.db.execute(text("""
                SELECT vl.producto_id, SUM(vl.unidades) FROM venta_linea vl JOIN venta v ON v.id = vl.venta_id
                WHERE v.sede_id = :s AND v.finalizada_en >= :inicio GROUP BY vl.producto_id"""), {"s": sede_id, "inicio": inicio}).all()}

        resultado = []
        for p in productos:
            categoria = categorias.get(p.categoria_id)
            impuesto = impuestos.get(p.impuesto_id)
            de_venta = [x for x in presentaciones.get(p.id, []) if x.es_venta]
            if not de_venta:
                continue
            cerrada = next((x for x in de_venta if x.id == p.presentacion_cerrada_id), None)
            foto = fotos.get(p.id)
            resultado.append({
                "id": p.id, "nombre": p.nombre, "tipo": p.tipo,
                "categoria": categoria.nombre if categoria else None, "grupo": categoria.grupo if categoria else None,
                "laboratorio": laboratorios.get(p.laboratorio_id), "forma": p.forma_farmaceutica,
                # Para el motor de promociones de la caja (utils/promociones.js)
                "laboratorio_id": p.laboratorio_id, "categoria_id": p.categoria_id, "poblacion": p.poblacion_objetivo, "uso_cronico": p.uso_cronico,
                "principios": [f"{x['nombre']} {self.numero(x['valor'])} {x['unidad']}" for x in principios.get(p.id, [])],
                "tipo_venta": p.tipo_venta, "refrigerado": p.refrigerado, "maneja_lote": p.maneja_lote,
                "fraccionable": p.fraccionable and cerrada is not None, "unidad_minima": p.unidad_minima,
                "factor_caja": cerrada.factor_unidades if p.fraccionable and cerrada else None,
                "presentacion_cerrada_id": cerrada.id if cerrada else None,
                "impuesto": {"nombre": impuesto.nombre, "porcentaje_bp": impuesto.porcentaje_bp, "valor_fijo": impuesto.valor_fijo} if impuesto else None,
                "incluye_impuesto": p.precio_incluye_impuesto, "invima": p.registro_invima, "info_cliente": p.info_cliente,
                "firma": p.firma_equivalencia, "rapido": p.rapido, "minimo_u": p.minimo_u, "vendidos_hoy": vendidos.get(p.id, 0),
                "foto": (foto.miniatura_320 or foto.url) if foto else None, "miniatura": (foto.miniatura_96 or foto.url) if foto else None,
                "ubicacion_defecto": ubicaciones[p.ubicacion_defecto_id].nombre if p.ubicacion_defecto_id in ubicaciones else None,
                "presentaciones": [{
                    "id": x.id, "nombre": x.nombre, "factor": x.factor_unidades, "precio": x.precio_base, "precio_maximo": x.precio_maximo,
                    "precios": {str(k): v for k, v in especiales.get(x.id, {}).items()},
                    "codigos": [c.codigo for c in codigos.get(x.id, [])]} for x in de_venta],
                "existencias": existencias.get(p.id, []),
            })
        # Las promociones activas viajan con el catálogo: sin conexión la caja las sigue aplicando (ADR-032)
        promociones = promociones_vigentes(self.db, empresa_id, hoy)
        return self.tools.output_rapido(200, "Catálogo de la sede.", {"sede_id": sede_id, "generado_en": now(), "productos": resultado,
                                                                      "promociones": promociones})

    @staticmethod
    def numero(valor):
        texto = f"{valor:f}".rstrip("0").rstrip(".") if valor is not None else ""
        return texto.replace(".", ",")

    def contingencia(self):
        from Class.Facturacion import Facturacion
        return Facturacion(self.db, self.ctx).calcular_alertas()["contingencia"]

    # ---------- Venta perdida (F2-01 §2.4) ----------

    def venta_perdida(self, data: dict):
        """ El cliente pidió algo que no había (o no alcanzaba): queda para compras y reportes. No toca inventario """
        from Models.venta_perdida_model import VentaPerdidaModel
        from Models.presentacion_model import PresentacionModel
        from Utils.tools import nuevo_id, como_uuid
        caja = self.querys.caja_de_terminal()
        producto = self.querys.get_own(ProductoModel, data["producto_id"], "producto")
        presentacion = None
        if data.get("presentacion_id"):
            presentacion = self.querys.get_own(PresentacionModel, data["presentacion_id"], "presentación")
            if presentacion.producto_id != producto.id:
                raise CustomException("La presentación no es de ese producto.")
        equivalente = self.querys.get_own(ProductoModel, data["equivalente_id"], "equivalente") if data.get("equivalente_id") else None
        if data["resultado"] == "equivalente" and not equivalente:
            raise CustomException("Indica el equivalente que se llevó.")
        unidades = int(data.get("cantidad") or 1) * (presentacion.factor_unidades if presentacion else 1)
        fila = VentaPerdidaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": caja.sede_id, "caja_id": caja.id,
                                  "producto_id": producto.id, "presentacion_id": presentacion.id if presentacion else None,
                                  "unidades": unidades, "resultado": data["resultado"], "equivalente_id": equivalente.id if equivalente else None,
                                  "usuario_id": self.ctx["usuario_id"]})
        self.db.add(fila)
        self.db.commit()
        return self.tools.output(201, "Venta perdida registrada.", {"id": fila.id, "unidades": unidades})

    # ---------- Números para vender sin conexión (F2-00 §8) ----------

    def reservar_numeracion(self, data: dict):
        from Utils import bloques
        caja = self.querys.caja_de_terminal()
        modo = modo_de(self.db, self.ctx["empresa_id"])
        reservas = bloques.reservar(self.db, self.ctx, caja, modo)
        self.db.commit()
        return self.tools.output(200, "Números reservados para trabajar sin conexión.", {"modo": modo, "reservas": reservas})
