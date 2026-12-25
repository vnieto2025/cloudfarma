import secrets
from fastapi import HTTPException
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now
from Utils.autorizacion import consumir
from Utils.contexto import prohibido, REQUIERE_SUPERVISOR
from Utils.parametros import parametro
from Utils.precios import ServicioPrecios
from Utils.inventario import ServicioInventario
from Utils import idempotencia
from Utils.facturacion import elegir_tipo_documento, modo_de, topes, crear_documento, documento_previsto, NOMBRES, numero_visible
from Utils.comprobante import datos_comprobante, tiquete_texto, enlace, qr_svg
from Utils import bloques
from Utils.formulas import validar as validar_formulas, parametros_de as formulas_parametros
from Querys.caja import CajaQuerys
from Models.venta_model import VentaModel
from Models.venta_linea_model import VentaLineaModel
from Models.venta_linea_lote_model import VentaLineaLoteModel
from Models.pago_model import PagoModel
from Models.movimiento_caja_model import MovimientoCajaModel
from Models.metodo_pago_model import SIN_DINERO
from Utils.creditos import ServicioCreditos, texto_plan
from Utils.tools import fecha_local

CANALES = ["impreso", "qr", "whatsapp", "correo", "ninguno"]



def segundos_validos(valor):
    """ Tiempo de atención que midió la caja. Más de una hora no es una atención: quedó una venta abierta """
    return int(valor) if valor not in (None, "") and 0 < int(valor) <= 3600 else None


class Venta:
    """ Venta en el servidor (F2-01 §0.1 y §3.7). Borrador y en espera son "ventas abiertas" de la caja: guardan el carrito
        y no mueven nada. Finalizar hace TODO en una transacción: totales recalculados, salida de inventario con bloqueo
        (FEFO, cajas abiertas, lote elegido), pagos, dinero del turno y documento (F2-00: la facturación va aparte) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = CajaQuerys(db, ctx)

    # ---------- Cotizar (sin escribir) ----------

    def cotizar(self, data: dict):
        sede_id = self.sede_actual()
        cotizacion = ServicioPrecios(self.db, self.ctx).cotizar(data["lineas"], sede_id, data.get("lista_precios_id"),
                                                                 data.get("descuento_total"))
        previsto = documento_previsto(self.db, self.ctx["empresa_id"], cotizacion["totales"]["total"], data.get("pide_factura") is True)
        return self.tools.output(200, "Venta calculada.", {**self.cotizacion_publica(cotizacion), "documento": previsto})

    def sede_actual(self):
        caja_id = (self.ctx.get("terminal") or {}).get("caja_id")
        if caja_id:
            from Models.caja_model import CajaModel
            caja = self.db.get(CajaModel, caja_id)
            if caja:
                return caja.sede_id
        sedes = self.ctx.get("sedes") or []
        if data_sede := self.ctx.get("sede_id"):
            return data_sede
        if not sedes:
            raise CustomException("Tu usuario no tiene sede asignada.", 409)
        return sedes[0]["id"]

    @staticmethod
    def cotizacion_publica(cotizacion: dict) -> dict:
        return {
            "lista_precios_id": cotizacion["lista"].id, "requiere": cotizacion["requiere"], **cotizacion["totales"],
            "lineas": [{k: l[k] for k in ("numero", "producto_id", "presentacion_id", "descripcion", "cantidad", "unidades", "precio_unitario",
                                          "bruto", "descuento", "impuesto_nombre", "impuesto_valor", "total")}
                       | {"descuento_total": l.get("descuento_total", 0), "promocion": {k: l["promocion"][k] for k in (
                           "descuento", "promocion_id", "nombre", "liquidacion")}} for l in cotizacion["lineas"]],
        }

    # ---------- Ventas abiertas (borrador y en espera) ----------

    def abiertas(self, data: dict):
        caja = self.querys.caja_de_terminal()
        ventas = self.querys.ventas_abiertas(caja.id, tuple([data["estado"]]) if data.get("estado") else ("borrador", "en_espera"))
        limite_horas = 12
        return self.tools.output(200, "Ventas abiertas.", [{
            "id": v.id, "estado": v.estado, "nombre": v.nombre_espera, "carrito": v.carrito, "total": v.total,
            "items": len((v.carrito or {}).get("lineas") or []), "actualizado_en": v.actualizado_en,
            "antigua": (now() - v.actualizado_en).total_seconds() > limite_horas * 3600,
        } for v in ventas])

    def guardar_abierta(self, data: dict):
        """ Guarda el carrito de la caja (F6 o respaldo del borrador). No reserva inventario (F2-01 §6.4) """
        caja = self.querys.caja_de_terminal()
        estado = data["estado"]
        venta_id = como_uuid(data["venta_id"])
        venta = self.querys.scoped(VentaModel).filter(VentaModel.id == venta_id).with_for_update().first()
        if venta and (venta.caja_id != caja.id or venta.estado not in ("borrador", "en_espera")):
            raise CustomException("Esa venta ya no está abierta en esta caja.", 409)
        if estado == "en_espera" and (not venta or venta.estado != "en_espera"):
            maximo = int((parametro(self.db, self.ctx["empresa_id"], "ventas_espera_max") or {}).get("valor", 10))
            if len(self.querys.ventas_abiertas(caja.id, ("en_espera",))) >= maximo:
                raise CustomException(f"Ya hay {maximo} ventas en espera en esta caja: retoma o descarta alguna.", 409)
        carrito = data.get("carrito") or {}
        campos = {"estado": estado, "nombre_espera": clean_text(data.get("nombre")), "carrito": carrito,
                  "total": int(carrito.get("total") or 0), "cliente_id": como_uuid(data.get("cliente_id")), "usuario_id": self.ctx["usuario_id"]}
        if venta:
            for k, v in campos.items():
                setattr(venta, k, v)
        else:
            venta = VentaModel({**campos, "id": venta_id, "empresa_id": self.ctx["empresa_id"], "sede_id": caja.sede_id, "caja_id": caja.id,
                                "terminal_id": self.ctx["terminal"]["id"]})
            self.db.add(venta)
        self.db.flush()
        if estado == "en_espera":
            self.querys.audit("caja.venta.en_espera", "venta", venta.id, despues={"nombre": campos["nombre_espera"], "total": campos["total"]},
                              commit=False)
        self.db.commit()
        return self.tools.output(200, "Venta en espera." if estado == "en_espera" else "Venta guardada.", {"id": venta.id})

    def retomar(self, data: dict):
        caja = self.querys.caja_de_terminal()
        venta = self.querys.get_own(VentaModel, data["venta_id"], "venta", lock=True)
        if venta.caja_id != caja.id or venta.estado != "en_espera":
            raise CustomException("Esa venta ya no está en espera en esta caja.", 409)
        venta.estado = "borrador"
        self.db.commit()
        return self.tools.output(200, "Venta retomada.", {"id": venta.id, "carrito": venta.carrito, "cliente_id": venta.cliente_id})

    def descartar(self, data: dict):
        caja = self.querys.caja_de_terminal()
        venta = self.querys.get_own(VentaModel, data["venta_id"], "venta", lock=True)
        if venta.caja_id != caja.id or venta.estado not in ("borrador", "en_espera"):
            raise CustomException("Esa venta ya no está abierta en esta caja.", 409)
        motivo = clean_text(data.get("motivo"))
        antes = venta.estado
        venta.estado = "descartada"
        self.querys.audit("caja.venta.descartar", "venta", venta.id, motivo=motivo, despues={"estado_anterior": antes, "total": venta.total,
                                                                                             "nombre": venta.nombre_espera}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Venta descartada.", {"id": venta.id})

    # ---------- Finalizar ----------

    def autorizar(self, permisos: list, venta_id):
        """ Cada permiso que el cálculo exige: directo, o con un token de supervisor (X-Autorizacion admite varios separados por coma) """
        usados = []
        tokens = [t.strip() for t in (self.ctx.get("autorizacion") or "").split(",") if t.strip()]
        for permiso in permisos:
            if self.ctx["permisos"].get(permiso) == "directo":
                continue
            if self.ctx["permisos"].get(permiso) != "con_supervisor":
                raise prohibido("sin_permiso", "No tienes permiso para esto.")
            hecho = None
            for token in tokens:
                try:
                    hecho = consumir(self.db, {**self.ctx, "autorizacion": token}, permiso, "venta", venta_id)
                    tokens.remove(token)
                    break
                except HTTPException:
                    continue
            if not hecho:
                raise prohibido(REQUIERE_SUPERVISOR, "Esta venta necesita la autorización de un supervisor.", permiso=permiso)
            usados.append(hecho)
        return usados

    def pagos(self, data: dict, total: int):
        """ Electrónicos primero; nunca exceden lo que falta. El efectivo cubre el resto y da cambio (F2-01 §3.3 y §3.4) """
        electronicos, efectivo = [], []
        for p in data.get("pagos") or []:
            metodo = self.querys.metodo(p.get("metodo_pago_id"))
            valor = int(p.get("valor") or 0)
            if valor <= 0:
                raise CustomException(f"El pago con {metodo.nombre} debe ser mayor que cero.")
            referencia = clean_text(p.get("referencia"))
            if metodo.requiere_referencia and not referencia:
                raise CustomException(f"Escribe la referencia del pago con {metodo.nombre}.")
            (efectivo if metodo.tipo == "efectivo" else electronicos).append((metodo, valor, referencia))
        suma_electronicos = sum(v for _, v, _ in electronicos)
        if suma_electronicos > total:
            raise CustomException("Un pago electrónico no puede ser mayor que lo que falta.")
        falta = total - suma_electronicos
        recibido = sum(v for _, v, _ in efectivo)
        if recibido < falta:
            raise CustomException(f"Falta ${falta - recibido:,}".replace(",", ".") + " por pagar.", 400, {"codigo": "falta_pago"})
        if falta == 0 and recibido:
            raise CustomException("La venta ya está pagada con los otros medios: quita el efectivo.")
        aplicados = [(m, v, r) for m, v, r in electronicos]
        if efectivo:
            aplicados.append((efectivo[0][0], falta, None))
        return aplicados, (recibido if efectivo else None), (recibido - falta if efectivo else None)

    def validar_credito(self, data: dict, aplicados: list, cliente, sin_conexion: bool, venta_id):
        """ Venta a crédito (11-02) y pago con saldo a favor: cliente identificado, sin conexión no (el cupo y el saldo se
            validan en el servidor, F3-01 3.8) y, si se pasa del cupo, supervisor (RN-CRE-04). El cliente queda bloqueado
            hasta el final de la transacción para que dos cajas no usen el mismo cupo o saldo """
        credito_valor = sum(v for m, v, _ in aplicados if m.tipo == "credito")
        saldo_valor = sum(v for m, v, _ in aplicados if m.tipo == "saldo_favor")
        if not credito_valor and not saldo_valor:
            return None, None, 0
        que = "a crédito" if credito_valor else "con saldo a favor"
        if sin_conexion:
            raise CustomException(f"La venta {que} no se puede hacer sin conexión.", 409)
        if not cliente:
            raise CustomException(f"Para vender {que} identifica al cliente (F4).", 409, {"codigo": "falta_cliente"})
        servicio = ServicioCreditos(self.db, self.ctx)
        servicio.bloquear_cliente(cliente.id)
        if saldo_valor and servicio.saldo_favor(cliente.id) < saldo_valor:
            raise CustomException(f"{cliente.nombre} no tiene ese saldo a favor.", 409, {"codigo": "saldo_insuficiente",
                                                                                         "saldo": servicio.saldo_favor(cliente.id)})
        if not credito_valor:
            return None, None, saldo_valor
        if self.ctx["permisos"].get("creditos.vender") != "directo":
            raise prohibido("sin_permiso", "No tienes permiso para vender a crédito.")
        plan = servicio.plan(data.get("credito"), credito_valor, fecha_local())
        usado = servicio.usado(cliente.id)
        autorizacion = None
        if usado + plan["total"] > (cliente.cupo_credito or 0):
            autorizacion = (self.autorizar(["creditos.exceder_cupo"], venta_id) or [None])[0]
        return {**plan, "valor": credito_valor}, autorizacion, saldo_valor

    @staticmethod
    def hora_sin_conexion(valor):
        """ Hora real de la venta hecha sin conexión: no futura ni de hace más de 3 días """
        from datetime import datetime, timedelta
        try:
            hora = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        except ValueError:
            raise CustomException("La hora de la venta sin conexión no es válida.")
        if hora.tzinfo is None:
            raise CustomException("La hora de la venta sin conexión debe traer zona horaria.")
        ahora = now()
        if hora > ahora + timedelta(minutes=5) or hora < ahora - timedelta(days=3):
            raise CustomException("La hora de la venta sin conexión está fuera de rango: revise el reloj del equipo.", 409)
        return min(hora, ahora)

    def token_para(self, data: dict, sin_conexion: bool) -> str:
        """ El enlace del QR: sin conexión lo genera la caja para que el tiquete impreso sirva después """
        import re
        token = str(data.get("token_publico") or "")
        if sin_conexion and re.fullmatch(r"[A-Za-z0-9_-]{24,64}", token):
            if not self.querys.scoped(VentaModel).filter(VentaModel.token_publico == token).first():
                return token
        return secrets.token_urlsafe(18)

    def alertas_sin_conexion(self, venta, faltantes: list, precio_distinto: bool):
        """ Lo que quedó raro al sincronizar: faltantes de inventario (alerta de inconsistencia) y precios distintos """
        if faltantes:
            self.querys.audit("inventario.alerta.faltante_sin_conexion", "venta", venta.id,
                              motivo="Venta sin conexión con más de lo que había: revise con un conteo o un ajuste.",
                              despues={"faltantes": faltantes}, commit=False)
        if precio_distinto:
            self.querys.audit("caja.venta.precio_sin_conexion", "venta", venta.id, motivo="Se cobró con el precio que tenía la caja sin conexión.",
                              despues={"total": venta.total}, commit=False)

    def cliente_para(self, cliente_id, tipo: str, modo: str):
        """ El cliente de la venta y los datos que exige el documento que sale (F2-01 §5.2, F2-00 §3.2 y §3.3): en modo POS,
            al cruzar a factura electrónica hay que identificar al adquirente; en modo factura, sin cliente sale a consumidor final """
        from Models.cliente_model import ClienteModel
        from Utils.clientes import faltantes, NOMBRES_CAMPO
        cliente = None
        if cliente_id:
            cliente = self.querys.scoped(ClienteModel).filter(ClienteModel.id == como_uuid(cliente_id)).first()
            if not cliente or not cliente.activo:
                raise CustomException("El cliente de la venta no existe o está inactivo.", 409)
        if tipo != "factura":
            return cliente
        if not cliente:
            if modo == "factura_electronica":
                return None
            raise CustomException("Para la factura electrónica faltan: los datos del cliente.", 409,
                                  {"codigo": "faltan_datos_cliente", "faltan": ["cliente"]})
        faltan = faltantes({c.name: getattr(cliente, c.name) for c in ClienteModel.__table__.columns}, tipo)
        if faltan:
            raise CustomException("Para la factura electrónica faltan: " + ", ".join(NOMBRES_CAMPO[f] for f in faltan) + ".", 409,
                                  {"codigo": "faltan_datos_cliente", "faltan": faltan})
        return cliente

    def registrar_formulas(self, venta, formulas: list, filas: dict):
        """ Fórmula con paciente cifrado, médico del directorio (o nuevo) y foto confirmada (RG-18). Solo la cantidad va a la auditoría """
        from Models.medico_model import MedicoModel
        from Models.formula_model import FormulaModel
        from Models.formula_linea_model import FormulaLineaModel
        from Utils.formulas import cifrar_json, huella, confirmar_temporal, documento_limpio
        empresa_id = self.ctx["empresa_id"]
        for f, cubre in formulas:
            if f.get("medico_id"):
                medico = self.querys.get_own(MedicoModel, f["medico_id"], "médico")
            else:
                nuevo = f["medico"]
                registro = clean_text(nuevo.get("registro_profesional"))
                medico = self.querys.scoped(MedicoModel).filter(MedicoModel.registro_profesional == registro).first()
                if not medico:
                    if not clean_text(nuevo.get("nombre")):
                        raise CustomException("Escriba el nombre del médico.")
                    medico = MedicoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": clean_text(nuevo["nombre"]),
                                          "registro_profesional": registro, "especialidad": clean_text(nuevo.get("especialidad"))})
                    self.db.add(medico)
                    self.db.flush()
            # Un médico inactivo en el directorio (por ejemplo, con el registro suspendido) no respalda una fórmula (RN-CTR-04)
            if not medico.activo:
                raise CustomException(f"El médico {medico.nombre} (registro {medico.registro_profesional}) está inactivo en el directorio: "
                                      "pide al regente que lo revise en Controlados.", 409, {"codigo": "medico_inactivo"})
            paciente = {k: clean_text((f.get("paciente") or {}).get(k)) for k in ("tipo_documento", "documento", "nombre", "telefono")}
            paciente["tipo_documento"] = paciente["tipo_documento"] or "CC"
            # El documento se guarda sin puntos ni espacios: así la huella es la misma como sea que se escriba (búsqueda en Controlados)
            paciente["documento"] = documento_limpio(paciente["documento"])
            formula = FormulaModel({"id": nuevo_id(), "empresa_id": empresa_id, "venta_id": venta.id, "medico_id": medico.id,
                                    "numero": clean_text(f.get("numero")), "fecha_expedicion": f["fecha"], "entidad": clean_text(f.get("entidad")),
                                    "paciente_cifrado": cifrar_json(paciente), "paciente_huella": huella(paciente["tipo_documento"], paciente["documento"]),
                                    "foto_archivo": confirmar_temporal(f["foto"], empresa_id) if f.get("foto") else None,
                                    "usuario_id": self.ctx["usuario_id"]})
            self.db.add(formula)
            self.db.flush()
            for linea, formulada, recetario in cubre:
                controlado = linea["producto"].tipo_venta == "controlado"
                self.db.add(FormulaLineaModel({
                    "id": nuevo_id(), "empresa_id": empresa_id, "formula_id": formula.id, "venta_linea_id": filas[linea["numero"]].id,
                    "producto_id": linea["producto"].id, "formulada_unidades": formulada, "dispensada_unidades": linea["unidades"],
                    "parcial": formulada > linea["unidades"], "controlado": controlado,
                    "controlado_cifrado": cifrar_json({"recetario": recetario}) if controlado else None}))
            self.querys.audit("caja.formula.registrar", "venta", venta.id, despues={
                "lineas": len(cubre), "controlados": sum(1 for l, _, _ in cubre if l["producto"].tipo_venta == "controlado"),
                "con_foto": bool(f.get("foto"))}, sensible=True, commit=False)

    def finalizar(self, data: dict):
        caja = self.querys.caja_de_terminal()
        venta_id = como_uuid(data["venta_id"])
        previa = idempotencia.reservar(self.db, self.ctx, "/venta/finalizar", data)
        if previa:
            return previa
        turno = self.querys.turno_para_vender(caja)

        venta = self.querys.scoped(VentaModel).filter(VentaModel.id == venta_id).with_for_update().first()
        if venta and (venta.estado not in ("borrador", "en_espera") or venta.caja_id != caja.id):
            raise CustomException("Esa venta ya se finalizó o no es de esta caja.", 409)

        # Venta hecha sin conexión que llega de la cola de la caja (F2-01 §9, 15.5): ya ocurrió, se acepta siempre
        sin_conexion = data.get("sin_conexion") is True
        vendida_en = self.hora_sin_conexion(data.get("vendida_en")) if sin_conexion else None
        from Utils.promociones import momento_de
        momento = momento_de(vendida_en)
        cotizacion = ServicioPrecios(self.db, self.ctx).cotizar(data["lineas"], caja.sede_id, data.get("lista_precios_id"),
                                                                 data.get("descuento_total"), momento=momento)
        t = cotizacion["totales"]
        requiere, precio_distinto = list(cotizacion["requiere"]), False
        if data.get("total_esperado") not in (None, "") and int(data["total_esperado"]) != t["total"]:
            if sin_conexion and all(l.get("precio_offline") not in (None, "") for l in data["lineas"]):
                # Se cobró con el precio que tenía la caja: se respeta y queda en la auditoría
                lineas = [{**l, "precio_manual": l["precio_offline"]} for l in data["lineas"]]
                cotizacion = ServicioPrecios(self.db, self.ctx).cotizar(lineas, caja.sede_id, data.get("lista_precios_id"),
                                                                     data.get("descuento_total"), offline=True, momento=momento)
                t = cotizacion["totales"]
                requiere = [r for r in cotizacion["requiere"] if r != "caja.cambiar_precio"]
                precio_distinto = True
            else:
                # No se cobra distinto de lo que vio el cliente (F2-01 §3.7 paso 2)
                raise CustomException("Los precios cambiaron: revisa la venta antes de cobrar.", 409,
                                      {"codigo": "precios_cambiaron", **self.cotizacion_publica(cotizacion)})
        motivo_descuento = clean_text((data.get("descuento_total") or {}).get("motivo"))
        if t["descuento_total"] and (not motivo_descuento or len(motivo_descuento) < 3) and not sin_conexion:
            raise CustomException("Escribe el motivo del descuento al total.", 400, {"codigo": "motivo_descuento"})
        autorizaciones = self.autorizar(requiere, venta_id)
        aplicados, recibido, cambio = self.pagos(data, t["total"])
        modo = modo_de(self.db, self.ctx["empresa_id"])
        tp = topes(self.db, self.ctx["empresa_id"])
        tipo = elegir_tipo_documento(modo, t["total"], tp["uvt"], tp["tope_pos_uvt"], data.get("pide_factura") is True).value
        cliente = self.cliente_para(data.get("cliente_id"), tipo, modo)
        credito_plan, credito_autorizacion, saldo_usado = self.validar_credito(data, aplicados, cliente, sin_conexion, venta_id)
        # Fórmula y controlados: se valida antes de mover nada (F2-01 §4.3); se guarda con la venta (§4.4)
        formulas = validar_formulas(data.get("formulas") or [], cotizacion["lineas"], formulas_parametros(self.db, self.ctx["empresa_id"]))
        canal = data.get("comprobante", {}).get("canal") or (parametro(self.db, self.ctx["empresa_id"], "comprobante_defecto") or {}).get("canal", "impreso")
        if canal not in CANALES:
            raise CustomException("El canal del comprobante no es válido.")

        campos = {"estado": "finalizada", "turno_id": turno.id, "usuario_id": self.ctx["usuario_id"], "vendedor_id": como_uuid(data.get("vendedor_id")),
                  "cliente_id": cliente.id if cliente else None, "lista_precios_id": cotizacion["lista"].id,
                  "subtotal": t["subtotal"], "descuentos": t["descuentos"], "impuestos": t["impuestos"], "total": t["total"],
                  "recibido_efectivo": recibido, "cambio": cambio, "pide_factura": data.get("pide_factura") is True,
                  "clave_idempotencia": self.ctx["idempotencia"].strip(), "token_publico": self.token_para(data, sin_conexion), "carrito": None,
                  "comprobante_canal": canal, "comprobante_destino": clean_text(data.get("comprobante", {}).get("destino")),
                  "finalizada_en": vendida_en or now(), "terminal_id": self.ctx["terminal"]["id"], "creada_sin_conexion": sin_conexion,
                  "segundos_atencion": segundos_validos(data.get("segundos_atencion"))}
        if venta:
            for k, v in campos.items():
                setattr(venta, k, v)
        else:
            venta = VentaModel({**campos, "id": venta_id, "empresa_id": self.ctx["empresa_id"], "sede_id": caja.sede_id, "caja_id": caja.id})
            self.db.add(venta)
        self.db.flush()

        inventario = ServicioInventario(self.db, self.ctx)
        filas, faltantes = {}, []
        for linea in cotizacion["lineas"]:
            producto, presentacion = linea["producto"], linea["presentacion"]
            asignaciones, elegido = [], None
            if producto.tipo != "servicio":
                try:
                    asignaciones = inventario.asignar_salida(producto, caja.sede_id, linea["unidades"],
                                                             por_caja=producto.presentacion_cerrada_id == presentacion.id,
                                                             lote_preferido=linea["lote_id"], ubicacion_preferida=linea["ubicacion_id"],
                                                             permitir_faltante=sin_conexion)
                    if inventario.faltante:
                        faltantes.append({"producto": producto.nombre, "unidades": inventario.faltante})
                except CustomException as e:
                    # Se dice QUÉ línea falló y nada se cobra (F2-01 §3.7); si otra caja vendió lo último, el mensaje de §11
                    mensaje = e.message
                    if (e.data or {}).get("codigo") == "existencia_insuficiente" and not (e.data or {}).get("disponible"):
                        mensaje = f"Ya no hay existencia de {producto.nombre}. Le mostramos equivalentes."
                    raise CustomException(f"Línea {linea['numero']}: {mensaje}", e.codigo, {**(e.data or {}), "linea": linea["numero"],
                                                                                           "producto_id": str(producto.id)})
                if linea["lote_id"]:
                    # Lote elegido a mano (Ctrl+L) o reasignado porque otra caja lo vendió (F2-01 §2.3)
                    elegido = "reasignado" if any(a[1].id != linea["lote_id"] for a in asignaciones) else "elegido"
            fila = VentaLineaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "venta_id": venta.id, "numero": linea["numero"],
                                    "producto_id": producto.id, "presentacion_id": presentacion.id, "descripcion": linea["descripcion"],
                                    "cantidad": linea["cantidad"], "unidades": linea["unidades"], "precio_unitario": linea["precio_unitario"],
                                    "bruto": linea["bruto"], "descuento": linea["descuento"], "impuesto_nombre": linea["impuesto_nombre"],
                                    "impuesto_valor": linea["impuesto_valor"], "total": linea["total"], "lote_elegido": elegido,
                                    # Trazabilidad de la promoción (F3-01 tarea 6.5): qué regla, cuánto y el detalle si hubo varias
                                    "promocion_id": como_uuid(linea["promocion"]["promocion_id"]),
                                    "descuento_promocion": linea["promocion"]["descuento"],
                                    "promociones": linea["promocion"]["aplicadas"] or None})
            self.db.add(fila)
            self.db.flush()
            filas[linea["numero"]] = fila
            if asignaciones:
                for mov in inventario.registrar_salida(producto, asignaciones, "venta", "venta", venta.id, permitir_negativo=sin_conexion):
                    self.db.add(VentaLineaLoteModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "venta_linea_id": fila.id,
                                                     "lote_id": mov.lote_id, "ubicacion_id": mov.ubicacion_id, "unidades": -mov.unidades,
                                                     "costo_unitario_milesimas": mov.costo_unitario_milesimas, "movimiento_id": mov.id}))

        if formulas:
            self.registrar_formulas(venta, formulas, filas)

        credito = None
        for metodo, valor, referencia in aplicados:
            self.db.add(PagoModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "venta_id": venta.id, "metodo_pago_id": metodo.id,
                                   "valor": valor, "referencia": referencia}))
            if metodo.tipo in SIN_DINERO:
                # El crédito y el saldo a favor no son dinero de la caja: no entran al arqueo
                continue
            self.db.add(MovimientoCajaModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "turno_id": turno.id,
                                             "metodo_pago_id": metodo.id, "tipo": "venta", "valor": valor, "venta_id": venta.id,
                                             "usuario_id": self.ctx["usuario_id"]}))

        if credito_plan:
            credito = ServicioCreditos(self.db, self.ctx).crear(venta, cliente, credito_plan["valor"], credito_plan, credito_autorizacion)
        if saldo_usado:
            ServicioCreditos(self.db, self.ctx).mover_saldo(cliente.id, -saldo_usado, "venta", venta_id=venta.id)

        reservado = bloques.usar(self.db, self.ctx["empresa_id"], caja.id, tipo, data.get("numero_reservado")) if sin_conexion else None
        documento = crear_documento(self.db, self.ctx["empresa_id"], caja.sede_id, venta.id, tipo, modo, caja.id, reservado=reservado)
        if sin_conexion and documento.estado == "pendiente":
            # El documento electrónico entra en contingencia desde la hora de la venta (48 h, F2-00 §6.2)
            documento.en_contingencia_desde = vendida_en
        if sin_conexion:
            self.alertas_sin_conexion(venta, faltantes, precio_distinto)
        self.db.flush()
        self.querys.audit("caja.venta.finalizar", "venta", venta.id, despues={
            "total": t["total"], "documento": NOMBRES[tipo], "numero": numero_visible(documento),
            **({"descuento_total": {"valor": t["descuento_total"], "motivo": motivo_descuento}} if t["descuento_total"] else {}), "pagos": [
                {"metodo": m.nombre, "valor": v} for m, v, _ in aplicados],
            **({"credito": {"total": credito.total, "plan": texto_plan(credito), "vence_en": str(credito.vence_en)}} if credito else {})},
            autorizacion_id=autorizaciones[0] if autorizaciones else (credito_autorizacion if credito else None), commit=False)
        respuesta = {
            "venta_id": venta.id, "total": t["total"], "recibido_efectivo": recibido, "cambio": cambio, "token": venta.token_publico,
            "enlace": enlace(venta.token_publico), "qr": qr_svg(enlace(venta.token_publico)), "abrir_cajon": recibido is not None,
            "documento": {"tipo": tipo, "nombre": NOMBRES[tipo], "numero": numero_visible(documento), "estado": documento.estado, "modo": modo},
            "credito": {"id": credito.id, "total": credito.total, "plan": texto_plan(credito), "vence_en": credito.vence_en,
                        "cuotas": credito_plan["cuotas"]} if credito else None,
        }
        resultado = idempotencia.guardar(self.db, self.ctx, 201, "Venta registrada.", respuesta)
        documento_id, documento_estado = documento.id, documento.estado
        self.db.commit()
        if documento_estado == "pendiente":
            # Facturación después de la venta y fuera de la petición (RG-19, F2-00 §6.2)
            from Utils.emision import enviar_en_segundo_plano
            enviar_en_segundo_plano(self.ctx["empresa_id"], documento_id)
        if canal == "correo" and campos["comprobante_destino"] and "@" in campos["comprobante_destino"]:
            self.enviar_correo(campos["comprobante_destino"], enlace(venta.token_publico))
        return resultado

    def enviar_correo(self, destino: str, url: str):
        """ El correo sale en segundo plano (F2-01 §3.6): la caja no espera al servidor de correo """
        from Utils.correo import enviar_aparte
        from Models.empresa_model import EmpresaModel
        nombre = self.db.get(EmpresaModel, self.ctx["empresa_id"]).nombre_comercial
        enviar_aparte(destino, f"Tu comprobante de {nombre}", f"Hola. Gracias por tu compra en {nombre}.\n\nVe tu comprobante aquí:\n\n{url}\n")

    # ---------- Comprobante ----------

    def comprobante(self, data: dict):
        """ Reimpresión (Ctrl+R) o consulta de una venta finalizada de la empresa """
        venta = self.querys.get_own(VentaModel, data["venta_id"], "venta")
        if not venta.finalizada_en:
            raise CustomException("La venta no está finalizada.", 409)
        datos = datos_comprobante(self.db, venta)
        return self.tools.output(200, "Comprobante.", {**datos, "texto": tiquete_texto(datos)})

    def ultima(self, data: dict):
        caja = self.querys.caja_de_terminal()
        venta = self.querys.scoped(VentaModel).filter(VentaModel.caja_id == caja.id, VentaModel.finalizada_en.isnot(None)).order_by(
            VentaModel.finalizada_en.desc()).first()
        if not venta:
            raise CustomException("Esta caja aún no tiene ventas.", 404)
        datos = datos_comprobante(self.db, venta)
        return self.tools.output(200, "Último comprobante.", {**datos, "venta_id": venta.id, "texto": tiquete_texto(datos)})
