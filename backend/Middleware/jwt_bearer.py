from fastapi.security import HTTPBearer
from Utils.tools import ip_valida
from fastapi import Request
from starlette.concurrency import run_in_threadpool
from Utils.seguridad import validar_acceso
from Utils.contexto import cargar_contexto, exigir, sesion_invalida


class JWTBearer(HTTPBearer):
    """ Autentica la petición y deja el contexto en request.state.user.

        permisos: basta con tener uno de la lista (F1-02 §4.3). Si solo se tiene "con supervisor",
        responde 403 REQUIERE_SUPERVISOR salvo que la petición traiga X-Autorizacion (se valida en la clase). """

    def __init__(self, permisos: list = None):
        super(JWTBearer, self).__init__(auto_error=False)
        self.permisos = permisos

    async def __call__(self, request: Request):
        auth = await super().__call__(request)
        if not auth:
            raise sesion_invalida("Debes iniciar sesión.")
        token_data = validar_acceso(auth.credentials)

        ctx = await run_in_threadpool(
            cargar_contexto,
            token_data,
            ip_valida(request.client.host if request.client else None),
            request.headers.get("user-agent"),
        )
        ctx["modo"] = exigir(ctx, self.permisos, autorizado=bool(request.headers.get("x-autorizacion")))
        ctx["autorizacion"] = request.headers.get("x-autorizacion")
        ctx["idempotencia"] = request.headers.get("idempotency-key")
        request.state.user = ctx
