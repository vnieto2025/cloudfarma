"""
Motor de reportes (11-13, boceto 23, F4-01 bloque 5).

- El catálogo (Utils/reportes.py) dice qué ve cada usuario: reportes.ver más los permisos propios del reporte.
- Los filtros se validan aquí: fechas de hasta 366 días (30 por defecto, hasta hoy), sedes del usuario, usuario y producto.
  Sin reportes.todos, los reportes con filtro de usuario muestran solo lo propio: el cajero no abre los de otros cajeros.
- Las columnas sensibles (costo, margen) no llegan sin su permiso, ni en pantalla ni en el Excel o el PDF.
- La pantalla, el Excel y el PDF salen de la misma ejecución: tienen las mismas filas (hasta LIMITE_FILAS).
- Favoritos por usuario en reporte_favorito (una preferencia: quitar la estrella borra la fila).
"""
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from Utils.tools import Tools, CustomException, como_uuid, nuevo_id, fecha_local
from Utils.parametros import parametro
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.archivos import generar_xlsx, respuesta_archivo
from Utils.pdf import generar_pdf
from Utils.reportes import REPORTES, GRUPOS
from Querys.reportes import QuerysReportes, ZONA, MESES
from Models.reporte_favorito_model import ReporteFavoritoModel

LIMITE_FILAS = 5000
MAX_DIAS = 366
DIAS_DEFECTO = 30
NUMERICOS = {"entero", "decimal", "dinero", "porcentaje"}


def miles(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def formato(valor, tipo: str) -> str:
    """ Texto de una celda en el PDF (el Excel lleva el valor crudo para poder sumarlo) """
    if valor is None or valor == "":
        return ""
    if tipo == "dinero":
        if isinstance(valor, float) and not valor.is_integer():
            entero, decimales = f"{abs(valor):.2f}".split(".")
            return f"{'-' if valor < 0 else ''}$ {miles(int(entero))},{decimales}"
        return f"{'-' if valor < 0 else ''}$ {miles(abs(int(valor)))}"
    if tipo == "entero":
        return miles(int(valor))
    if tipo == "decimal":
        return str(valor).replace(".", ",")
    if tipo == "porcentaje":
        return f"{str(valor).replace('.', ',')} %"
    if tipo == "fecha_hora" and isinstance(valor, datetime):
        return valor.astimezone(ZoneInfo(ZONA)).strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)


def valor_excel(valor, tipo: str):
    if tipo == "fecha_hora" and isinstance(valor, datetime):
        # Excel no guarda zona horaria: la hora local de la droguería
        return valor.astimezone(ZoneInfo(ZONA)).replace(tzinfo=None)
    return valor


def rango_texto(d: date, h: date) -> str:
    if d == h:
        return f"{d.day} de {MESES[d.month - 1]} de {d.year}"
    return f"{d.day} de {MESES[d.month - 1]} de {d.year} al {h.day} de {MESES[h.month - 1]} de {h.year}"


class Reportes:

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.empresa_id = ctx["empresa_id"]
        self.permisos = ctx.get("permisos", {})
        self.querys = QuerysReportes(db, ctx)
        self.tools = Tools()

    # ---------- Catálogo ----------

    def puede(self, reporte: dict) -> bool:
        return all(self.permisos.get(p) for p in reporte.get("permisos", []))

    def columnas(self, reporte: dict) -> list:
        return [c for c in reporte.get("columnas", []) if not c["sensible"] or self.permisos.get(c["sensible"])]

    def buscar(self, clave: str) -> dict:
        reporte = REPORTES.get(clave)
        if not reporte or "ruta" in reporte:
            raise CustomException("Ese reporte no existe.", 404)
        if not self.puede(reporte):
            raise CustomException("No tienes permiso para ver ese reporte.", 403)
        return reporte

    def favoritos(self) -> list:
        filas = self.querys.scoped(ReporteFavoritoModel).filter(ReporteFavoritoModel.usuario_id == self.ctx["usuario_id"]).all()
        return [f.clave for f in filas if f.clave in REPORTES]

    def opciones(self, especificacion):
        if not especificacion:
            return None
        return {"opciones": [{"valor": v, "nombre": n} for v, n in especificacion["opciones"]], "defecto": especificacion["defecto"],
                "prefijo": especificacion.get("prefijo")}

    def catalogo(self, data: dict = None) -> dict:
        reportes = []
        for clave, r in REPORTES.items():
            if not self.puede(r):
                continue
            reportes.append({"clave": clave, "grupo": r["grupo"], "nombre": r["nombre"], "descripcion": r["descripcion"], "ruta": r.get("ruta"),
                             "filtros": r.get("filtros", []), "agrupar": self.opciones(r.get("agrupar")), "orden": self.opciones(r.get("orden")),
                             "dias": self.opciones(r.get("dias")), "limite": self.opciones(r.get("limite"))})
        todos = bool(self.permisos.get("reportes.todos"))
        usuarios = [{"id": u["id"], "nombre": u["nombre"]} for u in self.querys.usuarios()] if todos else \
            [{"id": self.ctx["usuario_id"], "nombre": self.ctx.get("nombre")}]
        respuesta = {"grupos": [{"clave": c, "nombre": n} for c, n in GRUPOS if any(r["grupo"] == c for r in reportes)],
                     "reportes": reportes, "favoritos": self.favoritos(), "sedes": self.ctx.get("sedes", []), "usuarios": usuarios,
                     "todos_los_usuarios": todos, "puede_exportar": bool(self.permisos.get("reportes.exportar")),
                     "defecto": {"desde": fecha_local() - timedelta(days=DIAS_DEFECTO - 1), "hasta": fecha_local()}}
        # Panel «Acceso del contador» (boceto 23) para quien administra usuarios
        if self.permisos.get("config.usuarios"):
            contador = self.querys.contadores()
            respuesta["contador"] = {"activos": int(contador["activos"] or 0), "total": int(contador["total"] or 0)}
        return self.tools.output(200, "Reportes.", respuesta)

    # ---------- Filtros ----------

    def filtros(self, reporte: dict, data: dict) -> dict:
        hoy = fecha_local()
        zona = ZoneInfo(ZONA)
        lista = reporte.get("filtros", [])
        f = {"hoy": hoy, "zona": zona, "u": None, "p": None}
        if "fechas" in lista:
            h = date.fromisoformat(str(data["hasta"])[:10]) if data.get("hasta") else hoy
            d = date.fromisoformat(str(data["desde"])[:10]) if data.get("desde") else h - timedelta(days=DIAS_DEFECTO - 1)
            if d > h:
                raise CustomException("La fecha inicial es posterior a la final.")
            if (h - d).days + 1 > MAX_DIAS:
                raise CustomException(f"El rango de fechas puede tener hasta {MAX_DIAS} días.")
            f.update({"d": d, "h": h, "ti": datetime.combine(d, datetime.min.time(), zona),
                      "tf": datetime.combine(h + timedelta(days=1), datetime.min.time(), zona)})
        mis_sedes = [s["id"] for s in self.ctx.get("sedes", [])]
        sede = como_uuid(data.get("sede_id"))
        if sede and sede not in mis_sedes:
            raise CustomException("No tienes acceso a esa sede.", 403)
        f["sedes"] = [sede] if sede else mis_sedes
        if "usuario" in lista:
            usuario = como_uuid(data.get("usuario_id"))
            if not self.permisos.get("reportes.todos"):
                if usuario and usuario != self.ctx["usuario_id"]:
                    raise CustomException("Solo puedes ver tus propias ventas y turnos.", 403)
                usuario = self.ctx["usuario_id"]
            f["u"] = str(usuario) if usuario else None
        if "producto" in lista and data.get("producto_id"):
            f["p"] = str(como_uuid(data.get("producto_id")))
        for nombre in ("agrupar", "orden", "dias", "limite"):
            especificacion = reporte.get(nombre)
            if not especificacion:
                continue
            validos = [v for v, _ in especificacion["opciones"]]
            valor = data.get(nombre, especificacion["defecto"])
            if isinstance(validos[0], int):
                valor = int(valor) if str(valor).isdigit() else None
            if valor not in validos:
                raise CustomException(f"Opción no válida en {nombre}.")
            f[nombre] = valor
        if REPORTES.get("vencimientos") is reporte:
            defecto = PARAMETROS_EMPRESA["semaforo_vencimiento"]
            f["semaforo"] = parametro(self.db, self.empresa_id, "semaforo_vencimiento", defecto=defecto) or defecto
        return f

    def descripcion(self, reporte: dict, f: dict) -> str:
        partes = []
        if "d" in f:
            partes.append(rango_texto(f["d"], f["h"]))
        sedes = {s["id"]: s["nombre"] for s in self.ctx.get("sedes", [])}
        partes.append(sedes.get(f["sedes"][0], "") if len(f["sedes"]) == 1 else "Todas las sedes")
        if f.get("u"):
            nombre = next((u["nombre"] for u in self.querys.usuarios() if str(u["id"]) == f["u"]), "")
            partes.append(f"Usuario: {nombre}")
        if f.get("p"):
            fila = self.db.execute(text("SELECT nombre FROM producto WHERE id = :p"), {"p": f["p"]}).first()
            partes.append(f"Producto: {fila[0] if fila else ''}")
        for nombre in ("agrupar", "orden", "dias"):
            if nombre in f and reporte.get(nombre):
                etiqueta = dict(reporte[nombre]["opciones"])[f[nombre]]
                partes.append({"agrupar": f"Por {etiqueta.lower()}", "orden": etiqueta}.get(nombre) or reporte[nombre]["prefijo"] + etiqueta)
        return " · ".join(p for p in partes if p)

    # ---------- Ejecutar y exportar ----------

    def correr(self, data: dict):
        clave = str(data.get("clave") or "")
        reporte = self.buscar(clave)
        f = self.filtros(reporte, data)
        inicio = time.perf_counter()
        resultado = getattr(self.querys, clave)(f)
        milisegundos = round((time.perf_counter() - inicio) * 1000)
        columnas = self.columnas(reporte)
        claves = [c["clave"] for c in columnas]
        filas = resultado["filas"]
        truncado = len(filas) > LIMITE_FILAS
        filas = [{k: fila.get(k) for k in claves} for fila in filas[:LIMITE_FILAS]]
        totales = None
        if filas and any(c["suma"] for c in columnas):
            extra = resultado.get("totales", {})
            totales = {c["clave"]: (sum(fila[c["clave"]] or 0 for fila in filas) if c["suma"] else extra.get(c["clave"])) for c in columnas}
            totales[claves[0]] = "Total"
        return reporte, f, columnas, filas, totales, resultado.get("resumen", []), truncado, milisegundos

    def ejecutar(self, data: dict):
        return self.tools.output_rapido(200, "Reporte.", self.resultado(data))

    def resultado(self, data: dict) -> dict:
        reporte, f, columnas, filas, totales, resumen, truncado, ms = self.correr(data)
        if reporte.get("agrupar"):
            # El título de la primera columna sigue al agrupador (Producto, Categoría, Laboratorio…)
            columnas = [{**columnas[0], "titulo": dict(reporte["agrupar"]["opciones"])[f["agrupar"]]}, *columnas[1:]] \
                if columnas[0]["clave"] == "nombre" else columnas
        return {"clave": data["clave"], "nombre": reporte["nombre"], "descripcion": self.descripcion(reporte, f),
                "columnas": [{k: c[k] for k in ("clave", "titulo", "tipo")} for c in columnas], "filas": filas, "totales": totales,
                "resumen": resumen, "truncado": truncado, "limite": LIMITE_FILAS, "milisegundos": ms}

    def exportar(self, data: dict):
        formato_archivo = "pdf" if data.get("formato") == "pdf" else "xlsx"
        respuesta = self.resultado(data)
        columnas, filas, totales = respuesta["columnas"], respuesta["filas"], respuesta["totales"]
        tipos = [c["tipo"] for c in columnas]
        claves = [c["clave"] for c in columnas]
        titulos = [c["titulo"] for c in columnas]
        todas = filas + ([totales] if totales else [])
        nombre = f"{data['clave'].replace('_', '-')}-{fecha_local().isoformat()}"
        self.querys.audit("reportes.exportar", "reporte", None, despues={"clave": data["clave"], "formato": formato_archivo,
                                                                          "filtros": respuesta["descripcion"], "filas": len(filas)})
        if formato_archivo == "xlsx":
            cuerpo = [[valor_excel(fila.get(k), t) for k, t in zip(claves, tipos)] for fila in todas]
            return respuesta_archivo(nombre, "xlsx", generar_xlsx(respuesta["nombre"], titulos, cuerpo))
        cuerpo = [[formato(fila.get(k), t) for k, t in zip(claves, tipos)] for fila in todas]
        anchos = [3 if i == 0 or t == "texto" else 2 for i, t in enumerate(tipos)]
        numericas = {i for i, t in enumerate(tipos) if t in NUMERICOS}
        notas = [f"Mostrando las primeras {LIMITE_FILAS} filas."] if respuesta["truncado"] else []
        empresa = self.ctx.get("empresa", {}).get("nombre") if isinstance(self.ctx.get("empresa"), dict) else None
        subtitulo = " · ".join(x for x in (empresa, respuesta["descripcion"], f"Generado por {self.ctx.get('nombre', '')}") if x)
        contenido = generar_pdf(respuesta["nombre"], subtitulo, titulos, cuerpo, anchos=anchos, numericas=numericas,
                                vacio="Sin datos para estos filtros.", notas=notas)
        return respuesta_archivo(nombre, "pdf", contenido)

    def favorito(self, data: dict) -> dict:
        clave = str(data.get("clave") or "")
        if clave not in REPORTES or not self.puede(REPORTES[clave]):
            raise CustomException("Ese reporte no existe.", 404)
        actual = self.querys.scoped(ReporteFavoritoModel).filter(ReporteFavoritoModel.usuario_id == self.ctx["usuario_id"],
                                                                  ReporteFavoritoModel.clave == clave).first()
        if data.get("favorito") and not actual:
            self.db.add(ReporteFavoritoModel({"id": nuevo_id(), "empresa_id": self.empresa_id, "usuario_id": self.ctx["usuario_id"],
                                              "clave": clave}))
        elif not data.get("favorito") and actual:
            self.db.delete(actual)
        self.db.commit()
        return self.tools.output(200, "Favoritos.", {"favoritos": self.favoritos()})
