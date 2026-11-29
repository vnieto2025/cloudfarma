import re
from sqlalchemy import text
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, normalize_text
from Utils.inventario import formato, ServicioInventario
from Querys.base import Querys
from Models.ubicacion_model import UbicacionModel, CONDICIONES, NO_VENDIBLES
from Models.sede_model import SedeModel


class Ubicacion:
    """ Ubicaciones por sede (modulos/11-06): árbol sede → zona → mueble → nivel, con condición y etiqueta del estante """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = Querys(db, ctx)

    def sede(self, data):
        sede_id = como_uuid(data.get("sede_id")) or (self.ctx["sedes"][0]["id"] if self.ctx.get("sedes") else None)
        if not sede_id:
            raise CustomException("No tienes sedes asignadas.")
        if not any(s["id"] == sede_id for s in self.ctx["sedes"]) and not self.ctx["permisos"].get("ver.otras_sedes"):
            raise CustomException("No tienes acceso a esa sede.", 403)
        return self.querys.get_own(SedeModel, sede_id, "sede")

    def list(self, data: dict):
        sede = self.sede(data)
        ubicaciones = self.querys.scoped(UbicacionModel).filter(UbicacionModel.sede_id == sede.id).order_by(UbicacionModel.codigo).all()
        productos = dict(self.db.execute(text(
            "SELECT ubicacion_id, count(DISTINCT producto_id) FROM existencia WHERE sede_id = :s AND unidades > 0 GROUP BY ubicacion_id"),
            {"s": sede.id}).all())
        conteos = dict(self.db.execute(text(
            "SELECT DISTINCT ON (ubicacion_id) ubicacion_id, cerrado_en FROM conteo WHERE estado = 'cerrado' ORDER BY ubicacion_id, cerrado_en DESC")).all())
        hijos = {}
        for u in ubicaciones:
            hijos.setdefault(u.padre_id, []).append(u)
        # Orden de árbol: cada ubicación seguida de sus hijas, con su profundidad
        resultado = []

        def recorrer(padre_id, nivel):
            for u in sorted(hijos.get(padre_id, []), key=lambda x: (x.prioridad_venta, x.nombre)):
                directos = productos.get(u.id, 0)
                resultado.append({
                    "id": u.id, "nombre": u.nombre, "descripcion": u.descripcion, "codigo": u.codigo, "condicion": u.condicion,
                    "vendible": u.vendible, "prioridad_venta": u.prioridad_venta, "activo": u.activo, "padre_id": u.padre_id, "nivel": nivel,
                    "temp_min": u.temp_min_c10 / 10 if u.temp_min_c10 is not None else None,
                    "temp_max": u.temp_max_c10 / 10 if u.temp_max_c10 is not None else None,
                    "tiene_hijas": bool(hijos.get(u.id)), "productos": directos, "ultimo_conteo": conteos.get(u.id),
                })
                recorrer(u.id, nivel + 1)
        recorrer(None, 0)
        # Una zona muestra la suma de productos de lo que contiene
        for i, fila in enumerate(resultado):
            if fila["tiene_hijas"]:
                total, j = 0, i + 1
                while j < len(resultado) and resultado[j]["nivel"] > fila["nivel"]:
                    total += resultado[j]["productos"]
                    j += 1
                fila["productos"] = total
        return self.tools.output(200, "Ubicaciones.", {"sede": {"id": sede.id, "nombre": sede.nombre}, "ubicaciones": resultado})

    def contenido(self, data: dict):
        ubicacion = self.querys.get_own(UbicacionModel, data["ubicacion_id"], "ubicación")
        filas = self.db.execute(text("""
            SELECT p.id, p.nombre, l.numero, l.vence_en, e.unidades, e.lote_id
            FROM existencia e JOIN producto p ON p.id = e.producto_id JOIN lote l ON l.id = e.lote_id
            WHERE e.ubicacion_id = :u AND e.unidades <> 0 ORDER BY p.nombre, l.vence_en"""), {"u": ubicacion.id}).all()
        servicio = ServicioInventario(self.db, self.ctx)
        factores = {}
        resultado = []
        for producto_id, nombre, numero, vence, unidades, lote_id in filas:
            if producto_id not in factores:
                factores[producto_id] = servicio.factor_mostrar(servicio.producto(producto_id))
            resultado.append({"producto_id": producto_id, "producto": nombre, "lote_id": lote_id, "lote": numero, "vence_en": vence,
                              "unidades": unidades, "cantidad": formato(unidades, factores[producto_id])})
        return self.tools.output(200, "Contenido de la ubicación.", {"ubicacion": {"id": ubicacion.id, "nombre": ubicacion.nombre,
                                                                                  "codigo": ubicacion.codigo}, "contenido": resultado})

    def save(self, data: dict):
        condicion = data.get("condicion") or "ambiente"
        if condicion not in CONDICIONES:
            raise CustomException("La condición no es válida.")
        ubicacion_id = como_uuid(data.get("ubicacion_id"))
        actual = self.querys.get_own(UbicacionModel, ubicacion_id, "ubicación", lock=True) if ubicacion_id else None
        sede = self.querys.get_own(SedeModel, actual.sede_id, "sede") if actual else self.sede(data)
        padre = self.querys.get_own(UbicacionModel, data["padre_id"], "ubicación padre") if data.get("padre_id") else None
        if padre and padre.sede_id != sede.id:
            raise CustomException("La ubicación padre es de otra sede.")
        if padre and actual and (padre.id == actual.id or self.es_descendiente(padre, actual.id)):
            raise CustomException("Una ubicación no puede quedar dentro de sí misma.")
        if padre and self.db.execute(text("SELECT 1 FROM existencia WHERE ubicacion_id = :u AND unidades <> 0"), {"u": padre.id}).first():
            raise CustomException(f"{padre.nombre} tiene existencias: muévelas antes de crear ubicaciones dentro de ella.")
        codigo = (clean_text(data.get("codigo")) or self.codigo_sugerido(padre, data["nombre"])).upper()
        if not re.fullmatch(r"[A-Z0-9\-]{2,30}", codigo):
            raise CustomException("El código solo puede tener letras, números y guiones (2 a 30).")
        repetido = self.querys.scoped(UbicacionModel).filter(UbicacionModel.codigo == codigo)
        if actual:
            repetido = repetido.filter(UbicacionModel.id != actual.id)
        if repetido.first():
            raise CustomException(f"El código {codigo} ya existe.")
        campos = {
            "nombre": clean_text(data["nombre"]), "descripcion": clean_text(data.get("descripcion")), "codigo": codigo,
            "condicion": condicion, "vendible": condicion not in NO_VENDIBLES, "padre_id": padre.id if padre else None,
            "prioridad_venta": int(data.get("prioridad_venta") or (padre.prioridad_venta if padre else 100)),
            "temp_min_c10": int(float(data["temp_min"]) * 10) if condicion == "refrigerado" and data.get("temp_min") not in (None, "") else None,
            "temp_max_c10": int(float(data["temp_max"]) * 10) if condicion == "refrigerado" and data.get("temp_max") not in (None, "") else None,
        }
        if actual:
            antes = {k: getattr(actual, k) for k in campos}
            if actual.vendible != campos["vendible"] and self.db.execute(text(
                    "SELECT 1 FROM existencia WHERE ubicacion_id = :u AND unidades <> 0"), {"u": actual.id}).first():
                raise CustomException("No se puede cambiar entre vendible y no vendible con existencias adentro: muévelas primero.")
            for key, value in campos.items():
                setattr(actual, key, value)
            ubicacion = actual
            self.querys.audit("inventario.ubicacion.editar", "ubicacion", ubicacion.id, antes=antes, despues=campos, commit=False)
        else:
            ubicacion = UbicacionModel({**campos, "id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "sede_id": sede.id})
            self.db.add(ubicacion)
            self.db.flush()
            self.querys.audit("inventario.ubicacion.crear", "ubicacion", ubicacion.id, despues=campos, commit=False)
        self.db.commit()
        return self.tools.output(200, "Ubicación guardada.", {"id": ubicacion.id, "codigo": ubicacion.codigo})

    def es_descendiente(self, ubicacion, ancestro_id) -> bool:
        actual = ubicacion
        while actual and actual.padre_id:
            if actual.padre_id == ancestro_id:
                return True
            actual = self.db.get(UbicacionModel, actual.padre_id)
        return False

    def codigo_sugerido(self, padre, nombre: str) -> str:
        """ CEN-EXH-A-02: el código del padre más una sigla del nombre """
        palabras = [p for p in re.split(r"[^a-z0-9]+", normalize_text(nombre)) if p and p not in ("de", "del", "la", "el", "nivel")]
        numeros = [p for p in palabras if p.isdigit()]
        sigla = (numeros[-1].zfill(2) if numeros else (palabras[0][:3] if palabras else "UB")).upper()
        if padre:
            base = f"{padre.codigo}-{sigla}"
        else:
            primera = self.querys.scoped(UbicacionModel).first()
            base = f"{primera.codigo.split('-')[0] if primera else 'SED'}-{sigla}"
        # Si ya existe, el siguiente libre: CEN-CUA2, CEN-CUA3…
        codigo, n = base, 1
        while self.querys.scoped(UbicacionModel).filter(UbicacionModel.codigo == codigo).first():
            n += 1
            codigo = f"{base}{n}"
        return codigo

    # Nunca se borra (RG-03); solo se inactiva vacía y sin hijas activas
    def change_status(self, data: dict):
        ubicacion = self.querys.get_own(UbicacionModel, data["ubicacion_id"], "ubicación", lock=True)
        activo = data["activo"] is True
        if not activo:
            if self.db.execute(text("SELECT 1 FROM existencia WHERE ubicacion_id = :u AND unidades <> 0"), {"u": ubicacion.id}).first():
                raise CustomException("La ubicación tiene existencias: muévelas antes de inactivarla.")
            if self.querys.scoped(UbicacionModel).filter(UbicacionModel.padre_id == ubicacion.id, UbicacionModel.activo.is_(True)).first():
                raise CustomException("Tiene ubicaciones activas adentro: inactívalas primero.")
        ubicacion.activo = activo
        self.querys.audit("inventario.ubicacion.activar" if activo else "inventario.ubicacion.inactivar", "ubicacion", ubicacion.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Ubicación activada." if activo else "Ubicación inactivada.")
