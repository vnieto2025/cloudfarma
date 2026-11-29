from Utils.tools import Tools, CustomException, clean_text, como_uuid, nuevo_id
from Querys.plataforma import PlataformaQuerys
from Models.rol_model import RolModel
from Models.rol_permiso_model import RolPermisoModel, MODOS_PERMISO
from Models.permiso_model import PermisoModel


class Rol:
    """ Roles de la empresa con sus permisos (F1-02 §4). Cada permiso va directo o con autorización del supervisor """

    def __init__(self, db, ctx: dict):
        self.db = db
        self.ctx = ctx
        self.tools = Tools()
        self.querys = PlataformaQuerys(db, ctx)

    def list(self, data: dict):
        roles = self.querys.scoped(RolModel).order_by(RolModel.activo.desc(), RolModel.nombre).all()
        permisos = self.querys.permisos_por_rol([r.id for r in roles])
        usuarios = self.querys.usuarios_por_rol()
        catalogo = self.db.query(PermisoModel).order_by(PermisoModel.modulo, PermisoModel.codigo).all()
        return self.tools.output(200, "Roles de la droguería.", {
            "roles": [{
                "id": rol.id, "nombre": rol.nombre, "plantilla": rol.plantilla, "activo": rol.activo,
                "editable": rol.plantilla != "administrador", "usuarios": usuarios.get(rol.id, 0),
                "permisos": permisos.get(rol.id, {}),
            } for rol in roles],
            "permisos": [{"codigo": p.codigo, "modulo": p.modulo, "tipo": p.tipo, "descripcion": p.descripcion,
                          "supervisable": p.supervisable} for p in catalogo],
        })

    # Rol nuevo, vacío o copiando los permisos de otro
    def create(self, data: dict):
        nombre = clean_text(data["nombre"])
        if self.querys.scoped(RolModel).filter(RolModel.nombre == nombre).first():
            raise CustomException("Ya existe un rol con ese nombre.")
        rol = RolModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "nombre": nombre})
        self.db.add(rol)
        self.db.flush()
        if data.get("copiar_de"):
            base = self.querys.get_own(RolModel, data["copiar_de"], "rol")
            for permiso, modo in self.querys.permisos_por_rol([base.id]).get(base.id, {}).items():
                self.db.add(RolPermisoModel({"empresa_id": self.ctx["empresa_id"], "rol_id": rol.id, "permiso": permiso, "modo": modo}))
        self.querys.audit("plataforma.rol.crear", "rol", rol.id, despues={"nombre": nombre}, commit=False)
        self.db.commit()
        return self.tools.output(201, "Rol creado.", {"id": rol.id})

    # Reemplaza los permisos del rol. El de Administrador no se edita: siempre tiene todo
    def update_permisos(self, data: dict):
        rol = self.querys.get_own(RolModel, data["rol_id"], "rol", lock=True)
        if rol.plantilla == "administrador":
            raise CustomException("El rol Administrador siempre tiene todos los permisos.")
        catalogo = {p.codigo: p for p in self.db.query(PermisoModel).all()}
        nuevos = {}
        for codigo, modo in (data.get("permisos") or {}).items():
            if codigo not in catalogo:
                raise CustomException(f"El permiso {codigo} no existe.")
            if modo not in MODOS_PERMISO:
                raise CustomException(f"El modo de {codigo} no es válido.")
            if modo == "con_supervisor" and not catalogo[codigo].supervisable:
                raise CustomException(f"«{catalogo[codigo].descripcion}» no admite autorización del supervisor.")
            nuevos[codigo] = modo
        if not nuevos:
            raise CustomException("El rol debe tener al menos un permiso.")

        antes = self.querys.permisos_por_rol([rol.id]).get(rol.id, {})
        self.db.query(RolPermisoModel).filter(RolPermisoModel.rol_id == rol.id).delete()
        for codigo, modo in nuevos.items():
            self.db.add(RolPermisoModel({"empresa_id": self.ctx["empresa_id"], "rol_id": rol.id, "permiso": codigo, "modo": modo}))
        self.db.flush()
        if self.querys.administradores_activos() == 0:
            raise CustomException("La droguería se quedaría sin nadie que administre usuarios.")
        self.querys.audit("plataforma.rol.permisos", "rol", rol.id, antes=antes, despues=nuevos, commit=False)
        self.db.commit()
        return self.tools.output(200, "Permisos del rol actualizados. Aplican desde la próxima acción de cada usuario.")

    def rename(self, data: dict):
        rol = self.querys.get_own(RolModel, como_uuid(data["rol_id"]), "rol", lock=True)
        nombre = clean_text(data["nombre"])
        if self.querys.scoped(RolModel).filter(RolModel.nombre == nombre, RolModel.id != rol.id).first():
            raise CustomException("Ya existe un rol con ese nombre.")
        antes = rol.nombre
        rol.nombre = nombre
        self.querys.audit("plataforma.rol.editar", "rol", rol.id, antes={"nombre": antes}, despues={"nombre": nombre}, commit=False)
        self.db.commit()
        return self.tools.output(200, "Rol actualizado.")
