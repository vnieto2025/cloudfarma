import re
from datetime import timedelta
from sqlalchemy import func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, fecha_local, to_local
from Utils.autorizacion import consumir
from Utils.parametros import parametro
from Utils.inventario import ServicioInventario
from Utils import idempotencia
from Utils.facturacion import crear_documento, NOMBRES, numero_visible, LEYENDA_BASICO
from Querys.caja import CajaQuerys
from Models.venta_model import VentaModel
from Models.venta_linea_model import VentaLineaModel
from Models.venta_linea_lote_model import VentaLineaLoteModel
from Models.pago_model import PagoModel
from Models.metodo_pago_model import MetodoPagoModel
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.documento_venta_model import DocumentoVentaModel
from Models.devolucion_model import DevolucionModel, MOTIVOS_DEVOLUCION
from Models.devolucion_linea_model import DevolucionLineaModel
from Models.producto_model import ProductoModel
from Models.presentacion_model import PresentacionModel
from Models.lote_model import LoteModel
from Models.ubicacion_model import UbicacionModel
from Models.caja_model import CajaModel
from Models.usuario_model import UsuarioModel
from Models.empresa_model import EmpresaModel
from Models.sede_model import SedeModel
from Models.metodo_pago_model import SIN_DINERO
from Models.credito_model import CreditoModel
from Utils.creditos import ServicioCreditos

# Documento de la devolución según el documento de la venta (F2-00 §7)
DOCUMENTO_DEVOLUCION = {"comprobante_interno": "devolucion_interna", "tiquete_pos": "nota_ajuste_pos", "factura": "nota_credito"}
SIN_LOTE = "SIN-LOTE"


class Devolucion:
    """ Devoluciones (Ctrl+D, F2-01 §7, boceto 08) y anulaciones (§8). La mercancía vuelve al mismo lote y ubicación de donde salió
        (apto) o entra y sale como merma (no apto); el dinero sale del turno abierto por los mismos medios (proporcional) o en
        efectivo; el documento depende del documento original. Todo en una transacción; nada de la venta se edita salvo su estado """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)

    # ---------- Parámetros ----------

    def plazo_dias(self) -> int:
        return int((parametro(self.db, self.ctx["empresa_id"], "devolucion_plazo_dias") or {}).get("valor", 30))

    # ---------- Buscar ----------

    def buscar(self, data: dict):
        """ Por el QR del comprobante (enlace o token), por número de documento (CV-01-12 o 12) o por id """
        texto = (clean_text(data.get("texto")) or "").strip()
        venta = None
        if data.get("venta_id"):
            venta = self.querys.get_own(VentaModel, data["venta_id"], "venta")
        elif texto:
            token = texto.rsplit("/c/", 1)[-1].split("?")[0] if "/c/" in texto else texto
            if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token):
                venta = self.querys.scoped(VentaModel).filter(VentaModel.token_publico == token).first()
            if not venta:
                venta = self.por_numero(texto)
        if not venta:
            raise CustomException("No encontramos esa venta. Escanee el QR del comprobante o escriba el número (p. ej. CV-01-12).", 404)
        if venta.estado not in ("finalizada", "con_devolucion", "anulada"):
            raise CustomException("Esa venta no está finalizada.", 409)
        return self.tools.output(200, "Venta.", self.detalle(venta))

    def por_numero(self, texto: str):
        m = re.fullmatch(r"(?:([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*?)-)?(\d+)", texto.replace(" ", ""))
        if not m:
            return None
        query = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.documento_origen_id.is_(None),
                                                                DocumentoVentaModel.numero == int(m.group(2)))
        if m.group(1):
            query = query.filter(func.upper(DocumentoVentaModel.prefijo) == m.group(1).upper())
        documentos = query.order_by(DocumentoVentaModel.creado_en.desc()).all()
        if not documentos:
            return None
        sedes = {str(s["id"]) for s in self.ctx.get("sedes") or []}
        propios = [d for d in documentos if str(d.sede_id) in sedes] or documentos
        return self.db.get(VentaModel, propios[0].venta_id)

    def recientes(self, data: dict):
        """ Últimas ventas de esta caja, para elegir sin escanear """
        caja = self.querys.caja_de_terminal()
        ventas = self.querys.scoped(VentaModel).filter(VentaModel.caja_id == caja.id, VentaModel.finalizada_en.isnot(None)).order_by(
            VentaModel.finalizada_en.desc()).limit(10).all()
        documentos = self.documentos_de([v.id for v in ventas])
        return self.tools.output(200, "Ventas recientes.", [{
            "id": v.id, "fecha": v.finalizada_en, "total": v.total, "estado": v.estado,
            "documento": numero_visible(documentos.get(v.id)) if documentos.get(v.id) else None} for v in ventas])

    def documentos_de(self, venta_ids) -> dict:
        filas = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.venta_id.in_(venta_ids or [None]),
                                                                DocumentoVentaModel.documento_origen_id.is_(None)).all()
        return {d.venta_id: d for d in filas}

    # ---------- Detalle ----------

    def devuelto_por_linea(self, venta_id) -> dict:
        """ {venta_linea_id: (unidades, valor)} ya devueltos """
        filas = self.querys.scoped(DevolucionLineaModel).join(DevolucionModel, DevolucionModel.id == DevolucionLineaModel.devolucion_id).with_entities(
            DevolucionLineaModel.venta_linea_id, func.sum(DevolucionLineaModel.unidades), func.sum(DevolucionLineaModel.valor)).filter(
            DevolucionModel.venta_id == venta_id).group_by(DevolucionLineaModel.venta_linea_id).all()
        return {l: (int(u or 0), int(v or 0)) for l, u, v in filas}

    def detalle(self, venta) -> dict:
        lineas = self.querys.scoped(VentaLineaModel).filter(VentaLineaModel.venta_id == venta.id).order_by(VentaLineaModel.numero).all()
        devuelto = self.devuelto_por_linea(venta.id)
        lotes = {}
        for vll, lote, ubicacion in self.querys.scoped(VentaLineaLoteModel).join(LoteModel, LoteModel.id == VentaLineaLoteModel.lote_id).join(
                UbicacionModel, UbicacionModel.id == VentaLineaLoteModel.ubicacion_id).with_entities(VentaLineaLoteModel, LoteModel, UbicacionModel).filter(
                VentaLineaLoteModel.venta_linea_id.in_([l.id for l in lineas] or [None])).all():
            lotes.setdefault(vll.venta_linea_id, []).append({"lote": None if lote.numero == SIN_LOTE else lote.numero, "ubicacion": ubicacion.nombre,
                                                             "unidades": vll.unidades})
        productos = {p.id: p for p in self.querys.scoped(ProductoModel).filter(ProductoModel.id.in_({l.producto_id for l in lineas} or {None})).all()}
        presentaciones = {p.id: p for p in self.querys.scoped(PresentacionModel).filter(
            PresentacionModel.id.in_({l.presentacion_id for l in lineas} or {None})).all()}
        pagos = self.pagos_de(venta.id)
        documento = self.documentos_de([venta.id]).get(venta.id)
        caja = self.db.get(CajaModel, venta.caja_id)
        cajero = self.db.get(UsuarioModel, venta.usuario_id)
        cliente = None
        if venta.cliente_id:
            from Models.cliente_model import ClienteModel
            c = self.db.get(ClienteModel, venta.cliente_id)
            cliente = c.nombre if c else None
        dias = self.plazo_dias()
        vence = venta.finalizada_en + timedelta(days=dias)
        turno = self.querys.turno_abierto_de_usuario()
        hoy = fecha_local()
        anulable = (venta.estado == "finalizada" and not devuelto and turno is not None and venta.turno_id == turno.id
                    and to_local(venta.finalizada_en).date() == hoy)
        tipo_doc = DOCUMENTO_DEVOLUCION.get(documento.tipo) if documento else "devolucion_interna"
        previas = self.querys.scoped(DevolucionModel).filter(DevolucionModel.venta_id == venta.id).order_by(DevolucionModel.creado_en).all()
        # Para reembolsar a saldo a favor o como abono (3.6) y para saber si la venta a crédito aún se debe
        creditos, credito_venta = [], None
        if venta.cliente_id:
            for c, e in ServicioCreditos(self.db, self.ctx).creditos_de(venta.cliente_id):
                if c.venta_id == venta.id:
                    credito_venta = {"id": c.id, "saldo": e["saldo"], "total": c.total}
                if e["saldo"] > 0:
                    creditos.append({"id": c.id, "saldo": e["saldo"], "fecha": c.creado_en, "estado": e["estado_nombre"]})
        return {
            "cliente_id": venta.cliente_id, "creditos_cliente": creditos, "credito_venta": credito_venta,
            "id": venta.id, "estado": venta.estado, "fecha": venta.finalizada_en, "total": venta.total, "caja": caja.nombre if caja else None,
            "cajero": cajero.nombre if cajero else None, "cliente": cliente,
            "documento": {"tipo": documento.tipo, "nombre": NOMBRES.get(documento.tipo), "numero": numero_visible(documento)} if documento else None,
            "documento_devolucion": {"tipo": tipo_doc, "nombre": NOMBRES.get(tipo_doc)},
            "pagos": [{"metodo_pago_id": m.id, "nombre": m.nombre, "tipo": m.tipo, "valor": v, "devuelto": d} for m, v, d in pagos],
            "plazo": {"dias": dias, "vence": vence, "dentro": now() <= vence},
            "anulable": anulable,
            "controlados_devolucion": self.controlados_permitidos(),
            "devuelto_total": sum(v for _, v in devuelto.values()),
            "devoluciones": [{"id": d.id, "tipo": d.tipo, "fecha": d.creado_en, "total": d.total} for d in previas],
            "lineas": [self.linea_dict(l, productos.get(l.producto_id), presentaciones.get(l.presentacion_id), devuelto.get(l.id, (0, 0)),
                                       lotes.get(l.id, [])) for l in lineas],
        }

    @staticmethod
    def linea_dict(l, producto, presentacion, devuelto, lotes) -> dict:
        unidades_dev, valor_dev = devuelto
        return {
            "id": l.id, "numero": l.numero, "descripcion": l.descripcion, "producto": producto.nombre if producto else l.descripcion,
            "presentacion": presentacion.nombre if presentacion else None, "factor": presentacion.factor_unidades if presentacion else 1,
            "cantidad": l.cantidad, "unidades": l.unidades, "devuelto": unidades_dev, "disponible": l.unidades - unidades_dev,
            "total": l.total, "valor_restante": l.total - valor_dev,
            "refrigerado": bool(producto and producto.refrigerado), "controlado": bool(producto and producto.tipo_venta == "controlado"),
            "unidad_minima": producto.unidad_minima if producto else None, "lotes": lotes,
        }

    def controlados_permitidos(self) -> bool:
        """ Devolución de controlados por un cliente: apagada por defecto hasta verificar la norma [POR VERIFICAR P-03].
            La anulación (mismo turno y día) siempre se permite: corrige la venta """
        return bool((parametro(self.db, self.ctx["empresa_id"], "controlados_devolucion_cliente") or {}).get("valor", False))

    def pagos_de(self, venta_id) -> list:
        """ [(metodo, pagado, ya devuelto)] por método de la venta """
        pagado = {}
        for p, m in self.querys.scoped(PagoModel).join(MetodoPagoModel, MetodoPagoModel.id == PagoModel.metodo_pago_id).with_entities(
                PagoModel, MetodoPagoModel).filter(PagoModel.venta_id == venta_id).all():
            actual = pagado.get(m.id, (m, 0))
            pagado[m.id] = (m, actual[1] + p.valor)
        devuelto = {}
        for d in self.querys.scoped(DevolucionModel).filter(DevolucionModel.venta_id == venta_id).all():
            for r in d.reembolsos or []:
                devuelto[str(r["metodo_pago_id"])] = devuelto.get(str(r["metodo_pago_id"]), 0) + int(r["valor"])
        return [(m, v, devuelto.get(str(m.id), 0)) for m, v in pagado.values()]

    # ---------- Reembolso ----------

    def reembolsos(self, venta_id, total: int, medio: str, credito_id=None) -> list:
        """ Mismos medios: proporcional a lo que queda por devolver de cada pago (el resto del redondeo al mayor). Efectivo: todo en
            efectivo. Saldo a favor: todo al saldo del cliente. Abono a crédito: todo como abono a un crédito del cliente (3.6) """
        if total <= 0:
            return []
        if medio == "efectivo":
            efectivo = self.querys.efectivo()
            return [{"metodo_pago_id": str(efectivo.id), "nombre": efectivo.nombre, "tipo": "efectivo", "valor": total}]
        if medio in ("saldo_favor", "abono_credito"):
            metodo = ServicioCreditos(self.db, self.ctx).metodo("saldo_favor" if medio == "saldo_favor" else "credito")
            fila = {"metodo_pago_id": str(metodo.id), "nombre": "Saldo a favor" if medio == "saldo_favor" else "Abono a crédito",
                    "tipo": metodo.tipo, "valor": total}
            if credito_id:
                fila["credito_id"] = str(credito_id)
            return [fila]
        pagos = [(m, v - d) for m, v, d in self.pagos_de(venta_id) if v - d > 0]
        disponible = sum(v for _, v in pagos)
        if total > disponible:
            raise CustomException("El valor a devolver supera lo que queda pagado de la venta.", 409)
        partes = [(m, total * v // disponible) for m, v in pagos]
        resto = total - sum(p for _, p in partes)
        if resto:
            i = max(range(len(pagos)), key=lambda k: pagos[k][1] - partes[k][1])
            partes[i] = (partes[i][0], partes[i][1] + resto)
        return [{"metodo_pago_id": str(m.id), "nombre": m.nombre, "tipo": m.tipo, "valor": v} for m, v in partes if v > 0]

    def validar_medio(self, venta, medio: str, credito_id, total: int):
        """ A saldo a favor o como abono hace falta el cliente de la venta. Una venta a crédito con saldo pendiente no se
            devuelve en efectivo ni a saldo: primero baja lo que debe. Devuelve el crédito destino del abono, si lo hay """
        servicio = ServicioCreditos(self.db, self.ctx)
        propio = self.querys.scoped(CreditoModel).filter(CreditoModel.venta_id == venta.id).first()
        if propio and medio in ("efectivo", "saldo_favor"):
            pendiente = dict((c.id, e["saldo"]) for c, e in servicio.creditos_de(propio.cliente_id)).get(propio.id, 0)
            if pendiente > 0:
                raise CustomException("Esa venta se hizo a crédito y aún se debe: la devolución baja el saldo del crédito (mismos medios).", 409)
        if medio not in ("saldo_favor", "abono_credito"):
            return None
        if not venta.cliente_id:
            raise CustomException("La venta no tiene cliente: devuelva por los mismos medios o en efectivo.", 409)
        if medio == "saldo_favor":
            return None
        pendientes = servicio.creditos_de(venta.cliente_id, solo_con_saldo=True)
        if credito_id:
            pendientes = [(c, e) for c, e in pendientes if c.id == como_uuid(credito_id)]
        if not pendientes:
            raise CustomException("El cliente no tiene créditos con saldo pendiente.", 409)
        credito, e = pendientes[0]
        if total > e["saldo"]:
            raise CustomException(f"El crédito debe ${e['saldo']:,}".replace(",", ".") + ": la devolución supera el saldo. Use saldo a favor.", 409)
        return credito

    # ---------- Confirmar ----------

    def confirmar(self, data: dict):
        return self.registrar(data, "devolucion")

    def anular(self, data: dict):
        """ Solo del turno abierto y del mismo día: devolución total, todo apto, por los mismos medios (F2-01 §8) """
        venta = self.querys.get_own(VentaModel, data["venta_id"], "venta")
        lineas = self.querys.scoped(VentaLineaModel).filter(VentaLineaModel.venta_id == venta.id).all()
        return self.registrar({**data, "medio": "mismos_medios",
                               "lineas": [{"venta_linea_id": str(l.id), "unidades": l.unidades, "apto": True} for l in lineas]}, "anulacion")

    def registrar(self, data: dict, tipo: str):
        caja = self.querys.caja_de_terminal()
        previa = idempotencia.reservar(self.db, self.ctx, f"/venta/{tipo}", data)
        if previa:
            return previa
        turno = self.querys.turno_para_vender(caja)
        venta = self.querys.scoped(VentaModel).filter(VentaModel.id == como_uuid(data["venta_id"])).with_for_update().first()
        if not venta:
            raise CustomException("La venta no existe.", 404)
        if venta.estado not in ("finalizada", "con_devolucion"):
            raise CustomException("Esa venta ya está anulada o no está finalizada." if venta.estado == "anulada" else "Esa venta no está finalizada.", 409)
        if str(venta.sede_id) not in {str(s["id"]) for s in self.ctx.get("sedes") or []} or venta.sede_id != caja.sede_id:
            raise CustomException("La venta es de otra sede: la devolución se hace en la sede donde se vendió.", 409)
        devuelto = self.devuelto_por_linea(venta.id)
        if tipo == "anulacion":
            if devuelto:
                raise CustomException("La venta ya tiene devoluciones: no se puede anular; haga una devolución.", 409)
            if venta.turno_id != turno.id or to_local(venta.finalizada_en).date() != fecha_local():
                raise CustomException("Solo se anulan ventas del turno abierto y del mismo día. Use devolución.", 409)
        motivo = data["motivo"]
        observacion = clean_text(data.get("observacion"))
        if motivo == "otro" and not observacion:
            raise CustomException("Escriba el motivo de la devolución.")

        lineas = {l.id: l for l in self.querys.scoped(VentaLineaModel).filter(VentaLineaModel.venta_id == venta.id).all()}
        pedidas = []
        for p in data.get("lineas") or []:
            unidades = int(p.get("unidades") or 0)
            if unidades <= 0:
                continue
            linea = lineas.get(como_uuid(p.get("venta_linea_id")))
            if not linea:
                raise CustomException("Una de las líneas no es de esta venta.")
            ya_unidades, ya_valor = devuelto.get(linea.id, (0, 0))
            restantes = linea.unidades - ya_unidades
            if unidades > restantes:
                raise CustomException(f"De «{linea.descripcion}» solo quedan {restantes} por devolver.", 409)
            # El valor nunca supera lo pagado por esas unidades; la última devolución se lleva lo que queda
            valor = linea.total - ya_valor if unidades == restantes else min(linea.total - ya_valor, round(linea.total * unidades / linea.unidades))
            pedidas.append((linea, unidades, p.get("apto") is not False, valor))
        if not pedidas:
            raise CustomException("Elija al menos un producto y su cantidad para devolver.")
        if tipo == "devolucion" and not self.controlados_permitidos():
            controlados = [l.descripcion for l, _, _, _ in pedidas
                           if getattr(self.db.get(ProductoModel, l.producto_id), "tipo_venta", None) == "controlado"]
            if controlados:
                raise CustomException(f"La droguería no recibe devoluciones de medicamentos controlados ({', '.join(controlados)}). "
                                      "Se activa en Configuración → Empresa.", 409, {"codigo": "controlado_sin_devolucion"})
        total = sum(v for _, _, _, v in pedidas)
        medio = data.get("medio") or "mismos_medios"
        credito_destino = self.validar_medio(venta, medio, data.get("credito_id"), total)
        reembolsos = self.reembolsos(venta.id, total, medio, credito_destino.id if credito_destino else None)

        # Supervisor (F2-01 §10): según el rol (el cajero siempre lo pide). Fuera de plazo y el efectivo quedan en la auditoría
        permiso = "caja.anular_venta" if tipo == "anulacion" else "caja.devolucion"
        fuera_de_plazo = now() > venta.finalizada_en + timedelta(days=self.plazo_dias())
        efectivo = sum(r["valor"] for r in reembolsos if r["tipo"] == "efectivo")
        autorizacion_id = consumir(self.db, self.ctx, permiso, "venta", venta.id)
        if autorizacion_id is None and self.ctx["permisos"].get(permiso) != "directo":
            raise CustomException("No tienes permiso para esto.", 403)

        documento_original = self.documentos_de([venta.id]).get(venta.id)
        tipo_doc = DOCUMENTO_DEVOLUCION.get(documento_original.tipo, "devolucion_interna") if documento_original else "devolucion_interna"
        modo = documento_original.modo if documento_original else "basico"
        documento = crear_documento(self.db, self.ctx["empresa_id"], caja.sede_id, venta.id, tipo_doc, modo, caja.id,
                                    origen_id=documento_original.id if documento_original else None)
        devolucion = DevolucionModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "venta_id": venta.id, "sede_id": caja.sede_id,
                                      "caja_id": caja.id, "turno_id": turno.id, "usuario_id": self.ctx["usuario_id"], "tipo": tipo, "motivo": motivo,
                                      "observacion": observacion, "medio": medio, "total": total, "reembolsos": reembolsos,
                                      "autorizacion_id": autorizacion_id, "documento_id": documento.id})
        self.db.add(devolucion)
        self.db.flush()

        inventario = ServicioInventario(self.db, self.ctx)
        texto_motivo = MOTIVOS_DEVOLUCION[motivo] + (f": {observacion}" if observacion else "")
        for linea, unidades, apto, valor in pedidas:
            self.devolver_linea(inventario, devolucion, linea, unidades, apto, valor, texto_motivo)

        servicio = ServicioCreditos(self.db, self.ctx)
        for r in reembolsos:
            if r["tipo"] == "credito":
                # Lo pagado a crédito baja el saldo de ese crédito (o del elegido); si ya estaba pagado, queda a favor
                credito = credito_destino or self.querys.scoped(CreditoModel).filter(CreditoModel.venta_id == venta.id).first()
                if not credito:
                    raise CustomException("No se encontró el crédito de la venta.", 409)
                r["credito_id"] = str(credito.id)
                r["al_credito"] = servicio.devolver_a_credito(credito, r["valor"], devolucion.id)
                continue
            if r["tipo"] == "saldo_favor":
                servicio.mover_saldo(venta.cliente_id, r["valor"], "devolucion" if medio == "saldo_favor" else "devolucion_venta",
                                     venta_id=venta.id, devolucion_id=devolucion.id)
                continue
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id,
                                             "metodo_pago_id": como_uuid(r["metodo_pago_id"]), "tipo": "devolucion", "valor": -r["valor"],
                                             "venta_id": venta.id, "usuario_id": self.ctx["usuario_id"]}))
        if tipo == "anulacion":
            venta.estado = "anulada"
        else:
            venta.estado = "con_devolucion"
        self.db.flush()
        self.querys.audit(f"caja.venta.{tipo}", "venta", venta.id, motivo=texto_motivo, despues={
            "total": total, "documento": NOMBRES[tipo_doc], "numero": numero_visible(documento), "reembolsos": reembolsos,
            "lineas": [{"descripcion": l.descripcion, "unidades": u, "apto": a} for l, u, a, _ in pedidas],
            "fuera_de_plazo": fuera_de_plazo, "efectivo": efectivo}, autorizacion_id=autorizacion_id, commit=False)
        respuesta = {"devolucion_id": devolucion.id, "venta_id": venta.id, "total": total, "reembolsos": reembolsos, "estado_venta": venta.estado,
                     "abrir_cajon": efectivo > 0,
                     "documento": {"tipo": tipo_doc, "nombre": NOMBRES[tipo_doc], "numero": numero_visible(documento), "estado": documento.estado}}
        resultado = idempotencia.guardar(self.db, self.ctx, 201, "Anulación registrada." if tipo == "anulacion" else "Devolución registrada.", respuesta)
        documento_id, documento_estado = documento.id, documento.estado
        self.db.commit()
        if documento_estado == "pendiente":
            from Utils.emision import enviar_en_segundo_plano
            enviar_en_segundo_plano(self.ctx["empresa_id"], documento_id)
        return resultado

    def devolver_linea(self, inventario, devolucion, linea, unidades: int, apto: bool, valor: int, motivo: str):
        """ Vuelve a los mismos lotes y ubicaciones de donde salió; lo no apto entra y sale como merma (queda en el kardex) """
        producto = self.db.get(ProductoModel, linea.producto_id)
        salidas = self.querys.scoped(VentaLineaLoteModel).filter(VentaLineaLoteModel.venta_linea_id == linea.id).order_by(VentaLineaLoteModel.id).all()
        if not salidas:
            # Servicio u otro sin inventario: solo el dinero
            self.db.add(DevolucionLineaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "devolucion_id": devolucion.id,
                                              "venta_linea_id": linea.id, "unidades": unidades, "apto": apto, "valor": valor}))
            return
        ya = {}
        for dl in self.querys.scoped(DevolucionLineaModel).filter(DevolucionLineaModel.venta_linea_id == linea.id).all():
            ya[(dl.lote_id, dl.ubicacion_id)] = ya.get((dl.lote_id, dl.ubicacion_id), 0) + dl.unidades
        pendientes, valor_pendiente = unidades, valor
        for s in salidas:
            if pendientes <= 0:
                break
            libre = s.unidades - ya.get((s.lote_id, s.ubicacion_id), 0)
            if libre <= 0:
                continue
            tomar = min(libre, pendientes)
            ya[(s.lote_id, s.ubicacion_id)] = ya.get((s.lote_id, s.ubicacion_id), 0) + tomar
            lote = self.db.get(LoteModel, s.lote_id)
            ubicacion = self.db.get(UbicacionModel, s.ubicacion_id)
            entrada = inventario.registrar_entrada(producto, lote, ubicacion, tomar, "devolucion_venta", "devolucion", devolucion.id,
                                                   motivo=motivo, costo_milesimas=s.costo_unitario_milesimas)
            merma = None
            if not apto:
                merma = inventario.salida_de(producto, lote, ubicacion, tomar, "merma", "devolucion", devolucion.id,
                                             motivo=f"Devolución no apta · {motivo}")
            pendientes -= tomar
            parte = valor_pendiente if pendientes == 0 else round(valor * tomar / unidades)
            valor_pendiente -= parte
            self.db.add(DevolucionLineaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "devolucion_id": devolucion.id,
                                              "venta_linea_id": linea.id, "lote_id": lote.id, "ubicacion_id": ubicacion.id, "unidades": tomar,
                                              "apto": apto, "valor": parte, "movimiento_id": entrada.id, "merma_id": merma.id if merma else None}))
        if pendientes > 0:
            raise CustomException(f"No se encontró de qué lote salió «{linea.descripcion}».", 409)
        self.db.flush()

    # ---------- Comprobante de la devolución ----------

    def comprobante(self, data: dict):
        devolucion = self.querys.get_own(DevolucionModel, data["devolucion_id"], "devolución")
        venta = self.db.get(VentaModel, devolucion.venta_id)
        documento = self.db.get(DocumentoVentaModel, devolucion.documento_id) if devolucion.documento_id else None
        original = self.documentos_de([venta.id]).get(venta.id)
        empresa = self.db.get(EmpresaModel, devolucion.empresa_id)
        sede = self.db.get(SedeModel, devolucion.sede_id)
        caja = self.db.get(CajaModel, devolucion.caja_id)
        usuario = self.db.get(UsuarioModel, devolucion.usuario_id)
        lineas = {}
        for dl, vl in self.querys.scoped(DevolucionLineaModel).join(VentaLineaModel, VentaLineaModel.id == DevolucionLineaModel.venta_linea_id).with_entities(
                DevolucionLineaModel, VentaLineaModel).filter(DevolucionLineaModel.devolucion_id == devolucion.id).all():
            actual = lineas.setdefault(vl.id, {"descripcion": vl.descripcion, "unidades": 0, "valor": 0, "apto": dl.apto})
            actual["unidades"] += dl.unidades
            actual["valor"] += dl.valor
        nit = f"{empresa.nit}-{empresa.dv}" if empresa.dv is not None else empresa.nit
        return self.tools.output(200, "Comprobante de la devolución.", {
            "empresa": {"nombre": empresa.nombre_comercial, "razon_social": empresa.razon_social, "nit": nit},
            "sede": {"nombre": sede.nombre, "direccion": sede.direccion}, "caja": caja.nombre if caja else None,
            "cajero": usuario.nombre if usuario else None, "fecha": to_local(devolucion.creado_en), "tipo": devolucion.tipo,
            "documento": {"nombre": NOMBRES.get(documento.tipo) if documento else None, "numero": numero_visible(documento),
                          "modo": documento.modo if documento else "basico"},
            "original": {"nombre": NOMBRES.get(original.tipo) if original else None, "numero": numero_visible(original)},
            "motivo": MOTIVOS_DEVOLUCION[devolucion.motivo], "observacion": devolucion.observacion, "total": devolucion.total,
            "reembolsos": devolucion.reembolsos, "lineas": list(lineas.values()),
            "leyendas": [LEYENDA_BASICO] if documento and documento.modo == "basico" else [],
        })
