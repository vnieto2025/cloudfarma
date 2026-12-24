""" Fase 4, bloque 1 (F4-01): controlados — dispensaciones, médicos prescriptores y grupos de libro (11-10, RN-CTR-01..04) """
import uuid
from datetime import timedelta
from sqlalchemy import text
from conftest import post
from Config.db import admin_engine
from Class.Controlado import enmascarar
from test_caja import caja, datos, error, codigo, post_idem, venta  # noqa: F401 (fixture compartida)
from test_caja_formulas import rx, formula, pago, foto_png, HOY  # noqa: F401 (fixture compartida)


def vender_controlado(c, cantidad=10, **extra):
    foto = datos(post(c["client"], "/formula/subir_foto", {"archivo": foto_png()}, token=c["cajero"]))["token"]
    lineas = [{"presentacion_id": c["clona_tab"], "cantidad": cantidad}]
    f = formula([{"linea": 1, "formulada": 30, "recetario": "RO-5521"}], foto=foto, **extra)
    cot = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
    r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, cot["total"]), formulas=[f]), c["cajero"]))
    return r, f


def lista(c, token=None, **filtros):
    return datos(post(c["client"], "/controlado/list", filtros, token=token or c["regente"]))


def test_enmascarar():
    assert enmascarar("52381904", 4) == "****1904"
    assert enmascarar("RM 12215", 3) == "****215"
    assert enmascarar("123", 4) == "****" and enmascarar(None, 4) == ""


def test_dispensacion_aparece_con_lote_medico_y_paciente_enmascarado(rx):
    c = rx
    r, f = vender_controlado(c, 10)
    filas = lista(c, producto_id=c["clona"]["id"])["dispensaciones"]
    fila = next(x for x in filas if x["venta_id"] == r["venta_id"])
    assert fila["unidades"] == 10 and fila["formuladas"] == 30 and fila["parcial"] is True
    assert fila["lotes"] == ["RX-0"] and fila["con_foto"] is True and fila["numero"] == "0412-88"
    assert fila["paciente"] == "CC ****1904" and "María" not in str(fila) and "paciente_nombre" not in fila
    assert fila["medico"] == "Jorge Andrés Gómez" and fila["medico_registro"] == "****" + f["medico"]["registro_profesional"][-3:]
    assert fila["dispenso"]
    # La Amoxicilina es «con fórmula», no controlada: no está en el libro de controlados
    assert all(x["producto_id"] != c["amoxi"]["id"] for x in lista(c)["dispensaciones"])

    # El cajero no tiene el módulo
    assert post(c["client"], "/controlado/list", {}, token=c["cajero"]).status_code == 403
    assert post(c["client"], "/controlado/resumen", {}, token=c["cajero"]).status_code == 403


def test_busqueda_por_documento_lote_medico_y_formula(rx):
    c = rx
    r, f = vender_controlado(c, 5, paciente={"tipo_documento": "CC", "documento": "1.020.334.556", "nombre": "Pedro Pérez"})
    # El documento no se guarda en claro: se encuentra por su huella, con o sin puntos
    por_documento = lista(c, q="1020334556")["dispensaciones"]
    assert [x["venta_id"] for x in por_documento] == [r["venta_id"]]
    assert por_documento[0]["paciente"] == "CC ****4556"
    assert [x["venta_id"] for x in lista(c, q="1.020.334.556")["dispensaciones"]] == [r["venta_id"]]
    assert r["venta_id"] in [x["venta_id"] for x in lista(c, q="rx-0")["dispensaciones"]]
    assert r["venta_id"] in [x["venta_id"] for x in lista(c, q="Jorge Andrés")["dispensaciones"]]
    assert r["venta_id"] in [x["venta_id"] for x in lista(c, q=f["medico"]["registro_profesional"])["dispensaciones"]]
    assert not lista(c, q="Nadie Existe")["dispensaciones"]
    # Fuera del periodo no aparece
    assert not lista(c, producto_id=c["clona"]["id"], desde=str(HOY - timedelta(days=60)), hasta=str(HOY - timedelta(days=40)))["dispensaciones"]


def test_indicadores_y_controlados_fuera_de_control_especial(rx):
    c = rx
    vender_controlado(c, 2)
    resumen = datos(post(c["client"], "/controlado/resumen", {}, token=c["regente"]))
    assert resumen["productos_controlados"] >= 1 and resumen["dispensaciones_mes"] >= 1
    assert resumen["formulas_con_foto_pct"] == 100 and resumen["medicos"] >= 1 and resumen["ve_datos_sensibles"] is True
    assert resumen["grupos"][0]["clave"] == "controlados"
    # Un producto que estaba en un estante común y luego se marca como controlado aparece para moverlo (RN-CTR-02)
    with admin_engine.begin() as con:
        con.execute(text("UPDATE producto SET tipo_venta = 'controlado' WHERE id = :p"), {"p": c["amoxi"]["id"]})
    try:
        resumen = datos(post(c["client"], "/controlado/resumen", {}, token=c["regente"]))
        fuera = {x["producto_id"]: x["unidades"] for x in resumen["fuera_de_control"]}
        assert fuera.get(c["amoxi"]["id"], 0) > 0 and c["clona"]["id"] not in fuera
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE producto SET tipo_venta = 'formula' WHERE id = :p"), {"p": c["amoxi"]["id"]})


def test_no_se_ubica_un_controlado_en_un_estante_comun(rx):
    c = rx
    ubicaciones = datos(post(c["client"], "/ubicacion/list", token=c["regente"]))["ubicaciones"]
    comun = next(u for u in ubicaciones if u["codigo"].endswith("-GEN"))
    carga = {"lineas": [{"producto_id": c["clona"]["id"], "ubicacion_id": comun["id"], "lote": "RX-MAL", "vence_en": str(HOY + timedelta(days=200)),
                         "cantidad": 10, "costo": 100}]}
    assert "control especial" in error(post_idem(c["client"], "/inventario/carga_inicial", carga, c["regente"]))


def test_directorio_de_medicos_y_medico_inactivo(rx):
    c = rx
    registro = f"rm-{uuid.uuid4().hex[:6]}"
    medico = datos(post(c["client"], "/controlado/guardar_medico", {"nombre": "Lucía Pardo", "registro_profesional": registro,
                                                                     "especialidad": "Psiquiatría"}, token=c["regente"]))
    assert medico["registro_profesional"] == registro.upper() and medico["activo"] is True
    # El registro no se repite (sin importar mayúsculas)
    r = post(c["client"], "/controlado/guardar_medico", {"nombre": "Otra", "registro_profesional": registro}, token=c["regente"])
    assert r.status_code == 409 and codigo(r) == "medico_repetido"
    # El cajero no administra el directorio
    assert post(c["client"], "/controlado/guardar_medico", {"nombre": "X Y Z", "registro_profesional": "RM-1"}, token=c["cajero"]).status_code == 403

    # Una venta con este médico y luego se inactiva
    foto = datos(post(c["client"], "/formula/subir_foto", {"archivo": foto_png()}, token=c["cajero"]))["token"]
    lineas = [{"presentacion_id": c["clona_tab"], "cantidad": 3}]
    f = formula([{"linea": 1, "formulada": 3, "recetario": "RO-1"}], foto=foto)
    f.pop("medico")
    f["medico_id"] = medico["id"]
    cot = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
    r1 = datos(post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, cot["total"]), formulas=[f]), c["cajero"]))
    inactivo = datos(post(c["client"], "/controlado/guardar_medico", {"medico_id": medico["id"], "nombre": "Lucía Pardo",
                                                                       "registro_profesional": registro, "activo": False}, token=c["regente"]))
    assert inactivo["activo"] is False
    # Ya no aparece en la caja ni respalda fórmulas nuevas
    assert all(m["id"] != medico["id"] for m in datos(post(c["client"], "/medico/buscar", {"texto": "Lucía Pardo"}, token=c["cajero"])))
    foto = datos(post(c["client"], "/formula/subir_foto", {"archivo": foto_png()}, token=c["cajero"]))["token"]
    f["foto"] = foto
    r = post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, cot["total"]), formulas=[f]), c["cajero"])
    assert r.status_code == 409 and codigo(r) == "medico_inactivo"
    # Pero sigue en las dispensaciones viejas y en la lista de inactivos, con su fórmula contada
    assert r1["venta_id"] in [x["venta_id"] for x in lista(c, medico_id=medico["id"])["dispensaciones"]]
    inactivos = datos(post(c["client"], "/controlado/medicos", {"estado": "inactivos"}, token=c["regente"]))
    assert any(m["id"] == medico["id"] and m["formulas"] == 1 for m in inactivos)
    assert all(m["id"] != medico["id"] for m in datos(post(c["client"], "/controlado/medicos", {}, token=c["regente"])))
    with admin_engine.begin() as con:
        acciones = [x[0] for x in con.execute(text("SELECT accion FROM auditoria WHERE entidad_id = :m ORDER BY creado_en"), {"m": medico["id"]})]
    assert acciones == ["controlados.medico.crear", "controlados.medico.editar"]


def test_grupo_de_libro_por_producto(rx):
    """ RN-CTR-03: el libro se activa para cualquier grupo (por ejemplo, antibióticos) """
    c = rx
    grupo = f"Antibióticos {uuid.uuid4().hex[:4]}"
    with admin_engine.begin() as con:
        con.execute(text("UPDATE producto SET libro_grupo = :g WHERE id = :p"), {"g": grupo, "p": c["amoxi"]["id"]})
    try:
        lineas = [{"presentacion_id": c["amoxi_caja"], "cantidad": 1}]
        f = formula([{"linea": 1, "formulada": 50}])
        cot = datos(post(c["client"], "/venta/cotizar", {"lineas": lineas}, token=c["cajero"]))
        r = datos(post_idem(c["client"], "/venta/finalizar", venta(c, lineas, pago(c, cot["total"]), formulas=[f]), c["cajero"]))
        grupos = datos(post(c["client"], "/controlado/grupos", {}, token=c["regente"]))
        assert any(g["clave"] == grupo and g["productos"] == 1 for g in grupos)
        filas = lista(c, grupo=grupo)["dispensaciones"]
        assert [x["venta_id"] for x in filas] == [r["venta_id"]] and filas[0]["con_foto"] is False
        assert grupo in datos(post(c["client"], "/catalogo/opciones", token=c["regente"]))["libros"]
    finally:
        with admin_engine.begin() as con:
            con.execute(text("UPDATE producto SET libro_grupo = NULL WHERE id = :p"), {"p": c["amoxi"]["id"]})


def test_exportar_enmascarado_y_completo_con_motivo(rx):
    c = rx
    vender_controlado(c, 1)
    filtros = {"producto_id": c["clona"]["id"]}
    xlsx = post(c["client"], "/controlado/exportar", filtros, token=c["regente"])
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    pdf = post(c["client"], "/controlado/exportar", {**filtros, "formato": "pdf"}, token=c["regente"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert b"52381904" not in pdf.content
    # Los datos completos piden motivo y quedan como consulta sensible
    assert "para qué" in error(post(c["client"], "/controlado/exportar", {**filtros, "completo": True}, token=c["regente"]))
    completo = post(c["client"], "/controlado/exportar", {**filtros, "completo": True, "motivo": "Visita de la secretaría de salud"},
                    token=c["regente"])
    assert completo.status_code == 200
    with admin_engine.begin() as con:
        filas = con.execute(text("SELECT sensible, motivo, despues->>'completo' FROM auditoria WHERE accion = 'controlados.exportar' "
                                 "ORDER BY creado_en DESC LIMIT 2")).all()
    assert tuple(filas[0]) == (True, "Visita de la secretaría de salud", "true") and filas[1][0] is False
    assert post(c["client"], "/controlado/exportar", filtros, token=c["cajero"]).status_code == 403
