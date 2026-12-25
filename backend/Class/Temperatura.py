"""
Registro de temperatura y humedad (11-11, F4-01 bloque 3).

- **Áreas** por sede (ambiente, nevera u otra) con su rango y los horarios de las tomas (3 al día por defecto). Los rangos
  sugeridos son una ayuda para empezar [POR VERIFICAR con el regente y la norma vigente]; la droguería los ajusta.
- **Tomas** de solo inserción. Una equivocada se anula con motivo (toma_anulacion) y se registra otra: la planilla muestra las dos.
- Fuera de rango, la toma exige la **novedad**: causa y acción (RN-TEM-02).
- Una toma que no se registró a su hora más el margen (temperatura_margen_minutos) queda como **alerta** hasta que se registre.
- El módulo se activa por empresa (temperatura_activa); apagado, sus permisos no cuentan (Utils/contexto).
- origen = 'manual': los sensores de la fase 2 del módulo llegan con su propio origen.
"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, fecha_local, now, to_local, DEFAULT_TIMEZONE
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils import idempotencia
from Querys.base import Querys
from Models.area_condicion_model import AreaCondicionModel, TIPOS_AREA
from Models.toma_condicion_model import TomaCondicionModel, TomaAnulacionModel
from Models.usuario_model import UsuarioModel

ZONA = ZoneInfo(DEFAULT_TIMEZONE)
HORARIOS_DEFECTO = [{"hora": "08:00", "nombre": "Mañana"}, {"hora": "12:00", "nombre": "Mediodía"}, {"hora": "16:00", "nombre": "Tarde"}]
# Rangos sugeridos para empezar [POR VERIFICAR con el regente: dependen de lo que pida cada fabricante y de la norma vigente]
AREAS_SUGERIDAS = [
    {"nombre": "Ambiente", "tipo": "ambiente", "temperatura_min": 150, "temperatura_max": 300, "humedad_min": 35, "humedad_max": 70},
    {"nombre": "Nevera", "tipo": "nevera", "temperatura_min": 20, "temperatura_max": 80, "humedad_min": None, "humedad_max": None},
]
DIAS_GRAFICO = 14
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def decimas(valor, nombre="La temperatura") -> int:
    """ "4,5", "-2.3" o 4.5 -> décimas de grado (45, -23, 45). Entre -50 y 60 °C """
    if valor is None or isinstance(valor, bool) or str(valor).strip() == "":
        raise CustomException(f"{nombre} es obligatoria.")
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except ValueError:
        raise CustomException(f"{nombre} no es un número válido.")
    if not -50 <= numero <= 60:
        raise CustomException(f"{nombre} debe estar entre -50 y 60 °C.")
    return int(round(numero * 10))


def porcentaje(valor, nombre="La humedad"):
    if valor is None or str(valor).strip() == "":
        return None
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except ValueError:
        raise CustomException(f"{nombre} no es un número válido.")
    if not 0 <= numero <= 100:
        raise CustomException(f"{nombre} debe estar entre 0 y 100 %.")
    return int(round(numero))


def grados(d) -> str:
    if d is None:
        return ""
    return f"{d / 10:.1f}".replace(".", ",") + " °C"


def hora_legible(hora: str) -> str:
    """ "16:00" -> "4:00 p. m." """
    h, m = (int(x) for x in hora.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'a. m.' if h < 12 else 'p. m.'}"


def texto_rango(area) -> str:
    rango = f"{grados(area.temperatura_min)[:-3]} a {grados(area.temperatura_max)}"
    if area.humedad_min is not None:
        rango += f" · {area.humedad_min} a {area.humedad_max} %"
    return rango


def momento_de(fecha: date, hora: str) -> datetime:
    h, m = (int(x) for x in hora.split(":"))
    return datetime.combine(fecha, time(h, m), tzinfo=ZONA)


class Temperatura:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    # ---------- Parámetros y sede ----------

    def valor(self, clave: str):
        defecto = PARAMETROS_EMPRESA[clave]
        return (parametro(self.db, self.empresa_id, clave, defecto=defecto) or defecto).get("valor", defecto.get("valor"))

    def activo(self) -> bool:
        return bool(self.valor("temperatura_activa"))

    def margen(self) -> int:
        return int(self.valor("temperatura_margen_minutos") or 0)

    def sede(self, data: dict):
        from Class.Ubicacion import Ubicacion
        return Ubicacion(self.db, self.ctx).sede(data)

    def areas_de(self, sede_id, todas=False) -> list:
        consulta = self.querys.scoped(AreaCondicionModel).filter(AreaCondicionModel.sede_id == sede_id)
        if not todas:
            consulta = consulta.filter(AreaCondicionModel.activo.is_(True))
        return consulta.order_by(AreaCondicionModel.orden, AreaCondicionModel.nombre).all()

    @staticmethod
    def area_publica(a: AreaCondicionModel) -> dict:
        return {"id": a.id, "nombre": a.nombre, "tipo": a.tipo, "tipo_nombre": TIPOS_AREA[a.tipo],
                "temperatura_min": a.temperatura_min / 10, "temperatura_max": a.temperatura_max / 10,
                "humedad_min": a.humedad_min, "humedad_max": a.humedad_max, "horarios": a.horarios, "orden": a.orden, "activo": a.activo,
                "rango": texto_rango(a)}

    # ---------- Tomas ----------

    def tomas_entre(self, sede_id, desde: date, hasta: date, area_id=None) -> list:
        filas = self.db.execute(text("""
            SELECT t.id, t.area_id, t.fecha, t.momento, t.temperatura, t.humedad, t.rango, t.fuera_de_rango, t.novedad_causa,
                   t.novedad_accion, t.origen, t.creado_en, u.nombre, an.motivo, an.creado_en, ua.nombre
            FROM toma_condicion t JOIN usuario u ON u.id = t.usuario_id
            LEFT JOIN toma_anulacion an ON an.toma_id = t.id LEFT JOIN usuario ua ON ua.id = an.usuario_id
            WHERE t.empresa_id = :e AND t.sede_id = :s AND t.fecha BETWEEN :d AND :h AND (CAST(:a AS uuid) IS NULL OR t.area_id = :a)
            ORDER BY t.fecha, t.momento, t.creado_en"""), {"e": self.empresa_id, "s": sede_id, "d": desde, "h": hasta,
                                                            "a": str(area_id) if area_id else None}).all()
        return [{"id": f[0], "area_id": f[1], "fecha": f[2], "momento": f[3], "temperatura": f[4], "humedad": f[5], "rango": f[6],
                 "fuera_de_rango": f[7], "novedad_causa": f[8], "novedad_accion": f[9], "origen": f[10], "registrada_en": f[11],
                 "usuario": f[12], "anulada": {"motivo": f[13], "en": f[14], "por": f[15]} if f[13] else None} for f in filas]

    @staticmethod
    def toma_publica(t: dict) -> dict:
        return {**t, "temperatura": t["temperatura"] / 10, "temperatura_texto": grados(t["temperatura"])}

    def valida(self, area_id, fecha: date, momento: str):
        return self.db.execute(text("""
            SELECT t.id FROM toma_condicion t WHERE t.empresa_id = :e AND t.area_id = :a AND t.fecha = :f AND t.momento = :m
            AND NOT EXISTS (SELECT 1 FROM toma_anulacion an WHERE an.toma_id = t.id)"""),
                               {"e": self.empresa_id, "a": area_id, "f": fecha, "m": momento}).scalar()

    def registrar(self, data: dict):
        guardada = idempotencia.reservar(self.db, self.ctx, "/temperatura/registrar", data)
        if guardada:
            return guardada
        area = self.querys.get_own(AreaCondicionModel, data["area_id"], "área")
        self.sede({"sede_id": area.sede_id})
        if not area.activo:
            raise CustomException("Esa área está inactiva.", 409)
        hoy = fecha_local()
        fecha = date.fromisoformat(str(data["fecha"])[:10]) if data.get("fecha") else hoy
        if fecha > hoy:
            raise CustomException("No se registran tomas de días que no han llegado.", 409)
        if (hoy - fecha).days > 7:
            raise CustomException("Solo se registran tomas de los últimos 7 días.", 409)
        momento = data["momento"]
        horario = next((h for h in area.horarios if h["hora"] == momento), None)
        if not horario:
            raise CustomException("Esa hora no está en los horarios del área.", 409)
        temperatura = decimas(data.get("temperatura"))
        humedad = porcentaje(data.get("humedad"))
        if area.humedad_min is not None and humedad is None:
            raise CustomException(f"Registra también la humedad de {area.nombre}.", 409)
        fuera = not area.temperatura_min <= temperatura <= area.temperatura_max or (
            area.humedad_min is not None and humedad is not None and not area.humedad_min <= humedad <= area.humedad_max)
        causa, accion = clean_text(data.get("novedad_causa")), clean_text(data.get("novedad_accion"))
        if fuera and not (causa and accion):
            raise CustomException(f"Fuera de rango ({texto_rango(area)}): registra la causa y la acción tomada.", 409,
                                  {"codigo": "falta_novedad", "rango": texto_rango(area)})
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"toma:{area.id}:{fecha}:{momento}"})
        if self.valida(area.id, fecha, momento):
            raise CustomException(f"Ya hay una toma de {horario['nombre'].lower()} en {area.nombre} ese día. Si está equivocada, anúlala "
                                  "y registra otra.", 409, {"codigo": "toma_repetida"})
        toma = TomaCondicionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": area.sede_id, "area_id": area.id,
                                   "fecha": fecha, "momento": momento, "temperatura": temperatura, "humedad": humedad,
                                   "rango": texto_rango(area), "fuera_de_rango": fuera, "novedad_causa": causa if fuera else None,
                                   "novedad_accion": accion if fuera else None, "origen": "manual", "usuario_id": self.ctx["usuario_id"]})
        self.db.add(toma)
        self.db.flush()
        self.querys.audit("temperatura.toma.registrar", "toma_condicion", toma.id, despues={
            "area": area.nombre, "fecha": fecha.isoformat(), "momento": momento, "temperatura": grados(temperatura), "humedad": humedad,
            "fuera_de_rango": fuera}, motivo=causa if fuera else None, commit=False)
        respuesta = idempotencia.guardar(self.db, self.ctx, 201, "Toma fuera de rango registrada con su novedad." if fuera else "Toma registrada.",
                                         {"id": toma.id, "fuera_de_rango": fuera})
        self.db.commit()
        self.recalcular_alertas(area.sede_id)
        return respuesta

    def anular(self, data: dict):
        toma = self.querys.get_own(TomaCondicionModel, data["toma_id"], "toma")
        self.sede({"sede_id": toma.sede_id})
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"toma:{toma.area_id}:{toma.fecha}:{toma.momento}"})
        if self.querys.scoped(TomaAnulacionModel).filter(TomaAnulacionModel.toma_id == toma.id).first():
            raise CustomException("Esa toma ya está anulada.", 409)
        motivo = clean_text(data["motivo"])
        anulacion = TomaAnulacionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "toma_id": toma.id, "motivo": motivo,
                                        "usuario_id": self.ctx["usuario_id"]})
        self.db.add(anulacion)
        self.querys.audit("temperatura.toma.anular", "toma_condicion", toma.id, antes={
            "fecha": toma.fecha.isoformat(), "momento": toma.momento, "temperatura": grados(toma.temperatura)}, motivo=motivo, commit=False)
        self.db.commit()
        self.recalcular_alertas(toma.sede_id)
        return self.tools.output(200, "Toma anulada. Registra la correcta.", {"id": toma.id})

    def recalcular_alertas(self, sede_id):
        """ La alerta de toma pendiente se quita apenas se registra (no espera los 5 minutos de la sincronización) """
        from Utils.alertas import ServicioAlertas
        from Models.sede_model import SedeModel
        sede = self.db.get(SedeModel, sede_id)
        ServicioAlertas(self.db, self.ctx).reemplazar(sede, ["temperatura_pendiente", "temperatura_fuera"], self.alertas(sede))

    # ---------- Áreas (3.1) ----------

    def areas(self, data: dict):
        sede = self.sede(data)
        return self.tools.output(200, "Áreas.", [self.area_publica(a) for a in self.areas_de(sede.id, todas=True)])

    def guardar_area(self, data: dict):
        sede = self.sede(data)
        area_id = como_uuid(data.get("area_id"))
        area = self.querys.get_own(AreaCondicionModel, area_id, "área", lock=True) if area_id else None
        if area and area.sede_id != sede.id:
            raise CustomException("Esa área es de otra sede.", 409)
        minimo, maximo = decimas(data.get("temperatura_min"), "La temperatura mínima"), decimas(data.get("temperatura_max"), "La temperatura máxima")
        if maximo <= minimo:
            raise CustomException("La temperatura máxima debe ser mayor que la mínima.")
        hmin, hmax = porcentaje(data.get("humedad_min"), "La humedad mínima"), porcentaje(data.get("humedad_max"), "La humedad máxima")
        if (hmin is None) != (hmax is None):
            raise CustomException("Indica la humedad mínima y la máxima, o ninguna.")
        if hmin is not None and hmax <= hmin:
            raise CustomException("La humedad máxima debe ser mayor que la mínima.")
        horarios = []
        for h in data.get("horarios") or []:
            hora, nombre = str((h or {}).get("hora") or ""), clean_text((h or {}).get("nombre"))
            try:
                hh, mm = (int(x) for x in hora.split(":"))
                assert 0 <= hh <= 23 and 0 <= mm <= 59
            except (ValueError, AssertionError):
                raise CustomException("Cada horario lleva una hora válida (HH:MM).")
            if not nombre or len(nombre) > 30:
                raise CustomException("Cada horario lleva un nombre corto (Mañana, Tarde...).")
            horarios.append({"hora": f"{hh:02d}:{mm:02d}", "nombre": nombre})
        horarios.sort(key=lambda h: h["hora"])
        if not 1 <= len(horarios) <= 6 or len({h["hora"] for h in horarios}) != len(horarios):
            raise CustomException("El área lleva entre 1 y 6 tomas al día, a horas distintas.")
        nombre = clean_text(data["nombre"])
        repetida = self.querys.scoped(AreaCondicionModel).filter(AreaCondicionModel.sede_id == sede.id,
                                                                 AreaCondicionModel.nombre.ilike(nombre)).first()
        if repetida and (not area or repetida.id != area.id):
            raise CustomException("Ya hay un área con ese nombre en la sede.", 409)
        valores = {"nombre": nombre, "tipo": data["tipo"], "temperatura_min": minimo, "temperatura_max": maximo, "humedad_min": hmin,
                   "humedad_max": hmax, "horarios": horarios, "activo": data.get("activo") is not False}
        if area:
            antes = self.area_publica(area)
            for k, v in valores.items():
                setattr(area, k, v)
            accion = "temperatura.area.editar"
        else:
            orden = len(self.areas_de(sede.id, todas=True))
            area = AreaCondicionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede.id, "orden": orden, **valores})
            self.db.add(area)
            antes, accion = None, "temperatura.area.crear"
        self.db.flush()
        self.querys.audit(accion, "area_condicion", area.id, antes=antes, despues=self.area_publica(area), commit=False)
        self.db.commit()
        return self.tools.output(200 if antes else 201, "Área guardada.", self.area_publica(area))

    def sugeridas(self, data: dict):
        """ Ambiente y nevera con los rangos sugeridos, si la sede aún no tiene áreas """
        sede = self.sede(data)
        if self.areas_de(sede.id, todas=True):
            raise CustomException("La sede ya tiene áreas: ajústalas desde la configuración del registro.", 409)
        creadas = []
        for i, s in enumerate(AREAS_SUGERIDAS):
            area = AreaCondicionModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "sede_id": sede.id, "orden": i,
                                       "horarios": HORARIOS_DEFECTO, "activo": True, **s})
            self.db.add(area)
            creadas.append(area)
        self.db.flush()
        for area in creadas:
            self.querys.audit("temperatura.area.crear", "area_condicion", area.id, despues=self.area_publica(area), motivo="Áreas sugeridas",
                              commit=False)
        self.db.commit()
        return self.tools.output(201, "Áreas sugeridas creadas: revisa los rangos con el regente.", [self.area_publica(a) for a in creadas])

    # ---------- Estado del día (3.4, 3.8) ----------

    def esperadas(self, area, fecha: date, hasta: datetime) -> list:
        """ Horarios del área ese día cuya hora más el margen ya pasó """
        if to_local(area.creado_en).date() > fecha:
            return []
        margen = timedelta(minutes=self.margen())
        return [h for h in area.horarios if momento_de(fecha, h["hora"]) + margen <= hasta]

    def hoy(self, sede_id, ahora: datetime = None) -> dict:
        """ Tomas de hoy: hechas, del día, pendientes vencidas, siguiente, fuera de rango y la última de la nevera """
        ahora = ahora or now()
        hoy = to_local(ahora).date()
        areas = self.areas_de(sede_id)
        tomas = [t for t in self.tomas_entre(sede_id, hoy, hoy) if not t["anulada"]]
        hechas = {(t["area_id"], t["momento"]) for t in tomas}
        pendientes, siguiente, del_dia = [], None, 0
        for a in areas:
            del_dia += len(a.horarios)
            for h in self.esperadas(a, hoy, ahora):
                if (a.id, h["hora"]) not in hechas:
                    pendientes.append({"area_id": a.id, "area": a.nombre, "hora": h["hora"], "nombre": h["nombre"]})
            for h in a.horarios:
                if (a.id, h["hora"]) not in hechas and momento_de(hoy, h["hora"]) > ahora - timedelta(minutes=self.margen()):
                    if not siguiente or h["hora"] < siguiente["hora"]:
                        siguiente = {"area": a.nombre, "hora": h["hora"], "nombre": h["nombre"], "texto": hora_legible(h["hora"])}
        nevera = next((a for a in areas if a.tipo == "nevera"), None)
        ultima_nevera = None
        if nevera:
            fila = self.db.execute(text("""
                SELECT t.temperatura, t.fuera_de_rango, t.fecha, t.momento FROM toma_condicion t
                WHERE t.empresa_id = :e AND t.area_id = :a AND NOT EXISTS (SELECT 1 FROM toma_anulacion an WHERE an.toma_id = t.id)
                ORDER BY t.fecha DESC, t.momento DESC LIMIT 1"""), {"e": self.empresa_id, "a": nevera.id}).first()
            ultima_nevera = {"area": nevera.nombre, "rango": texto_rango(nevera), "temperatura": fila[0] / 10 if fila else None,
                             "texto": grados(fila[0]) if fila else None, "fuera": bool(fila[1]) if fila else False,
                             "fecha": fila[2] if fila else None, "hora": hora_legible(fila[3]) if fila else None}
        fuera = [t for t in tomas if t["fuera_de_rango"]]
        return {"areas": len(areas), "hechas": len(hechas), "del_dia": del_dia, "pendientes": pendientes, "siguiente": siguiente,
                "fuera_hoy": [{"area": next((a.nombre for a in areas if a.id == t["area_id"]), ""), "hora": hora_legible(t["momento"]),
                               "temperatura": grados(t["temperatura"]), "humedad": t["humedad"], "causa": t["novedad_causa"]} for t in fuera],
                "nevera": ultima_nevera}

    def alertas(self, sede) -> list:
        """ Falta una toma pasada la hora más el margen (se quita sola al registrarla) y lecturas fuera de rango hoy """
        if not self.activo():
            return []
        estado = self.hoy(sede.id)
        alertas = []
        if estado["pendientes"]:
            p = estado["pendientes"]
            primera = p[0]
            alertas.append({
                "tipo": "temperatura_pendiente", "nivel": "ambar",
                "titulo": f"Falta la toma de las {hora_legible(primera['hora'])} en {primera['area']}" if len(p) == 1
                else f"Faltan {len(p)} tomas de temperatura de hoy",
                "detalle": "Registra la temperatura y la humedad en la planilla.", "accion": "Registrar toma", "ruta": "temperatura",
                "consulta": {}, "datos": {"tomas": len(p), "firma": ",".join(f"{x['area_id']}:{x['hora']}" for x in p)}})
        if estado["fuera_hoy"]:
            f = estado["fuera_hoy"]
            alertas.append({
                "tipo": "temperatura_fuera", "nivel": "rojo",
                "titulo": f"{f[0]['area']} fuera de rango: {f[0]['temperatura']} a las {f[0]['hora']}" if len(f) == 1
                else f"{len(f)} tomas fuera de rango hoy",
                "detalle": f"Causa: {f[0]['causa']}" if len(f) == 1 else "Revisa las novedades en la planilla.",
                "accion": "Ver planilla", "ruta": "temperatura", "consulta": {}, "datos": {"tomas": len(f)}})
        for a in alertas:
            a["permiso"] = "temperatura.ver"
        return alertas

    # ---------- Planilla (3.5) ----------

    def mes_pedido(self, valor) -> tuple:
        hoy = fecha_local()
        if valor:
            try:
                anio, mes = (int(x) for x in str(valor)[:7].split("-"))
                desde = date(anio, mes, 1)
            except ValueError:
                raise CustomException("El mes no es válido (AAAA-MM).")
        else:
            desde = hoy.replace(day=1)
        siguiente = (desde.replace(day=28) + timedelta(days=4)).replace(day=1)
        return desde, min(siguiente - timedelta(days=1), hoy)

    def filas_planilla(self, sede_id, areas: list, desde: date, hasta: date, ahora: datetime) -> list:
        tomas = self.tomas_entre(sede_id, desde, hasta)
        por_celda = {}
        for t in tomas:
            por_celda.setdefault((t["fecha"], t["area_id"], t["momento"]), []).append(t)
        filas = []
        dia = hasta
        while dia >= desde:
            for a in areas:
                if to_local(a.creado_en).date() > dia and not any(k[0] == dia and k[1] == a.id for k in por_celda):
                    continue
                vencidas = {h["hora"] for h in self.esperadas(a, dia, ahora)}
                horas = [h["hora"] for h in a.horarios] + sorted({k[2] for k in por_celda if k[0] == dia and k[1] == a.id} -
                                                                 {h["hora"] for h in a.horarios})
                celdas, responsables, novedades = {}, [], []
                for hora in horas:
                    lista = por_celda.get((dia, a.id, hora), [])
                    valida = next((t for t in lista if not t["anulada"]), None)
                    celdas[hora] = {"toma": self.toma_publica(valida) if valida else None,
                                    "anuladas": [self.toma_publica(t) for t in lista if t["anulada"]],
                                    "estado": "fuera" if valida and valida["fuera_de_rango"] else "ok" if valida
                                    else "pendiente" if hora in vencidas else "futura"}
                    if valida:
                        if valida["usuario"] not in responsables:
                            responsables.append(valida["usuario"])
                        if valida["fuera_de_rango"]:
                            novedades.append(f"{hora_legible(hora)}: {valida['novedad_causa']}. Acción: {valida['novedad_accion']}")
                filas.append({"fecha": dia, "area_id": a.id, "area": a.nombre, "tipo": a.tipo, "celdas": celdas,
                              "responsables": responsables, "novedad": " · ".join(novedades)})
            dia -= timedelta(days=1)
        return filas

    def grafico(self, sede_id, area, ahora: datetime) -> dict:
        """ 14 días: por día la toma más alejada del rango (o la más alta si todas están en rango) """
        hoy = to_local(ahora).date()
        desde = hoy - timedelta(days=DIAS_GRAFICO - 1)
        tomas = [t for t in self.tomas_entre(sede_id, desde, hoy, area.id) if not t["anulada"]]
        centro = (area.temperatura_min + area.temperatura_max) / 2
        dias = []
        for i in range(DIAS_GRAFICO):
            dia = desde + timedelta(days=i)
            del_dia = [t for t in tomas if t["fecha"] == dia]
            elegida = max(del_dia, key=lambda t: (t["fuera_de_rango"], abs(t["temperatura"] - centro), t["temperatura"]), default=None)
            dias.append({"fecha": dia, "valor": elegida["temperatura"] / 10 if elegida else None, "fuera": bool(elegida and elegida["fuera_de_rango"])})
        return {"area": area.nombre, "tipo": area.tipo, "min": area.temperatura_min / 10, "max": area.temperatura_max / 10, "dias": dias}

    def planilla(self, data: dict):
        sede = self.sede(data)
        ahora = now()
        desde, hasta = self.mes_pedido(data.get("mes"))
        todas = self.areas_de(sede.id, todas=True)
        activas = [a for a in todas if a.activo]
        area_id = como_uuid(data.get("area_id"))
        filtradas = [a for a in todas if a.id == area_id] if area_id else activas
        filas = self.filas_planilla(sede.id, filtradas, desde, hasta, ahora) if hasta >= desde else []
        # Indicadores del mes (sobre las áreas activas)
        mes = self.filas_planilla(sede.id, activas, desde, hasta, ahora) if (area_id and hasta >= desde) else filas
        esperadas = sum(1 for f in mes for c in f["celdas"].values() if c["estado"] in ("ok", "fuera", "pendiente"))
        hechas = sum(1 for f in mes for c in f["celdas"].values() if c["estado"] in ("ok", "fuera"))
        fuera = sum(1 for f in mes for c in f["celdas"].values() if c["estado"] == "fuera")
        estado = self.hoy(sede.id, ahora)
        ambiente = next((a for a in activas if a.tipo == "ambiente"), None)
        nevera = next((a for a in activas if a.tipo == "nevera"), None)
        return self.tools.output(200, "Planilla de temperatura.", {
            "sede": {"id": sede.id, "nombre": sede.nombre}, "mes": desde.strftime("%Y-%m"),
            "mes_nombre": f"{MESES[desde.month - 1].capitalize()} {desde.year}",
            "areas": [self.area_publica(a) for a in todas], "filas": filas, "hoy": estado,
            "indicadores": {"fuera_mes": fuera, "cumplimiento": round(hechas * 100 / esperadas) if esperadas else None,
                            "hechas_mes": hechas, "esperadas_mes": esperadas},
            "graficos": [self.grafico(sede.id, a, ahora) for a in (ambiente, nevera) if a],
            "margen": self.margen(), "fecha_hoy": to_local(ahora).date(),
        })

    # ---------- Exportar (3.6) ----------

    def exportar(self, data: dict):
        sede = self.sede(data)
        desde, hasta = self.mes_pedido(data.get("mes"))
        todas = self.areas_de(sede.id, todas=True)
        area_id = como_uuid(data.get("area_id"))
        areas = [a for a in todas if a.id == area_id] if area_id else [a for a in todas if a.activo]
        if area_id and not areas:
            raise CustomException("Esa área no existe en la sede.", 404)
        filas = self.filas_planilla(sede.id, areas, desde, hasta, now()) if hasta >= desde else []
        filas.reverse()
        horas = sorted({h for f in filas for h in f["celdas"]} | {h["hora"] for a in areas for h in a.horarios})
        nombres = {}
        for a in areas:
            for h in a.horarios:
                nombres.setdefault(h["hora"], h["nombre"])

        def celda(c) -> str:
            if not c:
                return ""
            if c["toma"]:
                t = c["toma"]
                valor = t["temperatura_texto"] + (f" · {t['humedad']} %" if t["humedad"] is not None else "")
                return valor + (" (fuera)" if t["fuera_de_rango"] else "")
            return "Pendiente" if c["estado"] == "pendiente" else ""

        titulos = ["Fecha", "Área", "Rango"] + [f"{nombres.get(h, 'Toma')} {hora_legible(h)}" for h in horas] + ["Responsable", "Novedad"]
        rangos = {a.id: texto_rango(a) for a in areas}
        cuerpo = [[f["fecha"].strftime("%Y-%m-%d"), f["area"], rangos.get(f["area_id"], "")] + [celda(f["celdas"].get(h)) for h in horas]
                  + [", ".join(f["responsables"]), f["novedad"]] for f in filas]
        anuladas = [f"{f['fecha']:%Y-%m-%d} {f['area']} {hora_legible(h)}: {t['temperatura_texto']} anulada por {t['anulada']['por']} "
                    f"({t['anulada']['motivo']})" for f in filas for h, c in f["celdas"].items() for t in c["anuladas"]]
        mes_nombre = f"{MESES[desde.month - 1].capitalize()} {desde.year}"
        subtitulo = f"{sede.nombre} · {mes_nombre}" + (f" · {areas[0].nombre}" if area_id else "")
        self.querys.audit("temperatura.planilla.exportar", "sede", sede.id, despues={"mes": desde.strftime("%Y-%m"), "area": str(area_id or ""),
                                                                                     "formato": data.get("formato") or "xlsx"}, commit=True)
        nombre = f"planilla-temperatura-{desde:%Y-%m}"
        if data.get("formato") == "pdf":
            from Utils.pdf import generar_pdf
            notas = anuladas[:10] + ["Firma del responsable: ______________________"]
            return respuesta_archivo(nombre, "pdf", generar_pdf("Planilla de temperatura y humedad", subtitulo, titulos, cuerpo,
                                                                anchos=[8, 9, 12] + [9] * len(horas) + [12, 30],
                                                                vacio="Sin tomas en el mes.", notas=notas))
        if anuladas:
            cuerpo += [[]] + [["Anuladas"]] + [[a] for a in anuladas]
        return respuesta_archivo(nombre, "xlsx", generar_xlsx("Planilla", titulos, cuerpo))
