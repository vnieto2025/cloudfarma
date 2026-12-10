import json
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import func, text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now, fecha_local, DEFAULT_TIMEZONE
from Utils.facturacion import modo_de, documento_previsto, topes, NOMBRES, LEYENDA_BASICO, numero_visible
from Utils.parametros import parametro
from Utils.cifrado import cifrar, descifrar
from Utils import totp, conectores
from Utils.emision import procesar, conector_de, POR_ENVIAR
from Querys.base import Querys
from Models.config_facturacion_model import ConfigFacturacionModel, MODOS
from Models.numeracion_model import NumeracionModel, TIPOS_NUMERACION
from Models.documento_venta_model import DocumentoVentaModel
from Models.historial_modo_facturacion_model import HistorialModoFacturacionModel
from Models.declaracion_regimen_model import DeclaracionRegimenModel
from Models.sede_model import SedeModel
from Models.caja_model import CajaModel
from Models.usuario_model import UsuarioModel
from Models.venta_model import VentaModel

INTERNOS = ("comprobante_interno", "devolucion_interna")
# Documentos que exige cada modo para poder activarlo (las notas van con la numeración del proveedor si no hay rango propio
# [POR VERIFICAR con el proveedor real si las notas necesitan rango propio])
EXIGIDOS = {"pos_electronico": ["tiquete_pos", "factura"], "factura_electronica": ["factura"]}
NOMBRES_MODO = {"basico": "Básico", "pos_electronico": "POS electrónico", "factura_electronica": "Facturación electrónica"}
VERSION_DECLARACION = "2026-1"
TEXTO_DECLARACION = ("Declaro que mi negocio no está obligado a expedir factura electrónica y que esta decisión es mi responsabilidad.")
CONTINGENCIA_HORAS = 48


class Facturacion:
    """ Configuración → Facturación (F2-00 §9, §10, §12 y §13): proveedor, cambio de modo con 2FA, declaración de régimen,
        numeraciones con alertas, bandeja de documentos con problema y reenvío, tope de no obligados y alertas de contingencia.
        Las credenciales del proveedor nunca salen en una respuesta ni en la auditoría (F2-00 §14.14) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    @property
    def empresa_id(self):
        return self.ctx["empresa_id"]

    def configuracion(self) -> ConfigFacturacionModel:
        config = self.db.get(ConfigFacturacionModel, self.empresa_id)
        if not config:
            config = ConfigFacturacionModel({"empresa_id": self.empresa_id, "modo": "basico"})
            self.db.add(config)
            self.db.flush()
        return config

    # ---------- Consulta general ----------

    def config(self, data: dict):
        config = self.db.get(ConfigFacturacionModel, self.empresa_id)
        modo = modo_de(self.db, self.empresa_id)
        historial = self.querys.scoped(HistorialModoFacturacionModel).order_by(HistorialModoFacturacionModel.vigente_desde.desc()).limit(10).all()
        usuarios = {u.id: u.nombre for u in self.db.query(UsuarioModel).filter(UsuarioModel.id.in_({h.usuario_id for h in historial} or {None})).all()}
        return self.tools.output(200, "Facturación.", {
            "modo": modo, "modos": [{"codigo": m, "nombre": NOMBRES_MODO[m], "requisitos": self.requisitos(m) if m != modo else []} for m in MODOS],
            # Nunca las credenciales: solo si hay y cuándo se probaron
            "conector": config.conector if config else None, "credenciales_configuradas": bool(config and config.credenciales_cifradas),
            "conector_probado_en": config.conector_probado_en if config else None,
            "conectores": [{"codigo": k, "nombre": v} for k, v in conectores.NOMBRES_CONECTOR.items()],
            **topes(self.db, self.empresa_id), "leyenda_basico": LEYENDA_BASICO, "texto_declaracion": TEXTO_DECLARACION,
            "numeraciones": self.lista_numeraciones(),
            "tope": self.calcular_tope(),
            "historial": [{"modo_anterior": h.modo_anterior, "modo_nuevo": h.modo_nuevo, "motivo": h.motivo, "usuario": usuarios.get(h.usuario_id),
                           "fecha": h.vigente_desde} for h in historial],
            "alertas": self.calcular_alertas(),
        })

    def documento_previsto(self, data: dict):
        return self.tools.output(200, "Documento previsto.", documento_previsto(
            self.db, self.empresa_id, int(data.get("total") or 0), data.get("pide_factura") is True))

    # ---------- Proveedor ----------

    def guardar_conector(self, data: dict):
        codigo = data["conector"]
        if codigo not in conectores.CONECTORES:
            raise CustomException("Ese proveedor no está disponible.")
        credenciales = data.get("credenciales") or {}
        if not isinstance(credenciales, dict) or not credenciales:
            raise CustomException("Escriba las credenciales del proveedor.")
        config = self.configuracion()
        anterior = config.conector
        config.conector = codigo
        config.credenciales_cifradas = cifrar(json.dumps(credenciales))
        # Credenciales nuevas: hay que probarlas otra vez antes de cambiar de modo
        config.conector_probado_en = None
        config.actualizado_en = now()
        self.db.flush()
        self.querys.audit("facturacion.conector.guardar", "config_facturacion", self.empresa_id,
                          antes={"conector": anterior}, despues={"conector": codigo, "credenciales": "(cifradas)"}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Proveedor guardado. Pruebe la conexión.", {"conector": codigo, "credenciales_configuradas": True})

    def probar(self, data: dict):
        config = self.configuracion()
        if not config.conector or not config.credenciales_cifradas:
            raise CustomException("Primero guarde el proveedor y sus credenciales.")
        conector = conector_de(self.db, self.empresa_id)
        try:
            bien = conector.probar_credenciales()
        except conectores.ConexionCaida:
            raise CustomException("El proveedor no responde. Intente de nuevo en unos minutos.", 409, {"codigo": "proveedor_caido"})
        if not bien:
            raise CustomException("El proveedor rechazó las credenciales: revíselas.", 409, {"codigo": "credenciales_invalidas"})
        config.conector_probado_en = now()
        self.querys.audit("facturacion.conector.probar", "config_facturacion", self.empresa_id, despues={"resultado": "ok"}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Conexión con el proveedor correcta.", {"conector_probado_en": config.conector_probado_en})

    # ---------- Cambio de modo (F2-00 §9) ----------

    def requisitos(self, modo: str) -> list:
        """ Lo que falta para poder pasar a ese modo (lista en lenguaje claro) """
        pendientes = []
        config = self.db.get(ConfigFacturacionModel, self.empresa_id)
        if modo != "basico":
            if not config or not config.conector or not config.credenciales_cifradas:
                pendientes.append("Configure el proveedor de facturación electrónica.")
            elif not config.conector_probado_en:
                pendientes.append("Pruebe la conexión con el proveedor.")
            hoy = fecha_local()
            for sede in self.querys.scoped(SedeModel).filter(SedeModel.activo.is_(True)).all():
                for tipo in EXIGIDOS[modo]:
                    vigente = self.querys.scoped(NumeracionModel).filter(
                        NumeracionModel.sede_id == sede.id, NumeracionModel.tipo == tipo, NumeracionModel.activo.is_(True),
                        (NumeracionModel.vigente_desde.is_(None)) | (NumeracionModel.vigente_desde <= hoy),
                        (NumeracionModel.vigente_hasta.is_(None)) | (NumeracionModel.vigente_hasta >= hoy),
                        (NumeracionModel.hasta.is_(None)) | (NumeracionModel.siguiente <= NumeracionModel.hasta)).first()
                    if not vigente:
                        pendientes.append(f"Cargue una numeración vigente de {NOMBRES[tipo].lower()} para {sede.nombre}.")
        sin_transmitir = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.estado.in_(POR_ENVIAR)).count()
        if sin_transmitir:
            pendientes.append(f"Hay {sin_transmitir} documento{'s' if sin_transmitir != 1 else ''} sin transmitir: resuélvalos antes de cambiar el modo.")
        return pendientes

    def verificar_codigo(self, codigo):
        """ Verificación en dos pasos en el momento del cambio (F2-00 §9) """
        usuario = self.db.query(UsuarioModel).filter(UsuarioModel.id == self.ctx["usuario_id"]).with_for_update().one()
        if not usuario.mfa_activo:
            raise CustomException("Active la verificación en dos pasos en Mi cuenta para cambiar el modo.", 409, {"codigo": "sin_2fa"})
        paso = totp.verificar(descifrar(usuario.mfa_totp_secreto), codigo, usuario.mfa_ultimo_paso)
        if paso is None:
            raise CustomException("El código de verificación no es correcto o ya se usó. Espere el siguiente.", 401, {"codigo": "codigo_2fa"})
        usuario.mfa_ultimo_paso = paso

    def cambiar_modo(self, data: dict):
        nuevo = data["modo"]
        motivo = clean_text(data.get("motivo"))
        if not motivo or len(motivo) < 5:
            raise CustomException("Escriba el motivo del cambio.")
        config = self.configuracion()
        anterior = config.modo
        if nuevo == anterior:
            raise CustomException(f"La empresa ya está en modo {NOMBRES_MODO[nuevo]}.")
        faltan = self.requisitos(nuevo)
        if faltan:
            raise CustomException("Antes de cambiar el modo falta: " + " ".join(faltan), 409, {"codigo": "requisitos", "faltan": faltan})
        if nuevo == "basico" and data.get("acepta_declaracion") is not True:
            raise CustomException("Para pasar a Básico debe aceptar la declaración de régimen.", 400, {"codigo": "declaracion"})
        self.verificar_codigo(data.get("codigo"))
        config.modo = nuevo
        config.actualizado_en = now()
        self.db.add(HistorialModoFacturacionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "modo_anterior": anterior, "modo_nuevo": nuevo,
                                                   "motivo": motivo, "usuario_id": self.ctx["usuario_id"]}))
        if nuevo == "basico":
            self.registrar_declaracion()
        # Los bloques de números de las cajas eran del modo anterior: se liberan y lo no usado queda como salto (F2-00 §8)
        from Utils import bloques
        saltos = bloques.liberar(self.db, self.empresa_id)
        if saltos:
            self.querys.audit("facturacion.numeracion.saltos", "config_facturacion", self.empresa_id,
                              motivo="Números reservados por las cajas sin usar al cambiar el modo", despues={"saltos": saltos}, commit=False)
        self.db.flush()
        self.querys.audit("facturacion.modo.cambiar", "config_facturacion", self.empresa_id, motivo=motivo,
                          antes={"modo": anterior}, despues={"modo": nuevo}, commit=False)
        self.db.commit()
        return self.tools.output(200, f"Modo cambiado a {NOMBRES_MODO[nuevo]}. Aplica desde la próxima venta.", {"modo": nuevo})

    # ---------- Declaración de régimen (F2-00 §10) ----------

    def registrar_declaracion(self):
        self.db.add(DeclaracionRegimenModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "anio": fecha_local().year,
                                             "version_texto": VERSION_DECLARACION, "usuario_id": self.ctx["usuario_id"], "ip": self.ctx.get("ip")}))
        self.querys.audit("facturacion.declaracion", "config_facturacion", self.empresa_id,
                          despues={"anio": fecha_local().year, "version": VERSION_DECLARACION, "texto": TEXTO_DECLARACION}, commit=False)

    def declarar(self, data: dict):
        if data.get("acepta") is not True:
            raise CustomException("Marque la declaración para continuar.")
        if modo_de(self.db, self.empresa_id) != "basico":
            raise CustomException("La declaración solo aplica en el modo Básico.", 409)
        self.registrar_declaracion()
        self.db.commit()
        return self.tools.output(201, "Declaración registrada.", {"anio": fecha_local().year})

    # ---------- Tope de no obligados (F2-00 §10.3) ----------

    def calcular_tope(self) -> dict:
        hoy = fecha_local()
        inicio = datetime.combine(date(hoy.year, 1, 1), time.min, tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
        ventas = self.querys.scoped(VentaModel).with_entities(func.coalesce(func.sum(VentaModel.total), 0)).filter(
            VentaModel.estado.in_(("finalizada", "con_devolucion")), VentaModel.finalizada_en >= inicio).scalar()
        devuelto = self.db.execute(text("SELECT coalesce(sum(d.total), 0) FROM devolucion d WHERE d.empresa_id = :e AND d.tipo = 'devolucion' "
                                        "AND d.creado_en >= :i"), {"e": self.empresa_id, "i": inicio}).scalar()
        acumulado = int(ventas) - int(devuelto)
        uvt = int((parametro(self.db, self.empresa_id, "uvt") or {}).get("valor", 0))
        tope_uvt = int((parametro(self.db, self.empresa_id, "tope_no_obligado_uvt") or {}).get("valor", 3500))
        tope = uvt * tope_uvt
        pct = round(acumulado * 100 / tope, 1) if tope else 0
        ultima = self.querys.scoped(DeclaracionRegimenModel).order_by(DeclaracionRegimenModel.aceptada_en.desc()).first()
        return {"anio": hoy.year, "acumulado": acumulado, "tope": tope, "tope_uvt": tope_uvt, "pct": pct,
                "nivel": "superado" if pct >= 100 else "aviso" if pct >= 80 else "normal",
                "declaracion": {"anio": ultima.anio, "fecha": ultima.aceptada_en} if ultima else None,
                "declaracion_vigente": bool(ultima and ultima.anio == hoy.year)}

    def tope(self, data: dict):
        return self.tools.output(200, "Tope de no obligados.", self.calcular_tope())

    # ---------- Numeraciones (F2-00 §8) ----------

    def lista_numeraciones(self) -> list:
        sedes = {s.id: s.nombre for s in self.querys.scoped(SedeModel).all()}
        cajas = {c.id: c.nombre for c in self.querys.scoped(CajaModel).all()}
        hoy = fecha_local()
        filas = []
        for n in self.querys.scoped(NumeracionModel).order_by(NumeracionModel.sede_id, NumeracionModel.tipo, NumeracionModel.desde).all():
            usados = n.siguiente - n.desde
            capacidad = (n.hasta - n.desde + 1) if n.hasta else None
            pct = round(usados * 100 / capacidad, 1) if capacidad else None
            dias = (n.vigente_hasta - hoy).days if n.vigente_hasta else None
            alerta = None
            if n.activo:
                if capacidad and n.siguiente > n.hasta:
                    alerta = "Agotado: cargue un rango nuevo."
                elif dias is not None and dias < 0:
                    alerta = "Vencido: cargue un rango nuevo."
                elif pct is not None and pct >= 95:
                    alerta = f"Usado al {pct:.0f} %: cargue un rango nuevo."
                elif pct is not None and pct >= 80:
                    alerta = f"Usado al {pct:.0f} %."
                elif dias is not None and dias <= 30:
                    alerta = f"Vence en {dias} días."
            filas.append({"id": n.id, "sede_id": n.sede_id, "sede": sedes.get(n.sede_id), "caja_id": n.caja_id, "caja": cajas.get(n.caja_id),
                          "tipo": n.tipo, "nombre": NOMBRES.get(n.tipo), "prefijo": n.prefijo, "desde": n.desde, "hasta": n.hasta,
                          "siguiente": n.siguiente, "usados": usados, "pct": pct, "resolucion_numero": n.resolucion_numero,
                          "resolucion_fecha": n.resolucion_fecha, "vigente_desde": n.vigente_desde, "vigente_hasta": n.vigente_hasta,
                          "dias_restantes": dias, "activo": n.activo, "alerta": alerta, "interno": n.tipo in INTERNOS})
        return filas

    def numeraciones(self, data: dict):
        return self.tools.output(200, "Numeraciones.", self.lista_numeraciones())

    def guardar_numeracion(self, data: dict):
        """ Rango nuevo. Uno en uso no se edita (dos cajas no pueden repetir número): se desactiva y se carga otro """
        tipo = data["tipo"]
        sede = self.querys.get_own(SedeModel, data["sede_id"], "sede")
        caja_id = como_uuid(data.get("caja_id"))
        if caja_id:
            caja = self.querys.get_own(CajaModel, caja_id, "caja")
            if caja.sede_id != sede.id:
                raise CustomException("La caja no es de esa sede.")
        desde, hasta = int(data["desde"]), (int(data["hasta"]) if data.get("hasta") not in (None, "") else None)
        prefijo = (clean_text(data.get("prefijo")) or "").upper()
        if not prefijo:
            raise CustomException("Escriba el prefijo.")
        campos = {"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede.id, "caja_id": caja_id, "tipo": tipo, "prefijo": prefijo,
                  "desde": desde, "hasta": hasta, "siguiente": desde, "activo": True}
        if tipo not in INTERNOS:
            faltan = [n for n, v in (("número hasta", hasta), ("número de resolución", data.get("resolucion_numero")),
                                     ("fecha de resolución", data.get("resolucion_fecha")), ("vigente hasta", data.get("vigente_hasta"))) if not v]
            if faltan:
                raise CustomException("Para un rango de la DIAN falta: " + ", ".join(faltan) + ".")
            campos.update({"resolucion_numero": clean_text(data["resolucion_numero"]), "resolucion_fecha": date.fromisoformat(data["resolucion_fecha"]),
                           "vigente_desde": date.fromisoformat(data["vigente_desde"]) if data.get("vigente_desde") else None,
                           "vigente_hasta": date.fromisoformat(data["vigente_hasta"])})
            if campos["vigente_desde"] and campos["vigente_desde"] > campos["vigente_hasta"]:
                raise CustomException("La vigencia termina antes de empezar.")
        if hasta is not None and hasta < desde:
            raise CustomException("El número final debe ser mayor o igual que el inicial.")
        # Dos rangos activos del mismo tipo y prefijo no se pueden cruzar
        cruce = self.querys.scoped(NumeracionModel).filter(
            NumeracionModel.tipo == tipo, NumeracionModel.prefijo == prefijo, NumeracionModel.activo.is_(True),
            NumeracionModel.desde <= (hasta if hasta is not None else 10 ** 15),
            (NumeracionModel.hasta.is_(None)) | (NumeracionModel.hasta >= desde)).first()
        if cruce:
            raise CustomException(f"Ese rango se cruza con el {cruce.prefijo} {cruce.desde}–{cruce.hasta or '…'} que ya está activo.", 409)
        numeracion = NumeracionModel(campos)
        self.db.add(numeracion)
        self.db.flush()
        self.querys.audit("facturacion.numeracion.crear", "numeracion", numeracion.id, despues={
            "tipo": tipo, "prefijo": prefijo, "desde": desde, "hasta": hasta, "resolucion": campos.get("resolucion_numero"), "sede": sede.nombre},
            commit=False)
        self.db.commit()
        return self.tools.output(201, "Numeración guardada.", next(n for n in self.lista_numeraciones() if n["id"] == numeracion.id))

    def estado_numeracion(self, data: dict):
        numeracion = self.querys.get_own(NumeracionModel, data["numeracion_id"], "numeración")
        activo = data["activo"] is True
        if numeracion.tipo in INTERNOS and not activo:
            otro = self.querys.scoped(NumeracionModel).filter(NumeracionModel.sede_id == numeracion.sede_id, NumeracionModel.tipo == numeracion.tipo,
                                                              NumeracionModel.activo.is_(True), NumeracionModel.id != numeracion.id).first()
            if not otro:
                raise CustomException("Es el único consecutivo interno de la sede: no se puede desactivar.", 409)
        numeracion.activo = activo
        self.querys.audit("facturacion.numeracion.estado", "numeracion", numeracion.id, despues={"activo": activo}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Numeración actualizada.")

    # ---------- Bandeja de documentos y reenvío (F2-00 §6) ----------

    def documentos(self, data: dict):
        estado = data.get("estado") or "problema"
        query = self.querys.scoped(DocumentoVentaModel)
        if estado == "problema":
            query = query.filter(DocumentoVentaModel.estado.in_(("pendiente", "error_temporal", "contingencia", "rechazado")),
                                 DocumentoVentaModel.tipo.notin_(INTERNOS))
        else:
            query = query.filter(DocumentoVentaModel.estado == estado)
        documentos = query.order_by(DocumentoVentaModel.creado_en).limit(200).all()
        ventas = {v.id: v for v in self.querys.scoped(VentaModel).filter(VentaModel.id.in_([d.venta_id for d in documentos] or [None])).all()}
        ahora = now()
        horas = int((parametro(self.db, self.empresa_id, "contingencia_horas") or {}).get("valor", CONTINGENCIA_HORAS))
        return self.tools.output(200, "Documentos.", [{
            "id": d.id, "venta_id": d.venta_id, "tipo": d.tipo, "nombre": NOMBRES.get(d.tipo), "numero": numero_visible(d), "estado": d.estado,
            "mensaje": d.ultimo_mensaje, "intentos": d.intentos, "creado_en": d.creado_en, "total": ventas[d.venta_id].total if d.venta_id in ventas else None,
            "en_contingencia_desde": d.en_contingencia_desde, "proximo_intento_en": d.proximo_intento_en,
            "horas_restantes": round(horas - (ahora - d.en_contingencia_desde).total_seconds() / 3600, 1) if d.en_contingencia_desde else None,
            "es_nota": d.documento_origen_id is not None,
        } for d in documentos])

    def reenviar(self, data: dict):
        """ Reenvío manual (idempotente: el proveedor reconoce el mismo documento) """
        documento = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.id == como_uuid(data["documento_id"])).with_for_update().first()
        if not documento:
            raise CustomException("El documento no existe.", 404)
        if documento.estado in ("emitido", "validado"):
            raise CustomException("Ese documento ya está validado.", 409)
        estado = procesar(self.db, documento)
        self.querys.audit("facturacion.documento.reenviar", "documento_venta", documento.id, despues={"estado": estado}, commit=False)
        self.db.commit()
        mensajes = {"validado": "Documento validado.", "contingencia": "El proveedor sigue sin responder: queda en contingencia.",
                    "rechazado": "El documento fue rechazado otra vez.", "error_temporal": "El proveedor respondió con un error temporal: se reintenta solo."}
        return self.tools.output(200, mensajes.get(estado, "Documento en cola."), {"estado": estado, "mensaje": documento.ultimo_mensaje})

    # ---------- Alertas (caja y tablero, F2-00 §6.2, §8 y §10) ----------

    def calcular_alertas(self) -> dict:
        horas = int((parametro(self.db, self.empresa_id, "contingencia_horas") or {}).get("valor", CONTINGENCIA_HORAS))
        sin_enviar = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.estado.in_(POR_ENVIAR),
                                                                    DocumentoVentaModel.tipo.notin_(INTERNOS))
        cantidad = sin_enviar.count()
        antiguo = sin_enviar.filter(DocumentoVentaModel.en_contingencia_desde.isnot(None)).with_entities(
            func.min(DocumentoVentaModel.en_contingencia_desde)).scalar()
        restantes = round(horas - (now() - antiguo).total_seconds() / 3600, 1) if antiguo else None
        rechazados = self.querys.scoped(DocumentoVentaModel).filter(DocumentoVentaModel.estado == "rechazado").count()
        rangos = [{"numeracion": f"{n['nombre']} {n['prefijo']} · {n['sede']}", "alerta": n["alerta"]} for n in self.lista_numeraciones()
                  if n["alerta"] and not n["interno"]]
        modo = modo_de(self.db, self.empresa_id)
        return {
            "modo": modo,
            "contingencia": {"documentos": cantidad, "desde": antiguo, "horas_restantes": restantes, "horas": horas,
                             "alarma": restantes is not None and restantes < 6},
            "rechazados": rechazados, "rangos": rangos,
            "tope": self.calcular_tope() if modo == "basico" else None,
        }

    def alertas(self, data: dict):
        return self.tools.output(200, "Alertas de facturación.", self.calcular_alertas())
