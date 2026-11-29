"""
Consumo de la autorización del supervisor dentro de la acción protegida (F1-02 §5 paso 5).

Uso en una clase, en la misma transacción de la acción:

    autorizacion_id = consumir(self.db, self.ctx, "inventario.ajustar", "ajuste", ajuste_id)
    ...
    self.querys.audit(..., autorizacion_id=autorizacion_id, commit=False)

Con el permiso directo devuelve None. Con permiso "con supervisor" exige el encabezado X-Autorizacion:
un token que no sirve para otra acción, otra entidad, otro usuario, después de 2 minutos ni una segunda vez.
"""
from Models.autorizacion_supervisor_model import AutorizacionSupervisorModel
from Utils.contexto import prohibido, REQUIERE_SUPERVISOR
from Utils.seguridad import sha256, iguales
from Utils.tools import como_uuid, now


def consumir(db, ctx: dict, permiso: str, entidad: str = None, entidad_id=None):
    modo = ctx["permisos"].get(permiso)
    if modo == "directo":
        return None
    if modo != "con_supervisor":
        raise prohibido("sin_permiso", "No tienes permiso para esto.")

    partes = (ctx.get("autorizacion") or "").split(".", 1)
    autorizacion_id = como_uuid(partes[0]) if len(partes) == 2 else None
    rechazo = prohibido(REQUIERE_SUPERVISOR, "La autorización no sirve para esta acción o ya venció. Pídela de nuevo.", permiso=permiso)
    if not autorizacion_id:
        raise rechazo
    autorizacion = db.query(AutorizacionSupervisorModel).filter(
        AutorizacionSupervisorModel.id == autorizacion_id,
        AutorizacionSupervisorModel.empresa_id == ctx["empresa_id"]).with_for_update().first()
    valida = (
        autorizacion is not None
        and iguales(autorizacion.token_hash, sha256(partes[1]))
        and autorizacion.permiso == permiso
        and autorizacion.solicitante_id == ctx["usuario_id"]
        and autorizacion.usada_en is None
        and autorizacion.vence_en >= now()
        and (autorizacion.entidad is None or autorizacion.entidad == entidad)
        and (autorizacion.entidad_id is None or autorizacion.entidad_id == como_uuid(entidad_id))
    )
    if not valida:
        raise rechazo
    autorizacion.usada_en = now()
    return autorizacion.id
