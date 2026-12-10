"""
Servicio único de inventario (F1-04 §2). Ningún módulo escribe en `existencia` ni en `movimiento_inventario` por su cuenta.

- Todo en unidades mínimas; la conversión desde la presentación se hace al entrar al servicio.
- La existencia se actualiza en la misma transacción que el movimiento (RG-09).
- Cajas abiertas (§5): con la caja de factor F, `unidades_caja_abierta = unidades mod F` siempre (invariante). El valor
  del modelo está en la regla de asignación: las cajas completas salen solo de cajas cerradas y las sueltas salen
  primero de una caja ya abierta; después se abre la del lote que vence primero (FEFO).
- Concurrencia (§7): antes de asignar se bloquean las filas de existencia del producto en la sede, en orden fijo,
  con lock_timeout de 3 s. Nunca se descuenta dos veces la misma unidad ni queda existencia negativa.
- Costo promedio ponderado por producto y sede en milésimas de peso (§8).
"""
from datetime import date
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from Utils.tools import CustomException, now, nuevo_id, fecha_local, clean_text
from Utils.parametros import parametro
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.lote_model import LoteModel, SIN_LOTE
from Models.ubicacion_model import UbicacionModel
from Models.existencia_model import ExistenciaModel
from Models.movimiento_inventario_model import MovimientoInventarioModel
from Models.costo_promedio_model import CostoPromedioModel

TIPOS_ENTRADA = {"carga_inicial", "compra", "devolucion_venta", "traslado_entrada", "ajuste_positivo", "anulacion"}
TIPOS_SALIDA = {"venta", "devolucion_proveedor", "traslado_salida", "ajuste_negativo", "merma"}


def formato(unidades: int, factor: int = None, unidad: str = "u") -> str:
    """ "8 cajas + 4 u", "2 cajas", "18 u", "Agotado" (sistema de diseño 7.7) """
    if not unidades:
        return "Agotado"
    if unidades < 0:
        return f"{unidades} u"
    if not factor or factor <= 1:
        return f"{unidades} u"
    cajas, sueltas = divmod(unidades, factor)
    partes = []
    if cajas:
        partes.append(f"{cajas} caja{'s' if cajas != 1 else ''}")
    if sueltas:
        partes.append(f"{sueltas} u")
    return " + ".join(partes)


def estado_lote(vence: date, semaforo: dict, hoy: date = None) -> str:
    """ RN-INV-03: vencido · rojo · ambar · verde (sin fecha = verde) """
    if not vence:
        return "verde"
    hoy = hoy or fecha_local()
    dias = (vence - hoy).days
    if dias < 0:
        return "vencido"
    if dias <= int(semaforo.get("rojo_dias", 30)):
        return "rojo"
    if dias <= int(semaforo.get("ambar_dias", 90)):
        return "ambar"
    return "verde"


class ServicioInventario:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]

    # ---------- Datos del producto ----------

    def producto(self, producto_id, lock=False) -> ProductoModel:
        query = self.db.query(ProductoModel).filter(ProductoModel.id == producto_id, ProductoModel.empresa_id == self.empresa_id)
        producto = query.first()
        if not producto:
            raise CustomException("El producto no existe.", 404)
        if producto.tipo == "servicio":
            raise CustomException(f"«{producto.nombre}» es un servicio: no tiene inventario.")
        return producto

    def factor_caja(self, producto) -> int:
        """ F: factor de la presentación cerrada si el producto es fraccionable; si no, None """
        if not producto.fraccionable or not producto.presentacion_cerrada_id:
            return None
        presentacion = self.db.get(PresentacionModel, producto.presentacion_cerrada_id)
        return presentacion.factor_unidades if presentacion else None

    def factor_mostrar(self, producto) -> int:
        """ Para mostrar "cajas + u": la caja cerrada o, si no es fraccionable, la mayor presentación de venta """
        f = self.factor_caja(producto)
        if f:
            return f
        mayor = self.db.query(PresentacionModel.factor_unidades).filter(
            PresentacionModel.producto_id == producto.id, PresentacionModel.activo.is_(True), PresentacionModel.es_venta.is_(True)
        ).order_by(PresentacionModel.factor_unidades.desc()).first()
        return mayor[0] if mayor else 1

    def a_unidades(self, producto, presentacion_id=None, cantidad=None, cajas=None, sueltas=None):
        """ Cantidad en unidades mínimas: por presentación (cantidad × factor) o "cajas + sueltas" """
        if presentacion_id:
            presentacion = self.db.query(PresentacionModel).filter(PresentacionModel.id == presentacion_id,
                                                                   PresentacionModel.producto_id == producto.id).first()
            if not presentacion:
                raise CustomException("La presentación no es de este producto.")
            return int(cantidad) * presentacion.factor_unidades, presentacion.factor_unidades
        if cantidad not in (None, "") and cajas in (None, "") and sueltas in (None, ""):
            return int(cantidad), None
        f = self.factor_mostrar(producto)
        return int(cajas or 0) * f + int(sueltas or 0), None

    # ---------- Lotes y ubicaciones ----------

    def lote(self, producto, numero: str = None, vence: date = None) -> LoteModel:
        """ RN-INV-01 y 02: (producto, número, vencimiento); sin manejo de lote, el lote técnico SIN-LOTE """
        if not producto.maneja_lote:
            numero, vence = SIN_LOTE, None
        else:
            numero = clean_text(numero)
            if not numero or not vence:
                raise CustomException(f"«{producto.nombre}» maneja lote: indica número de lote y vencimiento.")
            numero = numero.upper()
        lote = self.db.query(LoteModel).filter(LoteModel.producto_id == producto.id, LoteModel.numero == numero,
                                               LoteModel.vence_en.is_(None) if vence is None else LoteModel.vence_en == vence).first()
        if lote:
            return lote
        lote = LoteModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "producto_id": producto.id, "numero": numero, "vence_en": vence})
        self.db.add(lote)
        self.db.flush()
        return lote

    def mismo_numero_otra_fecha(self, producto, numero: str, vence: date) -> bool:
        """ Mismo número de lote con otra fecha: suele ser un error de digitación, se avisa (RN-INV-01) """
        return self.db.query(LoteModel).filter(LoteModel.producto_id == producto.id, LoteModel.numero == (numero or "").upper(),
                                               LoteModel.vence_en != vence).first() is not None

    def ubicacion(self, ubicacion_id) -> UbicacionModel:
        ubicacion = self.db.query(UbicacionModel).filter(UbicacionModel.id == ubicacion_id, UbicacionModel.empresa_id == self.empresa_id).first()
        if not ubicacion:
            raise CustomException("La ubicación no existe.", 404)
        return ubicacion

    def validar_destino(self, producto, ubicacion):
        """ Solo las hojas guardan existencias; RN-UBI-02: refrigerados a refrigerado y controlados a control especial.
            Cuarentena y devoluciones reciben todo: ahí van los vencidos y los averiados de cualquier condición (ADR-022) """
        if not ubicacion.activo:
            raise CustomException(f"La ubicación {ubicacion.codigo} está inactiva.")
        if self.db.query(UbicacionModel).filter(UbicacionModel.padre_id == ubicacion.id, UbicacionModel.activo.is_(True)).first():
            raise CustomException(f"{ubicacion.nombre} tiene ubicaciones adentro: elige la vitrina, estante o nivel exacto.")
        if ubicacion.condicion in ("cuarentena", "devoluciones"):
            return
        if producto.refrigerado and ubicacion.condicion != "refrigerado":
            raise CustomException(f"«{producto.nombre}» es refrigerado: solo puede ir a una ubicación refrigerada, no a {ubicacion.nombre}.")
        if producto.tipo_venta == "controlado" and ubicacion.condicion != "control_especial":
            raise CustomException(f"«{producto.nombre}» es controlado: solo puede ir a una ubicación de control especial.")

    # ---------- Bloqueo y existencia ----------

    def bloquear(self, producto_id, sede_id):
        """ §7: filas de existencia del producto en la sede, en orden fijo, con espera máxima de 3 s """
        self.db.execute(text("SET LOCAL lock_timeout = '3s'"))
        try:
            return self.db.query(ExistenciaModel).filter(
                ExistenciaModel.empresa_id == self.empresa_id, ExistenciaModel.sede_id == sede_id, ExistenciaModel.producto_id == producto_id
            ).order_by(ExistenciaModel.lote_id, ExistenciaModel.ubicacion_id).with_for_update().all()
        except OperationalError:
            self.db.rollback()
            raise CustomException("Otra caja está moviendo este producto en este momento. Intenta de nuevo en unos segundos.", 409)

    def existencia(self, lote, ubicacion, producto) -> ExistenciaModel:
        self.db.execute(text("INSERT INTO existencia (empresa_id, lote_id, ubicacion_id, producto_id, sede_id, unidades, unidades_caja_abierta, "
                             "version, actualizado_en) VALUES (:e, :l, :u, :p, :s, 0, 0, 0, now()) ON CONFLICT DO NOTHING"),
                        {"e": self.empresa_id, "l": lote.id, "u": ubicacion.id, "p": producto.id, "s": ubicacion.sede_id})
        return self.db.query(ExistenciaModel).filter(ExistenciaModel.lote_id == lote.id,
                                                     ExistenciaModel.ubicacion_id == ubicacion.id).with_for_update().populate_existing().one()

    def aplicar(self, existencia, producto, unidades: int, tipo: str, documento_tipo: str, documento_id, motivo=None,
                costo_milesimas=None, permitir_negativo=False, origen_id=None) -> MovimientoInventarioModel:
        """ Escribe el movimiento y actualiza la existencia. La caja abierta se recalcula por el invariante """
        if unidades == 0:
            raise CustomException("La cantidad no puede ser cero.")
        nuevas = existencia.unidades + unidades
        if nuevas < 0 and not permitir_negativo:
            raise CustomException(f"No hay existencia suficiente de «{producto.nombre}».")
        f = self.factor_caja(producto)
        abierta = nuevas % f if (f and nuevas > 0) else 0
        delta = abierta - existencia.unidades_caja_abierta
        movimiento = MovimientoInventarioModel({
            "id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": existencia.sede_id, "producto_id": producto.id,
            "lote_id": existencia.lote_id, "ubicacion_id": existencia.ubicacion_id, "tipo": tipo, "unidades": unidades,
            "delta_caja_abierta": delta, "costo_unitario_milesimas": costo_milesimas, "documento_tipo": documento_tipo,
            "documento_id": documento_id, "movimiento_origen_id": origen_id, "motivo": motivo, "usuario_id": self.ctx["usuario_id"],
            "terminal_id": self.ctx.get("terminal_id"),
            "ocurrido_en": now()})
        self.db.add(movimiento)
        existencia.unidades = nuevas
        existencia.unidades_caja_abierta = abierta
        existencia.version += 1
        existencia.actualizado_en = now()
        self.db.flush()
        return movimiento

    # ---------- Costo promedio (§8) ----------

    def costo(self, producto_id, sede_id):
        fila = self.db.query(CostoPromedioModel).filter(CostoPromedioModel.sede_id == sede_id, CostoPromedioModel.producto_id == producto_id).first()
        return fila.costo_unitario_milesimas if fila else None

    def actualizar_costo(self, producto, sede_id, unidades_entrada: int, costo_entrada: int):
        """ nuevo = (costo_actual × unidades_actuales + costo_entrada × unidades_entrada) / (unidades_actuales + unidades_entrada) """
        actuales = self.db.execute(text("SELECT coalesce(sum(greatest(unidades, 0)), 0) FROM existencia WHERE sede_id = :s AND producto_id = :p"),
                                   {"s": sede_id, "p": producto.id}).scalar()
        fila = self.db.query(CostoPromedioModel).filter(CostoPromedioModel.sede_id == sede_id,
                                                        CostoPromedioModel.producto_id == producto.id).with_for_update().first()
        actual = fila.costo_unitario_milesimas if fila else 0
        base = actuales if fila else 0
        total = base + unidades_entrada
        nuevo = round((actual * base + costo_entrada * unidades_entrada) / total) if total > 0 else costo_entrada
        if fila:
            fila.costo_unitario_milesimas, fila.unidades_base, fila.actualizado_en = nuevo, total, now()
        else:
            self.db.add(CostoPromedioModel({"empresa_id": self.empresa_id, "sede_id": sede_id, "producto_id": producto.id,
                                            "costo_unitario_milesimas": nuevo, "unidades_base": total}))
        self.db.flush()
        return nuevo

    # ---------- Entradas ----------

    def registrar_entrada(self, producto, lote, ubicacion, unidades: int, tipo: str, documento_tipo: str, documento_id,
                          motivo=None, costo_milesimas=None, origen_id=None):
        """ Carga inicial, compra, ajuste positivo, devolución de venta, traslado (entrada) """
        if tipo not in TIPOS_ENTRADA:
            raise CustomException("Tipo de entrada no válido.")
        if unidades <= 0:
            raise CustomException("La cantidad que entra debe ser mayor que cero.")
        self.validar_destino(producto, ubicacion)
        self.bloquear(producto.id, ubicacion.sede_id)
        # Con costo, entra al promedio de la sede (también al recibir un traslado de otra sede: el costo viaja con la mercancía).
        # Los traslados dentro de la sede no pasan por aquí: no mueven el promedio
        if costo_milesimas is not None:
            self.actualizar_costo(producto, ubicacion.sede_id, unidades, costo_milesimas)
        else:
            costo_milesimas = self.costo(producto.id, ubicacion.sede_id)
        existencia = self.existencia(lote, ubicacion, producto)
        return self.aplicar(existencia, producto, unidades, tipo, documento_tipo, documento_id, motivo, costo_milesimas, origen_id=origen_id)

    # ---------- Salidas (§5 y §6) ----------

    def candidatos(self, producto, sede_id, lote_preferido=None, ubicacion_preferida=None, incluir_no_vendibles=False):
        """ Existencias desde las que se puede sacar, en orden FEFO con lote y ubicación preferidos primero """
        filas = self.bloquear(producto.id, sede_id)
        hoy = fecha_local()
        lotes = {lote.id: lote for lote in self.db.query(LoteModel).filter(LoteModel.id.in_([f.lote_id for f in filas])).all()} if filas else {}
        ubicaciones = {u.id: u for u in self.db.query(UbicacionModel).filter(UbicacionModel.id.in_([f.ubicacion_id for f in filas])).all()} if filas else {}
        lista = []
        for fila in filas:
            lote, ubicacion = lotes[fila.lote_id], ubicaciones[fila.ubicacion_id]
            if fila.unidades <= 0 or not ubicacion.activo:
                continue
            if not incluir_no_vendibles and (not ubicacion.vendible or (lote.vence_en and lote.vence_en < hoy)):
                continue
            lista.append((fila, lote, ubicacion))
        lista.sort(key=lambda x: (
            x[1].id != lote_preferido, x[2].id != ubicacion_preferida,
            x[1].vence_en is None, x[1].vence_en or date.max, x[2].prioridad_venta, x[1].creado_en,
        ))
        return lista

    def asignar_salida(self, producto, sede_id, unidades: int, por_caja=False, lote_preferido=None, ubicacion_preferida=None,
                       incluir_no_vendibles=False, permitir_faltante=False):
        """ Calcula de dónde sale (sin escribir): [(existencia, lote, ubicacion, unidades)].
            permitir_faltante: venta hecha sin conexión que ya ocurrió (15.5): lo que no alcance sale del primer lote y queda
            en negativo; self.faltante dice cuántas unidades faltaron para la alerta de inconsistencia """
        if unidades <= 0:
            raise CustomException("La cantidad que sale debe ser mayor que cero.")
        f = self.factor_caja(producto)
        candidatos = self.candidatos(producto, sede_id, lote_preferido, ubicacion_preferida, incluir_no_vendibles)
        tomado = {}

        def tomar(c, cantidad):
            if cantidad > 0:
                tomado[(c[0].lote_id, c[0].ubicacion_id)] = (c, tomado.get((c[0].lote_id, c[0].ubicacion_id), (c, 0))[1] + cantidad)

        if f and por_caja and unidades % f == 0:
            # §5.2: cajas completas solo de cajas cerradas; nunca se completan con sueltas
            cajas = unidades // f
            for c in candidatos:
                cerradas = (c[0].unidades - c[0].unidades_caja_abierta) // f
                usar = min(cerradas, cajas)
                tomar(c, usar * f)
                cajas -= usar
                if not cajas:
                    break
            pendiente = cajas * f
        elif f:
            # §5.3: primero lo suelto de cajas ya abiertas (FEFO); luego se abren cajas, también por FEFO
            pendiente = unidades
            for c in candidatos:
                usar = min(c[0].unidades_caja_abierta, pendiente)
                tomar(c, usar)
                pendiente -= usar
                if not pendiente:
                    break
            for c in candidatos:
                if not pendiente:
                    break
                # El primer paso solo tomó de la caja abierta: las cerradas siguen intactas
                cerradas = (c[0].unidades - c[0].unidades_caja_abierta) // f
                usar = min(cerradas * f, pendiente)
                tomar(c, usar)
                pendiente -= usar
        else:
            pendiente = unidades
            for c in candidatos:
                usar = min(c[0].unidades, pendiente)
                tomar(c, usar)
                pendiente -= usar
                if not pendiente:
                    break

        self.faltante = 0
        if pendiente > 0 and permitir_faltante:
            destino = candidatos[0] if candidatos else self.existencia_cualquiera(producto, sede_id)
            if destino:
                tomar(destino, pendiente)
                self.faltante, pendiente = pendiente, 0
        if pendiente > 0:
            total = sum(c[0].unidades for c in candidatos)
            if f:
                cerradas = sum((c[0].unidades - c[0].unidades_caja_abierta) // f for c in candidatos)
                sueltas = sum(c[0].unidades_caja_abierta for c in candidatos)
                hay = f"{cerradas} caja{'s' if cerradas != 1 else ''} cerrada{'s' if cerradas != 1 else ''} + {sueltas} u"
            else:
                hay = formato(total, self.factor_mostrar(producto))
            raise CustomException(f"No hay suficiente «{producto.nombre}» para vender: solo hay {hay}.", 409,
                                  {"codigo": "existencia_insuficiente", "disponible": total})
        return [(c[0], c[1], c[2], cantidad) for c, cantidad in tomado.values()]

    def existencia_cualquiera(self, producto, sede_id):
        """ Para un faltante: la existencia más reciente del producto en la sede aunque esté en cero (lote y ubicación conocidos) """
        filas = [f for f in self.bloquear(producto.id, sede_id)]
        if not filas:
            return None
        fila = max(filas, key=lambda f: (f.unidades, f.actualizado_en))
        return (fila, self.db.get(LoteModel, fila.lote_id), self.db.get(UbicacionModel, fila.ubicacion_id))

    def registrar_salida(self, producto, asignaciones, tipo: str, documento_tipo: str, documento_id, motivo=None, permitir_negativo=False):
        if tipo not in TIPOS_SALIDA:
            raise CustomException("Tipo de salida no válido.")
        movimientos = []
        for existencia, _, ubicacion, cantidad in sorted(asignaciones, key=lambda a: (a[0].lote_id, a[0].ubicacion_id)):
            costo = self.costo(producto.id, ubicacion.sede_id)
            movimientos.append(self.aplicar(existencia, producto, -cantidad, tipo, documento_tipo, documento_id, motivo, costo,
                                            permitir_negativo=permitir_negativo))
        return movimientos

    def salida_de(self, producto, lote, ubicacion, unidades: int, tipo: str, documento_tipo: str, documento_id, motivo=None):
        """ Salida de un lote y una ubicación concretos (ajuste negativo, merma, diferencia de conteo): no aplica FEFO """
        if tipo not in TIPOS_SALIDA:
            raise CustomException("Tipo de salida no válido.")
        filas = self.bloquear(producto.id, ubicacion.sede_id)
        existencia = next((f for f in filas if f.lote_id == lote.id and f.ubicacion_id == ubicacion.id), None)
        disponible = existencia.unidades if existencia else 0
        if unidades <= 0:
            raise CustomException("La cantidad debe ser mayor que cero.")
        if disponible < unidades:
            raise CustomException(f"En {ubicacion.nombre} solo hay {formato(disponible, self.factor_mostrar(producto))} del lote {lote.numero} "
                                  f"de «{producto.nombre}».", 409)
        return self.aplicar(existencia, producto, -unidades, tipo, documento_tipo, documento_id, motivo, self.costo(producto.id, ubicacion.sede_id))

    # ---------- Traslados ----------

    def trasladar(self, producto, lote, origen, destino, unidades: int, documento_id, motivo=None, en_transito=False):
        """ Salida del origen y entrada al destino, mismo lote. Entre sedes la entrada espera a la recepción """
        if origen.id == destino.id:
            raise CustomException("El origen y el destino son la misma ubicación.")
        self.validar_destino(producto, destino)
        filas = self.bloquear(producto.id, origen.sede_id)
        existencia = next((f for f in filas if f.lote_id == lote.id and f.ubicacion_id == origen.id), None)
        if not existencia or existencia.unidades < unidades:
            disponible = existencia.unidades if existencia else 0
            raise CustomException(f"En {origen.nombre} solo hay {formato(disponible, self.factor_mostrar(producto))} del lote {lote.numero}.")
        costo = self.costo(producto.id, origen.sede_id)
        salida = self.aplicar(existencia, producto, -unidades, "traslado_salida", "traslado", documento_id, motivo, costo)
        if en_transito:
            return salida, None
        if destino.sede_id != origen.sede_id:
            self.bloquear(producto.id, destino.sede_id)
        llegada = self.existencia(lote, destino, producto)
        entrada = self.aplicar(llegada, producto, unidades, "traslado_entrada", "traslado", documento_id, motivo, costo)
        return salida, entrada
