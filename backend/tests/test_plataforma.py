""" Bloque 2 de la fase 1 (F1-02 §10): alta de empresa, 2FA, usuarios y roles, supervisor, terminales, auditoría y parámetros """
from datetime import timedelta
from sqlalchemy import text
from conftest import post, ingresar, token_de, segundo_paso, codigo_totp, enlace_en, empresa_de, SECRETOS
from Config.db import SessionLocal, admin_engine
from Utils.contexto import fijar_empresa
from Utils.autorizacion import consumir
from Utils.visibilidad import filtrar
from Utils import nit as nits
from Utils.tools import now


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def error(r, status=400):
    assert r.status_code == status, r.text
    return r.json().get("message") or r.json().get("detail", {}).get("mensaje")


def ids(client, token):
    usuarios = datos(post(client, "/usuario/list", token=token))
    roles = datos(post(client, "/rol/list", token=token))["roles"]
    sedes = datos(post(client, "/sede/list", token=token))
    return ({u["correo"]: u for u in usuarios}, {r["plantilla"] or r["nombre"]: r for r in roles}, sedes)


# ---------- 2FA ----------

def test_el_administrador_debe_configurar_2fa_y_luego_lo_usa(client):
    r = datos(post(client, "/auth/ingresar", {"correo": "admin@sanjorge.demo", "clave": "farmacia2026"}))
    if "token" not in r:
        assert r["paso"] in ("configurar_2fa", "2fa")
        if r["paso"] == "configurar_2fa":
            preparado = datos(post(client, "/auth/2fa/preparar_ingreso", {"reto": r["reto"]}))
            assert preparado["qr_svg"].startswith("<svg") and preparado["uri"].startswith("otpauth://totp/")
            assert error(post(client, "/auth/2fa/activar_ingreso", {"reto": r["reto"], "codigo": "000000"}), 401)
            SECRETOS["admin@sanjorge.demo"] = preparado["secreto"]
            assert datos(post(client, "/auth/2fa/activar_ingreso", {"reto": r["reto"], "codigo": codigo_totp("admin@sanjorge.demo")}))["token"]
    # Desde ahora le pide el código
    r = datos(post(client, "/auth/ingresar", {"correo": "admin@sanjorge.demo", "clave": "farmacia2026"}))
    assert r["paso"] == "2fa"
    # El reto no sirve como token de acceso
    assert post(client, "/auth/yo", token=r["reto"]).status_code == 401
    assert segundo_paso(client, "admin@sanjorge.demo", r)["token"]


def test_un_codigo_usado_no_vuelve_a_servir(client):
    ingresar(client, "admin@lasalud.demo")
    r = datos(post(client, "/auth/ingresar", {"correo": "admin@lasalud.demo", "clave": "farmacia2026"}))
    codigo = codigo_totp("admin@lasalud.demo")
    assert datos(post(client, "/auth/2fa", {"reto": r["reto"], "codigo": codigo}))["token"]
    r = datos(post(client, "/auth/ingresar", {"correo": "admin@lasalud.demo", "clave": "farmacia2026"}))
    assert error(post(client, "/auth/2fa", {"reto": r["reto"], "codigo": codigo}), 401)


def test_quien_no_esta_obligado_entra_sin_2fa(client):
    assert ingresar(client, "regente@lasalud.demo")["token"]


# ---------- Alta de empresa ----------

def test_nit_con_digito_de_verificacion():
    assert nits.digito_verificacion("900123456") == 8
    assert nits.valido("901765432", 1)
    assert not nits.valido("900123456", 3)


def test_alta_de_empresa_completa(client, correos):
    base = {"nit": "800197268", "dv": nits.digito_verificacion("800197268"), "razon_social": "Droguería Nueva S.A.S.",
            "nombre_comercial": "Droguería Nueva", "admin_nombre": "Ana Nueva", "admin_correo": "ana@nueva.demo",
            "telefono": "3001234567", "sede_nombre": "Principal", "acepta_terminos": True}
    assert "dígito" in error(post(client, "/registro/solicitar", {**base, "dv": (base["dv"] + 1) % 10}))
    assert "términos" in error(post(client, "/registro/solicitar", {**base, "acepta_terminos": False}))
    assert "Ya existe" in error(post(client, "/registro/solicitar", {**base, "nit": "900123456", "dv": 8}))

    datos(post(client, "/registro/solicitar", base))
    token = enlace_en(correos[-1]["texto"])
    assert datos(post(client, "/registro/verificar", {"token": token}))["nombre_comercial"] == "Droguería Nueva"
    assert "común" in error(post(client, "/registro/completar", {"token": token, "clave": "1234567890"}))

    paso = datos(post(client, "/registro/completar", {"token": token, "clave": "nuestra droguería 2026"}))
    assert paso["paso"] == "configurar_2fa"  # sin 2FA no entra
    sesion = segundo_paso(client, "ana@nueva.demo", paso)
    yo = sesion["usuario"]
    assert yo["empresa"]["nombre"] == "Droguería Nueva" and yo["empresa"]["estado"] == "prueba"
    assert [s["nombre"] for s in yo["sedes"]] == ["Principal"]
    # Solo ve sus propios usuarios
    assert [u["correo"] for u in datos(post(client, "/usuario/list", token=sesion["token"]))] == ["ana@nueva.demo"]
    # El enlace no sirve dos veces
    assert error(post(client, "/registro/completar", {"token": token, "clave": "otra clave segura 1"}), 410)
    roles = datos(post(client, "/rol/list", token=sesion["token"]))["roles"]
    assert sorted(r["nombre"] for r in roles) == ["Administrador", "Bodega", "Cajero", "Contador", "Regente"]


# ---------- Usuarios ----------

def test_crear_usuario_y_definir_su_clave(client, correos):
    admin = token_de(client, "admin@lasalud.demo")
    usuarios, roles, sedes = ids(client, admin)
    nuevo = {"nombre": "Laura Gómez", "correo": "laura@lasalud.demo", "cargo": "Cajera", "rol_ids": [roles["cajero"]["id"]],
             "sede_ids": [sedes[0]["id"]]}
    assert "correo" in error(post(client, "/usuario/create", {**nuevo, "correo": "cajero@lasalud.demo"}, token=admin))
    datos(post(client, "/usuario/create", nuevo, token=admin))
    assert correos[-1]["para"] == "laura@lasalud.demo" and "farmacia" not in correos[-1]["texto"]  # nunca una clave
    # No puede entrar hasta definir la clave (no hay clave de fábrica)
    assert error(post(client, "/auth/ingresar", {"correo": "laura@lasalud.demo", "clave": "x" * 10}), 401)

    token = enlace_en(correos[-1]["texto"])
    enlace = datos(post(client, "/auth/enlace", {"token": token}))
    assert enlace["tipo"] == "definir_clave" and enlace["empresa"] == "Droguería La Salud"
    sesion = datos(post(client, "/auth/definir_clave", {"token": token, "clave": "mi clave de cajera"}))
    assert sesion["usuario"]["permisos"]["caja.vender"] == "directo"
    assert error(post(client, "/auth/definir_clave", {"token": token, "clave": "otra clave larga"}), 410)

    lista = {u["correo"]: u for u in datos(post(client, "/usuario/list", token=admin))}
    assert lista["laura@lasalud.demo"]["estado"] == "activo" and lista["laura@lasalud.demo"]["cargo"] == "Cajera"
    assert lista["laura@lasalud.demo"]["ve_costos"] is False and lista["contador@demo.co"]["ve_costos"] is True
    assert lista["admin@lasalud.demo"]["ultimo_acceso"]["dispositivo"] == "computador"


def test_inactivar_cierra_sus_sesiones_y_protege_al_ultimo_admin(client):
    admin = token_de(client, "admin@lasalud.demo")
    usuarios, roles, sedes = ids(client, admin)
    bodega = token_de(client, "bodega@lasalud.demo")
    bodega_id = usuarios["bodega@lasalud.demo"]["id"]
    datos(post(client, "/usuario/change_status", {"usuario_id": bodega_id, "activo": False}, token=admin))
    assert post(client, "/auth/yo", token=bodega).status_code == 401
    datos(post(client, "/usuario/change_status", {"usuario_id": bodega_id, "activo": True}, token=admin))

    admin_id = usuarios["admin@lasalud.demo"]["id"]
    assert "propio" in error(post(client, "/usuario/change_status", {"usuario_id": admin_id, "activo": False}, token=admin))
    # Quitarse el rol de administrador lo dejaría sin nadie que administre
    quitar = {"usuario_id": admin_id, "nombre": "Paula Gómez", "rol_ids": [roles["cajero"]["id"]], "sede_ids": [sedes[0]["id"]]}
    assert "administrador" in error(post(client, "/usuario/update", quitar, token=admin))


def test_desbloquear_un_usuario(client):
    admin = token_de(client, "admin@lasalud.demo")
    with admin_engine.begin() as c:
        c.execute(text("UPDATE usuario SET intentos_fallidos = 10 WHERE correo = 'regente@lasalud.demo'"))
    assert "bloqueado" in error(post(client, "/auth/ingresar", {"correo": "regente@lasalud.demo", "clave": "farmacia2026"}), 401)
    usuarios, _, _ = ids(client, admin)
    assert usuarios["regente@lasalud.demo"]["estado"] == "bloqueado"
    datos(post(client, "/usuario/desbloquear", {"usuario_id": usuarios["regente@lasalud.demo"]["id"]}, token=admin))
    assert ingresar(client, "regente@lasalud.demo")["token"]


def test_un_usuario_de_otra_empresa_no_existe(client):
    admin_a = token_de(client, "admin@lasalud.demo")
    usuarios_a, _, _ = ids(client, admin_a)
    admin_b = token_de(client, "admin@sanjorge.demo")
    r = post(client, "/usuario/desbloquear", {"usuario_id": usuarios_a["cajero@lasalud.demo"]["id"]}, token=admin_b)
    assert r.status_code == 404


def test_el_cajero_no_administra_usuarios(client):
    cajero = token_de(client, "cajero@lasalud.demo")
    r = post(client, "/usuario/list", token=cajero)
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "sin_permiso"


def test_recuperar_clave(client, correos):
    assert datos(post(client, "/auth/recuperar", {"correo": "nadie@nada.demo"})) == {}
    assert not correos
    viejo = token_de(client, "bodega@lasalud.demo")
    post(client, "/auth/recuperar", {"correo": "bodega@lasalud.demo"})
    token = enlace_en(correos[-1]["texto"])
    assert datos(post(client, "/auth/enlace", {"token": token}))["tipo"] == "recuperar"
    datos(post(client, "/auth/definir_clave", {"token": token, "clave": "nueva clave de bodega"}))
    assert post(client, "/auth/yo", token=viejo).status_code == 401  # cambiar la clave cierra las demás sesiones
    assert ingresar(client, "bodega@lasalud.demo", clave="nueva clave de bodega")["token"]
    with admin_engine.begin() as c:  # deja la clave de ejemplo como estaba
        from Utils.seguridad import hash_clave
        c.execute(text("UPDATE usuario SET hash_clave = :h WHERE correo = 'bodega@lasalud.demo'"), {"h": hash_clave("farmacia2026")})


# ---------- Roles ----------

def test_permisos_de_rol(client):
    admin = token_de(client, "admin@lasalud.demo")
    _, roles, _ = ids(client, admin)
    assert "siempre" in error(post(client, "/rol/update_permisos", {"rol_id": roles["administrador"]["id"], "permisos": {"caja.vender": "directo"}}, token=admin))
    malo = {"rol_id": roles["cajero"]["id"], "permisos": {"caja.vender": "con_supervisor"}}
    assert "supervisor" in error(post(client, "/rol/update_permisos", malo, token=admin))
    permisos = {**roles["cajero"]["permisos"], "caja.descuento_manual": "directo"}
    datos(post(client, "/rol/update_permisos", {"rol_id": roles["cajero"]["id"], "permisos": permisos}, token=admin))
    assert ingresar(client, "cajero@lasalud.demo")["usuario"]["permisos"]["caja.descuento_manual"] == "directo"
    permisos["caja.descuento_manual"] = "con_supervisor"
    datos(post(client, "/rol/update_permisos", {"rol_id": roles["cajero"]["id"], "permisos": permisos}, token=admin))


# ---------- Supervisor ----------

def autorizar(client, token, **extra):
    cuerpo = {"permiso": "caja.anular_venta", "motivo": "Cliente se arrepintió", "correo": "regente@lasalud.demo",
              "clave": "farmacia2026", **extra}
    return post(client, "/autorizacion/crear", cuerpo, token=token)


def contexto_de(token):
    from Utils.seguridad import validar_acceso
    from Utils.contexto import cargar_contexto
    return cargar_contexto(validar_acceso(token))


def test_autorizacion_del_supervisor(client):
    cajero = token_de(client, "cajero@lasalud.demo")
    # Nadie se autoriza a sí mismo; credenciales malas no dicen cuál falló
    assert "sí mismo" in error(autorizar(client, cajero, correo="cajero@lasalud.demo"), 403)
    assert "revisa" in error(autorizar(client, cajero, clave="mala-clave-12"), 403)
    # El regente no necesita autorización: tiene el permiso directo
    regente = token_de(client, "regente@lasalud.demo")
    assert "No necesitas" in error(autorizar(client, regente, correo="admin@lasalud.demo"))

    entidad = "01a2250e-0000-7000-8000-000000000001"
    token_aut = datos(autorizar(client, cajero, entidad="venta", entidad_id=entidad))["autorizacion"]
    ctx = contexto_de(cajero)
    db = SessionLocal()
    try:
        fijar_empresa(db, ctx["empresa_id"], ctx["usuario_id"])
        # Sin autorización, o para otra acción u otra entidad, no sirve
        for permiso, ent, aut in [("caja.anular_venta", entidad, None), ("caja.devolucion", entidad, token_aut),
                                  ("caja.anular_venta", "01a2250e-0000-7000-8000-000000000002", token_aut)]:
            try:
                consumir(db, {**ctx, "autorizacion": aut}, permiso, "venta", ent)
                raise AssertionError("debió exigir supervisor")
            except Exception as e:
                assert getattr(e, "detail", {}).get("codigo") == "REQUIERE_SUPERVISOR"
            db.rollback()
        assert consumir(db, {**ctx, "autorizacion": token_aut}, "caja.anular_venta", "venta", entidad)
        db.commit()
        try:  # una segunda vez, no
            consumir(db, {**ctx, "autorizacion": token_aut}, "caja.anular_venta", "venta", entidad)
            raise AssertionError("se usó dos veces")
        except Exception as e:
            assert getattr(e, "detail", {}).get("codigo") == "REQUIERE_SUPERVISOR"
        db.rollback()
        # Vencida (más de 2 minutos)
        otra = datos(autorizar(client, cajero))["autorizacion"]
        with admin_engine.begin() as c:
            c.execute(text("UPDATE autorizacion_supervisor SET vence_en = :v WHERE id = :i"),
                      {"v": now() - timedelta(seconds=1), "i": otra.split(".")[0]})
        try:
            consumir(db, {**ctx, "autorizacion": otra}, "caja.anular_venta")
            raise AssertionError("sirvió vencida")
        except Exception as e:
            assert getattr(e, "detail", {}).get("codigo") == "REQUIERE_SUPERVISOR"
    finally:
        db.rollback()
        db.close()
    admin = token_de(client, "admin@lasalud.demo")
    acciones = [a["accion"] for a in datos(post(client, "/auditoria/list", {"accion": "plataforma.autorizacion"}, token=admin))["registros"]]
    assert "plataforma.autorizacion.crear" in acciones and "plataforma.autorizacion.fallida" in acciones


# ---------- Terminales ----------

def test_terminal_emparejar_verificar_y_revocar(client):
    admin = token_de(client, "admin@lasalud.demo")
    sedes = datos(post(client, "/sede/list", token=admin))
    creada = datos(post(client, "/terminal/create", {"nombre": "Caja 1 · computador", "tipo": "pc",
                                                     "caja_id": sedes[0]["cajas"][0]["id"]}, token=admin))
    assert len(creada["codigo"]) == 8
    assert "venció" in error(post(client, "/terminal/emparejar", {"codigo": "ZZZZZZZZ"}, token=admin))
    emparejada = datos(post(client, "/terminal/emparejar", {"codigo": creada["codigo"].lower()}, token=admin))
    assert "venció" in error(post(client, "/terminal/emparejar", {"codigo": creada["codigo"]}, token=admin))  # un solo uso

    cajero = token_de(client, "cajero@lasalud.demo")
    assert contexto_de(cajero)["terminal_verificada"] is False
    malo = post(client, "/terminal/verificar", {"terminal_id": emparejada["terminal_id"], "token": "x" * 43}, token=cajero)
    assert malo.status_code == 403
    datos(post(client, "/terminal/verificar", {"terminal_id": emparejada["terminal_id"], "token": emparejada["token"]}, token=cajero))
    assert contexto_de(cajero)["terminal"]["nombre"] == "Caja 1 · computador"

    datos(post(client, "/terminal/revocar", {"terminal_id": emparejada["terminal_id"], "motivo": "Equipo robado"}, token=admin))
    assert post(client, "/auth/yo", token=cajero).status_code == 401
    cajero = token_de(client, "cajero@lasalud.demo")
    assert post(client, "/terminal/verificar", {"terminal_id": emparejada["terminal_id"], "token": emparejada["token"]},
                token=cajero).status_code == 403
    # El administrador emparejó desde ese mismo equipo: su sesión también se cerró al revocarlo
    assert post(client, "/terminal/list", token=admin).status_code == 401
    admin = token_de(client, "admin@lasalud.demo")
    estado = {t["id"]: t["estado"] for t in datos(post(client, "/terminal/list", token=admin))}
    assert estado[emparejada["terminal_id"]] == "revocada"


# ---------- Auditoría, sesiones y parámetros ----------

def test_auditoria_paginada_y_sin_datos_de_otra_empresa(client):
    admin = token_de(client, "admin@lasalud.demo")
    pagina = datos(post(client, "/auditoria/list", token=admin))
    assert len(pagina["registros"]) == 50 and pagina["siguiente"]
    siguiente = datos(post(client, "/auditoria/list", {"despues_de": pagina["siguiente"]}, token=admin))
    assert not {r["id"] for r in pagina["registros"]} & {r["id"] for r in siguiente["registros"]}
    ingresos = datos(post(client, "/auditoria/list", {"accion": "plataforma.sesion.ingresar"}, token=admin))["registros"]
    assert ingresos and all(r["accion"] == "plataforma.sesion.ingresar" for r in ingresos)
    nombres = {r["usuario"] for r in ingresos}
    assert "Marta Díaz" not in nombres  # la administradora de San Jorge


def test_cierre_remoto_de_sesion(client):
    admin = token_de(client, "admin@lasalud.demo")
    regente = token_de(client, "regente@lasalud.demo")
    sesiones = datos(post(client, "/sesion/list", token=admin))
    propia = [s for s in sesiones if s["actual"]]
    assert len(propia) == 1
    # La lista va de la más reciente a la más antigua: la primera de Laura es la que acaba de abrir
    sesion_regente = next(s for s in sesiones if s["usuario"] == "Laura Ríos")
    assert post(client, "/auth/yo", token=regente).status_code == 200
    datos(post(client, "/sesion/cerrar", {"sesion_id": sesion_regente["id"], "motivo": "Se fue sin salir"}, token=admin))
    assert post(client, "/auth/yo", token=regente).status_code == 401
    assert sesion_regente["id"] not in {s["id"] for s in datos(post(client, "/sesion/list", token=admin))}


def test_parametros_con_vigencia(client):
    admin = token_de(client, "admin@lasalud.demo")
    actual = {p["clave"]: p for p in datos(post(client, "/empresa/get", token=admin))["parametros"]}
    assert actual["semaforo_vencimiento"]["valor"] == {"rojo_dias": 30, "ambar_dias": 90}
    assert "ámbar" in error(post(client, "/empresa/guardar_parametro", {"clave": "semaforo_vencimiento",
                                                                        "valor": {"rojo_dias": 60, "ambar_dias": 45}}, token=admin))
    assert "administrador" in error(post(client, "/empresa/guardar_parametro", {"clave": "2fa_obligatorio_roles", "valor": ["regente"]}, token=admin))
    assert "pasado" in error(post(client, "/empresa/guardar_parametro", {"clave": "alerta_vencimiento_dias", "valor": {"valor": 60},
                                                                         "vigente_desde": "2020-01-01"}, token=admin))
    datos(post(client, "/empresa/guardar_parametro", {"clave": "semaforo_vencimiento", "valor": {"rojo_dias": 45, "ambar_dias": 120}}, token=admin))
    datos(post(client, "/empresa/guardar_parametro", {"clave": "alerta_vencimiento_dias", "valor": {"valor": 60},
                                                      "vigente_desde": "2099-01-01"}, token=admin))
    nuevo = {p["clave"]: p for p in datos(post(client, "/empresa/get", token=admin))["parametros"]}
    assert nuevo["semaforo_vencimiento"]["valor"] == {"rojo_dias": 45, "ambar_dias": 120}
    assert nuevo["alerta_vencimiento_dias"]["valor"] == {"valor": 90}  # el programado aún no aplica
    assert nuevo["alerta_vencimiento_dias"]["programado"]["valor"] == {"valor": 60}
    # El historial completo queda: nada se sobrescribió
    db = SessionLocal()
    try:
        fijar_empresa(db, empresa_de("admin@lasalud.demo")[0])
        assert db.execute(text("SELECT count(*) FROM parametro WHERE clave = 'semaforo_vencimiento' AND empresa_id IS NOT NULL")).scalar() == 2
    finally:
        db.close()


def test_sedes_y_cajas(client):
    admin = token_de(client, "admin@lasalud.demo")
    sede = datos(post(client, "/sede/save", {"nombre": "Sede Norte", "municipio": "Bogotá"}, token=admin))
    sedes = {s["nombre"]: s for s in datos(post(client, "/sede/list", token=admin))}
    assert [c["nombre"] for c in sedes["Sede Norte"]["cajas"]] == ["Caja 1"]
    assert "Ya existe" in error(post(client, "/sede/save_caja", {"sede_id": sede["id"], "nombre": "Caja 1"}, token=admin))
    datos(post(client, "/sede/save_caja", {"sede_id": sede["id"], "nombre": "Caja 2", "base_defecto": 200000}, token=admin))
    datos(post(client, "/sede/change_status", {"sede_id": sede["id"], "activo": False}, token=admin))
    assert "Sede Norte" not in {s["nombre"] for s in datos(post(client, "/sede/list", token=admin))}


# ---------- Visibilidad ----------

def test_sin_ver_costos_no_llegan_los_costos():
    respuesta = {"productos": [{"nombre": "Ibuprofeno", "precio": 12500, "costo": 8900, "margen": 29}], "utilidad": 100}
    cajero = {"permisos": {"caja.vender": "directo"}}
    contador = {"permisos": {"ver.costos": "directo", "ver.utilidad": "directo"}}
    assert filtrar(cajero, respuesta) == {"productos": [{"nombre": "Ibuprofeno", "precio": 12500}]}
    assert filtrar(contador, respuesta) == respuesta
