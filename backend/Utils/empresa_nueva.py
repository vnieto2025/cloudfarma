"""
Creación de una empresa con sus datos iniciales en una sola transacción (F1-02 §2 paso 4, F1-01 §6).
La usan el registro público (bloque 2) y seed.py --demo.
"""
from datetime import timedelta
from sqlalchemy import text
from Models.empresa_model import EmpresaModel
from Models.sede_model import SedeModel
from Models.caja_model import CajaModel
from Models.rol_model import RolModel
from Models.rol_permiso_model import RolPermisoModel
from Models.parametro_model import ParametroModel
from Models.auditoria_model import AuditoriaModel
from Utils.catalogo import PLANTILLAS, PARAMETROS_EMPRESA, CATEGORIAS_INICIALES, IMPUESTOS_INICIALES, LISTA_INICIAL, TIPOS_CLIENTE
from Models.categoria_model import CategoriaModel
from Models.impuesto_model import ImpuestoModel
from Models.lista_precios_model import ListaPreciosModel
from Utils.contexto import fijar_empresa
from Utils.ubicaciones_iniciales import crear_ubicaciones
from Utils.caja_inicial import crear_caja_inicial
from Utils.tools import nuevo_id, fecha_local


def dias_de_prueba(db) -> int:
    valor = db.execute(text(
        "SELECT valor FROM parametro WHERE clave = 'dias_prueba' AND empresa_id IS NULL "
        "AND vigente_desde <= :hoy AND (vigente_hasta IS NULL OR vigente_hasta >= :hoy) ORDER BY vigente_desde DESC LIMIT 1"
    ), {"hoy": fecha_local()}).scalar()
    return int((valor or {}).get("valor", 30))


def crear_empresa(db, datos: dict, sede_nombre: str) -> dict:
    """ Crea empresa, sede, "Caja 1", roles de plantilla y parámetros. No hace commit: el llamador decide.
        Antes de insertar fija app.empresa_id con el id nuevo; así las políticas RLS aceptan cada fila. """
    empresa_id = nuevo_id()
    fijar_empresa(db, empresa_id)
    hoy = fecha_local()

    db.add(EmpresaModel({
        **datos, "id": empresa_id, "estado": "prueba", "prueba_hasta": hoy + timedelta(days=dias_de_prueba(db)),
    }))
    db.flush()
    sede = SedeModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": sede_nombre})
    db.add(sede)
    db.flush()
    caja = CajaModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede.id, "nombre": "Caja 1"})
    db.add(caja)
    db.flush()
    crear_ubicaciones(db, empresa_id, sede.id, sede_nombre)
    crear_caja_inicial(db, empresa_id, sede.id)

    roles = {}
    for plantilla, definicion in PLANTILLAS.items():
        rol = RolModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": definicion["nombre"], "plantilla": plantilla})
        db.add(rol)
        db.flush()
        roles[plantilla] = rol.id
        for permiso, modo in definicion["permisos"].items():
            db.add(RolPermisoModel({"empresa_id": empresa_id, "rol_id": rol.id, "permiso": permiso, "modo": modo}))

    for clave, valor in PARAMETROS_EMPRESA.items():
        db.add(ParametroModel({"id": nuevo_id(), "empresa_id": empresa_id, "clave": clave, "valor": valor,
                               "vigente_desde": hoy}))

    for orden, (nombre, grupo) in enumerate(CATEGORIAS_INICIALES, start=1):
        db.add(CategoriaModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "grupo": grupo, "orden": orden * 10}))
    for nombre, tipo, bp, fijo, activo in IMPUESTOS_INICIALES:
        db.add(ImpuestoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "tipo": tipo, "porcentaje_bp": bp,
                              "valor_fijo": fijo, "activo": activo}))
    db.add(ListaPreciosModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": LISTA_INICIAL, "defecto": True}))
    for nombre in TIPOS_CLIENTE:
        db.add(ListaPreciosModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre}))
    from Models.gasto_model import CategoriaGastoModel, CATEGORIAS_INICIALES as CATEGORIAS_GASTO
    for nombre in CATEGORIAS_GASTO:
        db.add(CategoriaGastoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre}))

    db.add(AuditoriaModel({"id": nuevo_id(), "empresa_id": empresa_id, "accion": "plataforma.empresa.crear",
                           "entidad": "empresa", "entidad_id": empresa_id}))
    db.flush()
    return {"empresa_id": empresa_id, "sede_id": sede.id, "caja_id": caja.id, "roles": roles}
