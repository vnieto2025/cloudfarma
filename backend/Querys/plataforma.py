from sqlalchemy import func, text
from Querys.base import Querys
from Models.usuario_model import UsuarioModel
from Models.rol_model import RolModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.usuario_sede_model import UsuarioSedeModel
from Models.rol_permiso_model import RolPermisoModel
from Models.sede_model import SedeModel
from Models.caja_model import CajaModel
from Models.sesion_model import SesionModel
from Models.terminal_model import TerminalModel
from Utils.contexto import permisos_de_usuario


def dispositivo(agente: str, terminal: str = None) -> str:
    """ "celular", "tablet" o "computador" según el navegador; si la sesión tiene terminal, su nombre """
    if terminal:
        return terminal
    agente = (agente or "").lower()
    if "ipad" in agente or "tablet" in agente:
        return "tablet"
    if "mobile" in agente or "android" in agente or "iphone" in agente:
        return "celular"
    return "computador"


class PlataformaQuerys(Querys):
    """ Consultas de usuarios, roles, sedes, cajas, sesiones y terminales de la empresa """

    def correo_existe(self, correo: str, exclude_id=None):
        query = self.scoped(UsuarioModel).filter(UsuarioModel.correo == correo)
        if exclude_id:
            query = query.filter(UsuarioModel.id != exclude_id)
        return query.first() is not None

    def roles_por_id(self, rol_ids: list):
        roles = self.scoped(RolModel).filter(RolModel.id.in_(rol_ids), RolModel.activo.is_(True)).all() if rol_ids else []
        return roles

    def sedes_por_id(self, sede_ids: list):
        return self.scoped(SedeModel).filter(SedeModel.id.in_(sede_ids), SedeModel.activo.is_(True)).all() if sede_ids else []

    def roles_de(self, usuario_ids: list) -> dict:
        filas = self.db.query(UsuarioRolModel.usuario_id, RolModel).join(RolModel, RolModel.id == UsuarioRolModel.rol_id).filter(
            UsuarioRolModel.usuario_id.in_(usuario_ids)).order_by(RolModel.nombre).all() if usuario_ids else []
        resultado = {}
        for usuario_id, rol in filas:
            resultado.setdefault(usuario_id, []).append(rol)
        return resultado

    def sedes_de(self, usuario_ids: list) -> dict:
        filas = self.db.query(UsuarioSedeModel.usuario_id, SedeModel).join(SedeModel, SedeModel.id == UsuarioSedeModel.sede_id).filter(
            UsuarioSedeModel.usuario_id.in_(usuario_ids)).order_by(SedeModel.nombre).all() if usuario_ids else []
        resultado = {}
        for usuario_id, sede in filas:
            resultado.setdefault(usuario_id, []).append(sede)
        return resultado

    def ultimos_accesos(self) -> dict:
        """ Último ingreso de cada usuario con su dispositivo (boceto: "Hoy 7:01 a.m. · Caja 1") """
        filas = self.db.execute(text("""
            SELECT DISTINCT ON (s.usuario_id) s.usuario_id, s.inicio, s.agente, t.nombre AS terminal
            FROM sesion s LEFT JOIN terminal t ON t.id = s.terminal_id
            WHERE s.empresa_id = :e ORDER BY s.usuario_id, s.inicio DESC"""), {"e": self.empresa_id}).all()
        return {f.usuario_id: {"en": f.inicio, "dispositivo": dispositivo(f.agente, f.terminal)} for f in filas}

    def asignar(self, usuario_id, rol_ids: list, sede_ids: list):
        self.db.query(UsuarioRolModel).filter(UsuarioRolModel.usuario_id == usuario_id).delete()
        self.db.query(UsuarioSedeModel).filter(UsuarioSedeModel.usuario_id == usuario_id).delete()
        for rol_id in rol_ids:
            self.db.add(UsuarioRolModel({"empresa_id": self.empresa_id, "usuario_id": usuario_id, "rol_id": rol_id}))
        for sede_id in sede_ids:
            self.db.add(UsuarioSedeModel({"empresa_id": self.empresa_id, "usuario_id": usuario_id, "sede_id": sede_id}))
        self.db.flush()

    def administradores_activos(self, excluir_usuario=None) -> int:
        """ Usuarios activos que pueden administrar usuarios (config.usuarios directo): nunca debe quedar ninguno """
        usuarios = self.scoped(UsuarioModel).filter(UsuarioModel.activo.is_(True))
        if excluir_usuario:
            usuarios = usuarios.filter(UsuarioModel.id != excluir_usuario)
        return sum(1 for u in usuarios.all() if permisos_de_usuario(self.db, u.id).get("config.usuarios") == "directo")

    def cerrar_sesiones(self, usuario_id=None, terminal_id=None, motivo="cierre_remoto", ahora=None):
        query = self.scoped(SesionModel).filter(SesionModel.fin.is_(None))
        if usuario_id:
            query = query.filter(SesionModel.usuario_id == usuario_id)
        if terminal_id:
            query = query.filter(SesionModel.terminal_id == terminal_id)
        sesiones = query.all()
        for sesion in sesiones:
            sesion.fin, sesion.motivo_fin = ahora, motivo
        return len(sesiones)

    def permisos_por_rol(self, rol_ids: list) -> dict:
        filas = self.db.query(RolPermisoModel).filter(RolPermisoModel.rol_id.in_(rol_ids)).all() if rol_ids else []
        resultado = {}
        for fila in filas:
            resultado.setdefault(fila.rol_id, {})[fila.permiso] = fila.modo
        return resultado

    def usuarios_por_rol(self) -> dict:
        filas = self.db.query(UsuarioRolModel.rol_id, func.count()).join(
            UsuarioModel, UsuarioModel.id == UsuarioRolModel.usuario_id).filter(
            UsuarioModel.activo.is_(True)).group_by(UsuarioRolModel.rol_id).all()
        return dict(filas)

    def cajas_de(self, sede_ids: list) -> dict:
        filas = self.scoped(CajaModel).filter(CajaModel.sede_id.in_(sede_ids)).order_by(CajaModel.nombre).all() if sede_ids else []
        resultado = {}
        for caja in filas:
            resultado.setdefault(caja.sede_id, []).append(caja)
        return resultado

    def terminal_por_codigo(self, codigo_hash: str):
        return self.scoped(TerminalModel).filter(TerminalModel.codigo_emparejamiento_hash == codigo_hash,
                                                 TerminalModel.estado == "pendiente").with_for_update().first()
