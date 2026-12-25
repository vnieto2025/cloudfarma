from datetime import date
from Utils.tools import Tools, CustomException, clean_text, fecha_local, nuevo_id
from Utils.catalogo import PARAMETROS_EMPRESA
from Utils.parametros import vigente, invalidar
from Models.rol_model import PLANTILLAS_ROL
from Querys.base import Querys
from Utils.imagenes import decodificar, guardar_logo
from Models.empresa_model import EmpresaModel
from Models.parametro_model import ParametroModel

NOMBRES_PARAMETRO = {
    "semaforo_vencimiento": "Semáforo de vencimiento",
    "alerta_vencimiento_dias": "Alerta de vencimiento",
    "descuento_manual_umbral_pct": "Descuento manual sin supervisor hasta",
    "precio_cantidades_mixtas": "Precio con cantidades mixtas",
    "denominaciones": "Denominaciones de billetes y monedas",
    "ubicaciones_activas": "Usar ubicaciones",
    "2fa_obligatorio_roles": "Verificación en dos pasos obligatoria para",
    "arqueo_umbral_diferencia": "Diferencia de arqueo sin supervisor hasta",
    "ventas_espera_max": "Ventas en espera por caja",
    "comprobante_defecto": "Comprobante por defecto",
    "formula_antiguedad_dias": "Antigüedad máxima de la fórmula (días)",
    "formula_foto": "Foto de la fórmula obligatoria",
    "formula_rx_obligatoria": "Fórmula obligatoria para productos Rx",
    "devolucion_plazo_dias": "Plazo para devoluciones (días)",
    "bloque_numeracion": "Números reservados por caja para vender sin conexión",
    "compra_variacion_costo_pct": "Variación de costo que pide revisar el precio",
    "compra_costo_con_iva": "El IVA de las compras se suma al costo",
    "sugerencia_ventas_perdidas_dias": "Días de ventas perdidas que suma el pedido sugerido",
    "credito_interes": "Cobrar interés en los créditos a clientes",
    "gasto_soporte_obligatorio_desde": "Soporte obligatorio en gastos desde",
    "promocion_margen_minimo_pct": "Margen mínimo que respetan las promociones",
    "tratamiento_cronico_dias": "Tratamiento típico de uso crónico",
    "alertas_inteligentes": "Umbrales de «Para revisar esta semana»",
    "libro_cierre_meses": "Cierre del libro de controlados",
    "controlados_conteo_dias": "Conteo físico de controlados cada",
    "controlados_devolucion_cliente": "Recibir devoluciones de controlados",
    "libro_plantilla": "Formato del libro de controlados",
    "temperatura_activa": "Registro de temperatura y humedad",
    "temperatura_margen_minutos": "Aviso de toma pendiente después de",
    "sismed_plantilla": "Formato de los archivos SISMED",
}

CANALES_COMPROBANTE = ["impreso", "qr", "whatsapp", "correo", "ninguno"]


def entero(valor, minimo, maximo, nombre):
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        raise CustomException(f"{nombre} debe ser un número entero entre {minimo} y {maximo}.")
    return valor


def validar_parametro(clave: str, valor):
    """ Cada parámetro de empresa tiene su forma (F1-02 §8) """
    if clave == "semaforo_vencimiento":
        rojo = entero((valor or {}).get("rojo_dias"), 1, 365, "Los días en rojo")
        ambar = entero((valor or {}).get("ambar_dias"), 1, 730, "Los días en ámbar")
        if ambar <= rojo:
            raise CustomException("Los días en ámbar deben ser más que los días en rojo.")
        return {"rojo_dias": rojo, "ambar_dias": ambar}
    if clave == "alerta_vencimiento_dias":
        return {"valor": entero((valor or {}).get("valor"), 1, 730, "Los días de alerta")}
    if clave == "descuento_manual_umbral_pct":
        return {"valor": entero((valor or {}).get("valor"), 0, 100, "El umbral de descuento")}
    if clave == "precio_cantidades_mixtas":
        if (valor or {}).get("modo") not in ("optimizar", "unidad"):
            raise CustomException("El modo de precio debe ser «optimizar» o «unidad».")
        return {"modo": valor["modo"]}
    if clave == "denominaciones":
        if not isinstance(valor, list) or not valor:
            raise CustomException("Indica al menos una denominación.")
        valores = sorted({entero(v, 50, 1000000, "Cada denominación") for v in valor}, reverse=True)
        return valores
    if clave == "ubicaciones_activas":
        if not isinstance((valor or {}).get("valor"), bool):
            raise CustomException("Indica si se usan ubicaciones.")
        return {"valor": valor["valor"]}
    if clave == "2fa_obligatorio_roles":
        if not isinstance(valor, list) or any(v not in PLANTILLAS_ROL for v in valor):
            raise CustomException("Los roles no son válidos.")
        if "administrador" not in valor:
            raise CustomException("El administrador siempre debe usar verificación en dos pasos.")
        return sorted(set(valor))
    if clave == "arqueo_umbral_diferencia":
        return {"valor": entero((valor or {}).get("valor"), 0, 1000000, "El umbral de diferencia")}
    if clave == "ventas_espera_max":
        return {"valor": entero((valor or {}).get("valor"), 1, 50, "Las ventas en espera")}
    if clave == "comprobante_defecto":
        if (valor or {}).get("canal") not in CANALES_COMPROBANTE:
            raise CustomException("El canal del comprobante no es válido.")
        return {"canal": valor["canal"]}
    if clave == "formula_antiguedad_dias":
        return {"valor": entero((valor or {}).get("valor"), 0, 365, "La antigüedad de la fórmula")}
    if clave == "formula_foto":
        if (valor or {}).get("valor") not in ("nunca", "controlados", "siempre"):
            raise CustomException("La foto de la fórmula debe ser «nunca», «controlados» o «siempre».")
        return {"valor": valor["valor"]}
    if clave == "formula_rx_obligatoria":
        if not isinstance((valor or {}).get("valor"), bool):
            raise CustomException("Indica si la fórmula es obligatoria para los productos Rx.")
        return {"valor": valor["valor"]}
    if clave == "bloque_numeracion":
        return {"valor": entero((valor or {}).get("valor"), 10, 500, "El bloque de numeración")}
    if clave == "devolucion_plazo_dias":
        return {"valor": entero((valor or {}).get("valor"), 1, 365, "El plazo de devolución")}
    if clave == "compra_variacion_costo_pct":
        return {"valor": entero((valor or {}).get("valor"), 1, 100, "La variación de costo")}
    if clave == "sugerencia_ventas_perdidas_dias":
        return {"valor": entero((valor or {}).get("valor"), 1, 180, "Los días de ventas perdidas")}
    if clave == "promocion_margen_minimo_pct":
        return {"valor": entero((valor or {}).get("valor"), 0, 100, "El margen mínimo")}
    if clave == "alertas_inteligentes":
        v = valor or {}
        return {"mermas_pct": entero(v.get("mermas_pct"), 1, 1000, "El aumento de mermas"),
                "descuadres_turnos": entero(v.get("descuadres_turnos"), 2, 20, "Los turnos seguidos con descuadre"),
                "dejo_de_venderse_pct": entero(v.get("dejo_de_venderse_pct"), 1, 99, "El porcentaje de «dejó de venderse»"),
                "dejo_de_venderse_minimo": entero(v.get("dejo_de_venderse_minimo"), 1, 10000, "Las unidades mínimas por semana"),
                "descuentos_veces": entero(v.get("descuentos_veces"), 2, 20, "Las veces sobre el promedio"),
                "ventas_perdidas_minimo": entero(v.get("ventas_perdidas_minimo"), 1, 1000, "Las búsquedas sin existencia")}
    if clave == "tratamiento_cronico_dias":
        return {"valor": entero((valor or {}).get("valor"), 1, 365, "Los días de tratamiento")}
    if clave == "gasto_soporte_obligatorio_desde":
        return {"valor": entero((valor or {}).get("valor"), 0, 100_000_000, "El valor desde el que se exige soporte")}
    if clave == "credito_interes":
        if not isinstance((valor or {}).get("activo"), bool):
            raise CustomException("Indica si se cobra interés en los créditos.")
        return {"activo": valor["activo"]}
    if clave == "libro_cierre_meses":
        meses = entero((valor or {}).get("valor"), 1, 12, "Los meses del periodo")
        if meses not in (1, 2, 3, 4, 6, 12):
            raise CustomException("El libro se cierra cada 1, 2, 3, 4, 6 o 12 meses.")
        return {"valor": meses}
    if clave == "controlados_conteo_dias":
        return {"valor": entero((valor or {}).get("valor"), 1, 365, "Los días entre conteos")}
    if clave == "controlados_devolucion_cliente":
        if not isinstance((valor or {}).get("valor"), bool):
            raise CustomException("Indica si se reciben devoluciones de controlados.")
        return {"valor": valor["valor"]}
    if clave == "libro_plantilla":
        from Class.LibroControlado import COLUMNAS_LIBRO
        v = valor or {}
        titulo = clean_text(v.get("titulo"))
        if not titulo or not 5 <= len(titulo) <= 120:
            raise CustomException("El título del libro debe tener entre 5 y 120 caracteres.")
        columnas = v.get("columnas")
        if not isinstance(columnas, list) or not columnas or any(c not in COLUMNAS_LIBRO for c in columnas) or len(set(columnas)) != len(columnas):
            raise CustomException("Elige las columnas del libro, sin repetir.")
        if "saldo" not in columnas:
            raise CustomException("El libro siempre lleva la columna Saldo.")
        pie = clean_text(v.get("pie")) or ""
        if len(pie) > 200:
            raise CustomException("El pie del libro admite hasta 200 caracteres.")
        return {"titulo": titulo, "columnas": columnas, "pie": pie}
    if clave == "temperatura_activa":
        if not isinstance((valor or {}).get("valor"), bool):
            raise CustomException("Indica si se lleva el registro de temperatura y humedad.")
        return {"valor": valor["valor"]}
    if clave == "temperatura_margen_minutos":
        return {"valor": entero((valor or {}).get("valor"), 0, 480, "Los minutos de gracia")}
    if clave == "sismed_plantilla":
        from Class.Sismed import COLUMNAS_SISMED, SOLO_COMPRAS
        v = valor or {}
        meses = entero(v.get("periodicidad_meses"), 1, 12, "La periodicidad en meses")
        if meses not in (1, 2, 3, 4, 6, 12):
            raise CustomException("El reporte se genera cada 1, 2, 3, 4, 6 o 12 meses.")
        separador = v.get("separador")
        if separador not in (",", ";", "|", "\t"):
            raise CustomException("El separador es coma, punto y coma, barra vertical o tabulador.")
        nombre = clean_text(v.get("nombre")) or ""
        if not 5 <= len(nombre) <= 80 or "/" in nombre or "\\" in nombre:
            raise CustomException("El nombre del archivo debe tener entre 5 y 80 caracteres, sin barras.")
        try:
            nombre.format(tipo="ventas", nit="900", periodo="202611")
        except (KeyError, IndexError, ValueError):
            raise CustomException("El nombre del archivo solo admite {tipo}, {nit} y {periodo}.")
        if not nombre.lower().endswith((".csv", ".txt")):
            raise CustomException("El archivo es .csv o .txt.")
        resultado = {"periodicidad_meses": meses, "separador": separador, "nombre": nombre,
                     "decimales": entero(v.get("decimales"), 0, 4, "Los decimales"), "encabezado": v.get("encabezado") is not False,
                     "compras_con_iva": v.get("compras_con_iva") is not False}
        for tipo in ("ventas", "compras"):
            columnas = v.get(f"columnas_{tipo}")
            permitidas = [c for c in COLUMNAS_SISMED if tipo == "compras" or c not in SOLO_COMPRAS]
            if not isinstance(columnas, list) or not columnas or any(c not in permitidas for c in columnas) or len(set(columnas)) != len(columnas):
                raise CustomException(f"Elige las columnas del archivo de {tipo}, sin repetir.")
            if "cum" not in columnas or "unidades" not in columnas:
                raise CustomException(f"El archivo de {tipo} siempre lleva CUM y unidades.")
            resultado[f"columnas_{tipo}"] = columnas
        return resultado
    if clave == "compra_costo_con_iva":
        if not isinstance((valor or {}).get("valor"), bool):
            raise CustomException("Indica si el IVA de las compras se suma al costo.")
        return {"valor": valor["valor"]}
    raise CustomException("Ese parámetro no existe.")


class Empresa:
    """ Datos de la empresa y parámetros con vigencia (F1-02 §8 y §9, Configuración → Empresa) """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def get(self, data: dict):
        empresa = self.db.get(EmpresaModel, self.ctx["empresa_id"])
        parametros = []
        for clave in PARAMETROS_EMPRESA:
            fila = vigente(self.db, empresa.id, clave)
            futura = self.db.query(ParametroModel).filter(ParametroModel.empresa_id == empresa.id, ParametroModel.clave == clave,
                                                          ParametroModel.vigente_desde > fecha_local()).order_by(
                ParametroModel.vigente_desde).first()
            parametros.append({
                "clave": clave, "nombre": NOMBRES_PARAMETRO[clave], "valor": fila.valor if fila else PARAMETROS_EMPRESA[clave],
                "vigente_desde": fila.vigente_desde if fila else None,
                "programado": {"valor": futura.valor, "vigente_desde": futura.vigente_desde} if futura else None,
            })
        return self.tools.output(200, "Datos de la empresa.", {
            "empresa": {"id": empresa.id, "nit": empresa.nit, "dv": empresa.dv, "razon_social": empresa.razon_social,
                        "nombre_comercial": empresa.nombre_comercial, "logo_url": empresa.logo_url, "plan": empresa.plan,
                        "estado": empresa.estado, "prueba_hasta": empresa.prueba_hasta},
            "parametros": parametros,
        })

    # El NIT no cambia (identifica a la empresa ante la DIAN); razón social y nombre comercial sí
    def update(self, data: dict):
        empresa = self.db.query(EmpresaModel).filter(EmpresaModel.id == self.ctx["empresa_id"]).with_for_update().first()
        antes = {"razon_social": empresa.razon_social, "nombre_comercial": empresa.nombre_comercial}
        empresa.razon_social = clean_text(data["razon_social"])
        empresa.nombre_comercial = clean_text(data["nombre_comercial"])
        despues = {"razon_social": empresa.razon_social, "nombre_comercial": empresa.nombre_comercial}
        self.querys.audit("plataforma.empresa.editar", "empresa", empresa.id, antes=antes, despues=despues, commit=False)
        self.db.commit()
        return self.tools.output(200, "Datos de la empresa actualizados.")

    # RN-PLA-03: no se modifica; se crea una vigencia nueva desde hoy o una fecha futura
    def guardar_parametro(self, data: dict):
        clave = data["clave"]
        if clave not in PARAMETROS_EMPRESA:
            raise CustomException("Ese parámetro no existe.")
        valor = validar_parametro(clave, data.get("valor"))
        desde = date.fromisoformat(data["vigente_desde"]) if data.get("vigente_desde") else fecha_local()
        if desde < fecha_local():
            raise CustomException("La vigencia no puede empezar en el pasado.")
        anterior = vigente(self.db, self.ctx["empresa_id"], clave)
        self.db.add(ParametroModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "clave": clave, "valor": valor,
                                    "vigente_desde": desde}))
        self.querys.audit("plataforma.parametro.crear", "parametro", None, antes={clave: anterior.valor if anterior else None},
                          despues={clave: valor, "vigente_desde": desde.isoformat()}, commit=False)
        self.db.commit()
        invalidar(self.ctx["empresa_id"])
        return self.tools.output(201, "Parámetro guardado." if desde == fecha_local() else f"Parámetro programado desde el {desde:%d/%m/%Y}.")

    # Logo horizontal: sale en el menú y en los comprobantes. Tamaño sugerido 600 × 200 px
    def logo(self, data: dict):
        empresa = self.db.query(EmpresaModel).filter(EmpresaModel.id == self.ctx["empresa_id"]).with_for_update().first()
        anterior = empresa.logo_url
        empresa.logo_url = None if data.get("quitar") is True else guardar_logo(decodificar(data["archivo"], "El logo"), empresa.id)
        self.querys.audit("plataforma.empresa.logo", "empresa", empresa.id, antes={"logo": anterior}, despues={"logo": empresa.logo_url}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Logo quitado." if empresa.logo_url is None else "Logo guardado.", {"logo_url": empresa.logo_url})
