""" Revisión de seguridad (F1-02 §10.1 y F1-05 6.4): aislamiento recorriendo todos los endpoints, rutas sin sesión,
encabezados y límite de intentos por IP """
import os
import uuid
import pytest
from sqlalchemy import text
from fastapi.routing import APIRoute
from conftest import post, token_de, empresa_de
from Config.db import admin_engine

# Rutas que no se recorren con la sesión de B: cerrarían su propia sesión o son el ingreso (sin sesión)
EXCLUIDAS = {"/auth/salir"}
# Rutas que se usan sin sesión a propósito
PUBLICAS = {"/auth/ingresar", "/auth/2fa", "/auth/2fa/preparar_ingreso", "/auth/2fa/activar_ingreso", "/auth/enlace", "/auth/definir_clave",
            "/auth/recuperar", "/auth/refrescar", "/registro/solicitar", "/registro/verificar", "/registro/completar",
            "/auth/rescate", "/auth/2fa/llave", "/auth/2fa/llave/opciones", "/soporte/ingresar", "/estado",
            "/comprobante/ver", "/comprobante/abono"}  # comprobante digital: lo abre el cliente con su token (F2-01 §3.6)
TABLAS = {
    "producto_id": "producto", "equivalente_id": "producto", "presentacion_id": "presentacion", "costo_presentacion_id": "presentacion",
    "lote_id": "lote", "ubicacion_id": "ubicacion", "origen_id": "ubicacion", "destino_id": "ubicacion", "padre_id": "ubicacion",
    "usuario_id": "usuario", "rol_id": "rol", "copiar_de": "rol", "sede_id": "sede", "caja_id": "caja", "terminal_id": "terminal",
    "conteo_id": "conteo", "traslado_id": "traslado", "importacion_id": "importacion", "foto_id": "foto_producto",
    "documento_id": "documento_producto", "sesion_id": "sesion", "categoria_id": "categoria", "laboratorio_id": "laboratorio",
    "impuesto_id": "impuesto", "lista_id": "lista_precios", "entidad_id": "producto", "despues_de": "producto",
    "venta_id": "venta", "turno_id": "turno", "metodo_pago_id": "metodo_pago", "lista_precios_id": "lista_precios", "cliente_id": "cliente",
    "proveedor_id": "proveedor", "compra_id": "compra", "borrador_id": "compra_borrador", "credito_id": "credito", "abono_id": "abono",
    "cuenta_id": "cuenta_por_pagar", "cuenta_bancaria_id": "cuenta_bancaria", "pago_id": "pago_proveedor",
    "gasto_id": "gasto", "promocion_id": "promocion", "alerta_id": "alerta", "medico_id": "medico",
}


def rutas_post():
    """ Todas las rutas POST de la aplicación, también las de los routers incluidos (en esta versión de FastAPI quedan anidados) """
    from main import app
    rutas = set()

    def recorrer(lista):
        for ruta in lista:
            if isinstance(ruta, APIRoute) and "POST" in ruta.methods:
                rutas.add(ruta.path)
            anidado = getattr(ruta, "original_router", None)
            if anidado is not None:
                recorrer(anidado.routes)
            recorrer(getattr(ruta, "routes", None) or [])
    recorrer(app.router.routes)
    return sorted(rutas)


@pytest.fixture(scope="module")
def marcas_de_a():
    """ Un registro de cada tabla de la droguería A y los textos que la delatarían si aparecen en una respuesta para B """
    empresa_a = empresa_de("admin@lasalud.demo")[0]
    ids, marcas = {}, set()
    with admin_engine.connect() as c:
        for tabla in set(TABLAS.values()):
            fila = c.execute(text(f"SELECT id FROM {tabla} WHERE empresa_id = :e LIMIT 1"), {"e": empresa_a}).first()
            if fila:
                ids[tabla] = str(fila[0])
        for (valor,) in c.execute(text("SELECT id::text FROM producto WHERE empresa_id = :e UNION ALL SELECT id::text FROM lote WHERE empresa_id = :e "
                                       "UNION ALL SELECT id::text FROM usuario WHERE empresa_id = :e UNION ALL SELECT correo::text FROM usuario WHERE empresa_id = :e "
                                       "AND correo NOT LIKE 'contador@%' UNION ALL SELECT id::text FROM ubicacion WHERE empresa_id = :e "
                                       "UNION ALL SELECT id::text FROM compra WHERE empresa_id = :e UNION ALL SELECT nombre FROM proveedor WHERE empresa_id = :e "
                                       "UNION ALL SELECT nombre FROM cliente WHERE empresa_id = :e UNION ALL SELECT id::text FROM credito WHERE empresa_id = :e "
                                       "UNION ALL SELECT nombre FROM cuenta_bancaria WHERE empresa_id = :e UNION ALL SELECT id::text FROM gasto WHERE empresa_id = :e "
                                       "UNION ALL SELECT id::text FROM promocion WHERE empresa_id = :e UNION ALL SELECT id::text FROM alerta WHERE empresa_id = :e "
                                       "UNION ALL SELECT registro_profesional FROM medico WHERE empresa_id = :e"),
                                       {"e": empresa_a}).all():
            marcas.add(valor)
    marcas.add("Droguería La Salud")
    return ids, marcas


def test_ningun_endpoint_entrega_datos_de_otra_empresa(client, marcas_de_a):
    ids, marcas = marcas_de_a
    token_b = token_de(client, "admin@sanjorge.demo")
    cuerpo = {campo: ids[tabla] for campo, tabla in TABLAS.items() if tabla in ids}
    revisadas, filtraciones = 0, []
    for ruta in rutas_post():
        if ruta in EXCLUIDAS or ruta in PUBLICAS:
            continue
        for body in ({}, cuerpo):
            r = client.post(ruta, json=body, headers={"accept": "application/json", "Authorization": f"Bearer {token_b}",
                                                      "Idempotency-Key": uuid.uuid4().hex})
            contenido = r.text if "json" in r.headers.get("content-type", "") else r.content.decode("utf-8", "ignore")
            encontradas = [m for m in marcas if m in contenido]
            if encontradas:
                filtraciones.append((ruta, r.status_code, encontradas[:3]))
        revisadas += 1
    assert revisadas > 80
    assert not filtraciones, filtraciones
    # Control: con la sesión de A, las mismas marcas sí aparecen (la prueba sabe detectar una filtración)
    token_a = token_de(client, "admin@lasalud.demo")
    propias = post(client, "/producto/list", token=token_a).text + post(client, "/usuario/list", token=token_a).text
    assert any(m in propias for m in marcas)


def test_ninguna_ruta_de_negocio_responde_sin_sesion(client):
    abiertas = []
    for ruta in rutas_post():
        if ruta in PUBLICAS:
            continue
        r = client.post(ruta, json={}, headers={"accept": "application/json"})
        if r.status_code != 401:
            abiertas.append((ruta, r.status_code))
    assert len(rutas_post()) > 90
    assert not abiertas, abiertas


def test_encabezados_de_seguridad(client):
    r = post(client, "/auth/ingresar", {"correo": "nadie@nada.demo", "clave": "x" * 10})
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_limite_de_intentos_por_ip(client):
    from Middleware.seguridad import ventanas
    anterior = os.environ["LIMITE_PUBLICO"]
    os.environ["LIMITE_PUBLICO"] = "3"
    ventanas.golpes.clear()
    try:
        respuestas = [post(client, "/auth/recuperar", {"correo": "nadie@nada.demo"}).status_code for _ in range(4)]
        assert respuestas[:3] == [200, 200, 200] and respuestas[3] == 429
    finally:
        os.environ["LIMITE_PUBLICO"] = anterior
        ventanas.golpes.clear()


def test_respuestas_sin_claves_ni_secretos(client):
    """ Ninguna respuesta incluye hashes de clave, secretos TOTP ni hashes de tokens """
    token = token_de(client, "admin@lasalud.demo")
    for ruta in ("/usuario/list", "/auth/yo", "/terminal/list", "/sesion/list", "/auditoria/list"):
        contenido = post(client, ruta, token=token).text
        for prohibido in ("hash_clave", "argon2", "mfa_totp_secreto", "refresh_hash", "token_hash", "codigo_emparejamiento_hash"):
            assert prohibido not in contenido, (ruta, prohibido)
