from sqlalchemy import text
from Querys.base import Querys
from Models.usuario_model import UsuarioModel
from Models.sesion_model import SesionModel
from Utils.contexto import fijar_empresa


class AuthQuerys(Querys):

    # Empresas donde existe el correo (función SECURITY DEFINER: antes de ingresar no hay empresa para RLS, ADR-014)
    def empresas_por_correo(self, correo: str):
        filas = self.db.execute(text("SELECT empresa_id, usuario_id, nombre_comercial FROM ingreso_empresas(:c)"),
                                {"c": correo}).all()
        self.db.rollback()
        return [dict(fila._mapping) for fila in filas]

    # Entra al contexto de una empresa: desde aquí todo pasa por RLS
    def entrar_a_empresa(self, empresa_id, usuario_id=None):
        self.ctx = {"empresa_id": empresa_id, "usuario_id": usuario_id}
        fijar_empresa(self.db, empresa_id, usuario_id)

    # Se bloquea la fila: dos intentos simultáneos no pierden la cuenta de intentos fallidos
    def usuario_para_ingreso(self, usuario_id):
        return self.db.query(UsuarioModel).filter(UsuarioModel.id == usuario_id).with_for_update().first()

    def sesion(self, sesion_id, lock=False):
        query = self.db.query(SesionModel).filter(SesionModel.id == sesion_id)
        return (query.with_for_update() if lock else query).first()
