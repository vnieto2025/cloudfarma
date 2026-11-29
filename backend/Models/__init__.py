# Importa todos los modelos para que BASE.metadata conozca todas las tablas
from Models.empresa_model import EmpresaModel  # noqa: F401
from Models.sede_model import SedeModel  # noqa: F401
from Models.caja_model import CajaModel  # noqa: F401
from Models.terminal_model import TerminalModel  # noqa: F401
from Models.usuario_model import UsuarioModel  # noqa: F401
from Models.usuario_webauthn_model import UsuarioWebauthnModel  # noqa: F401
from Models.usuario_sede_model import UsuarioSedeModel  # noqa: F401
from Models.permiso_model import PermisoModel  # noqa: F401
from Models.rol_model import RolModel  # noqa: F401
from Models.rol_permiso_model import RolPermisoModel  # noqa: F401
from Models.usuario_rol_model import UsuarioRolModel  # noqa: F401
from Models.sesion_model import SesionModel  # noqa: F401
from Models.autorizacion_supervisor_model import AutorizacionSupervisorModel  # noqa: F401
from Models.auditoria_model import AuditoriaModel  # noqa: F401
from Models.parametro_model import ParametroModel  # noqa: F401
from Models.idempotencia_model import IdempotenciaModel  # noqa: F401
