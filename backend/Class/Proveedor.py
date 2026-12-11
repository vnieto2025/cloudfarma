from sqlalchemy import or_, func
from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id, now
from Utils import nit as nits
from Querys.compras import ComprasQuerys
from Models.proveedor_model import ProveedorModel
from Models.compra_model import CompraModel


def pct_a_bp(valor) -> int:
    """ "2,5" o 2.5 (%) a puntos básicos (250) """
    if valor in (None, ""):
        return 0
    try:
        bp = round(float(str(valor).replace(",", ".")) * 100)
    except ValueError:
        raise CustomException("El descuento por pronto pago no es un número.")
    if not 0 <= bp <= 10000:
        raise CustomException("El descuento por pronto pago debe estar entre 0 % y 100 %.")
    return bp


class Proveedor:
    """ Proveedores (11-04, 14-modelo-de-datos §14.6): NIT con dígito de verificación, plazo y pronto pago. Se inactivan, no se borran """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = ComprasQuerys(db, ctx)

    @staticmethod
    def a_dict(p, compras=None) -> dict:
        return {"id": p.id, "nit": p.nit, "dv": p.dv, "nit_completo": f"{p.nit}-{p.dv}" if p.dv is not None else p.nit, "nombre": p.nombre,
                "contacto": p.contacto, "telefono": p.telefono, "correo": p.correo, "plazo_dias": p.plazo_dias,
                "pronto_pago_pct": p.pronto_pago_bp / 100, "pronto_pago_dias": p.pronto_pago_dias, "activo": p.activo,
                **({"compras": compras.get(p.id, (0, None))[0], "ultima_compra": compras.get(p.id, (0, None))[1]} if compras is not None else {})}

    def list(self, data: dict):
        query = self.querys.scoped(ProveedorModel)
        if not data.get("todos"):
            query = query.filter(ProveedorModel.activo.is_(True))
        texto = clean_text(data.get("q"))
        if texto:
            query = query.filter(or_(ProveedorModel.nombre.ilike(f"%{texto}%"), ProveedorModel.nit.like(f"{nits.limpiar(texto) or texto}%")))
        proveedores = query.order_by(ProveedorModel.nombre).limit(300).all()
        compras = {pid: (n, ultima) for pid, n, ultima in self.querys.scoped(CompraModel).with_entities(
            CompraModel.proveedor_id, func.count(CompraModel.id), func.max(CompraModel.creado_en)).filter(
            CompraModel.proveedor_id.in_([p.id for p in proveedores] or [None])).group_by(CompraModel.proveedor_id).all()}
        return self.tools.output(200, "Proveedores.", [self.a_dict(p, compras) for p in proveedores])

    def save(self, data: dict):
        nit = nits.limpiar(data.get("nit"))
        if not 6 <= len(nit) <= 15:
            raise CustomException("El NIT debe tener entre 6 y 15 dígitos, sin el dígito de verificación.")
        dv = nits.digito_verificacion(nit)
        if data.get("dv") not in (None, "") and int(data["dv"]) != dv:
            raise CustomException(f"El dígito de verificación del NIT {nit} es {dv}, no {data['dv']}. Revisa el NIT.")
        nombre = clean_text(data.get("nombre"))
        valores = {"nit": nit, "dv": dv, "nombre": nombre, "contacto": clean_text(data.get("contacto")),
                   "telefono": clean_text(data.get("telefono")), "correo": (clean_text(data.get("correo")) or None),
                   "plazo_dias": int(data.get("plazo_dias") or 0), "pronto_pago_bp": pct_a_bp(data.get("pronto_pago_pct")),
                   "pronto_pago_dias": int(data.get("pronto_pago_dias") or 0)}
        if valores["plazo_dias"] < 0 or valores["plazo_dias"] > 365:
            raise CustomException("El plazo debe estar entre 0 y 365 días.")
        if valores["pronto_pago_bp"] and not valores["pronto_pago_dias"]:
            raise CustomException("Indica en cuántos días aplica el descuento por pronto pago.")
        otro = self.querys.scoped(ProveedorModel).filter(ProveedorModel.nit == nit).first()
        proveedor_id = como_uuid(data.get("proveedor_id"))
        if otro and otro.id != proveedor_id:
            raise CustomException(f"Ya existe el proveedor {otro.nombre} con el NIT {nit}-{dv}.", 409)
        if proveedor_id:
            proveedor = self.querys.get_own(ProveedorModel, proveedor_id, "proveedor")
            antes = self.a_dict(proveedor)
            for k, v in valores.items():
                setattr(proveedor, k, v)
            proveedor.actualizado_en = now()
            self.db.flush()
            self.querys.audit("compras.proveedor.editar", "proveedor", proveedor.id, antes=antes, despues=self.a_dict(proveedor), commit=False)
            mensaje = "Proveedor actualizado."
        else:
            proveedor = ProveedorModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], **valores})
            self.db.add(proveedor)
            self.db.flush()
            self.querys.audit("compras.proveedor.crear", "proveedor", proveedor.id, despues={"nit": nit, "nombre": nombre}, commit=False)
            mensaje = "Proveedor creado."
        self.db.commit()
        return self.tools.output(201 if not proveedor_id else 200, mensaje, self.a_dict(proveedor))

    def change_status(self, data: dict):
        proveedor = self.querys.get_own(ProveedorModel, data["proveedor_id"], "proveedor")
        activo = data.get("activo") is True
        if proveedor.activo != activo:
            proveedor.activo = activo
            proveedor.actualizado_en = now()
            self.querys.audit("compras.proveedor." + ("activar" if activo else "inactivar"), "proveedor", proveedor.id, commit=False)
        self.db.commit()
        return self.tools.output(200, "Proveedor activado." if activo else "Proveedor inactivado.", self.a_dict(proveedor))
