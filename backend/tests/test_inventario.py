""" Pruebas obligatorias del inventario (F1-04 §12) sobre el servicio único """
import random
import threading
from datetime import timedelta
import pytest
from hypothesis import given, settings, strategies as st, HealthCheck
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from Config.db import SessionLocal
from Utils.contexto import fijar_empresa
from Utils.inventario import ServicioInventario, formato
from Utils.tools import nuevo_id, fecha_local, CustomException
from Utils.catalogo import PLANTILLAS
from Class.Producto import Producto
from Models.ubicacion_model import UbicacionModel
from Models.existencia_model import ExistenciaModel
from conftest import empresa_de

EMPRESA = empresa_de("admin@lasalud.demo")[0]
HOY = fecha_local()


def sesion():
    db = SessionLocal()
    fijar_empresa(db, EMPRESA)
    return db


def contexto(db):
    usuario = db.execute(text("SELECT id FROM usuario WHERE correo = 'admin@lasalud.demo'")).scalar()
    return {"empresa_id": EMPRESA, "usuario_id": usuario, "permisos": PLANTILLAS["administrador"]["permisos"]}


def sede(db):
    return db.execute(text("SELECT id FROM sede WHERE nombre = 'Sede Centro'")).scalar()


def ubicacion(db, nombre, condicion="ambiente", prioridad=100, vendible=True):
    u = UbicacionModel({"id": nuevo_id(), "empresa_id": EMPRESA, "sede_id": sede(db), "nombre": nombre, "codigo": f"T-{nuevo_id().hex[-10:]}",
                        "condicion": condicion, "vendible": vendible, "prioridad_venta": prioridad})
    db.add(u)
    db.flush()
    return u


def producto(db, nombre, fraccionable=True, **extra):
    ctx = contexto(db)
    presentaciones = ([{"nombre": "Caja x50", "factor": 50, "precio": 12500, "cerrada": True}, {"nombre": "Blíster x10", "factor": 10, "precio": 2800},
                       {"nombre": "Unidad", "factor": 1, "precio": 300}] if fraccionable else [{"nombre": "Caja x10", "factor": 10, "precio": 6900}])
    return Producto(db, ctx).save({"nombre": f"{nombre} {nuevo_id().hex[-8:]}", "fraccionable": fraccionable, "unidad_minima": "tableta",
                                   "presentaciones": presentaciones, **extra}, commit=False)


def documento():
    return nuevo_id()


@pytest.fixture
def db():
    d = sesion()
    yield d
    d.rollback()
    d.close()


def existencia(db, lote, ubic):
    return db.query(ExistenciaModel).filter(ExistenciaModel.lote_id == lote.id, ExistenciaModel.ubicacion_id == ubic.id).one()


# ---------- §5.5 Ejemplos (prueba obligatoria) ----------

def test_ejemplos_de_cajas_abiertas(db):
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Ibuprofeno 400 mg")
    vitrina, bodega = ubicacion(db, "Vitrina A-2", prioridad=10), ubicacion(db, "Bodega", prioridad=50)
    ib402 = s.lote(p, "IB402", HOY + timedelta(days=200))
    ib517 = s.lote(p, "IB517", HOY + timedelta(days=400))
    s.registrar_entrada(p, ib402, vitrina, 404, "carga_inicial", "ajuste", documento(), costo_milesimas=180000)
    s.registrar_entrada(p, ib517, bodega, 500, "carga_inicial", "ajuste", documento(), costo_milesimas=180000)
    assert (existencia(db, ib402, vitrina).unidades, existencia(db, ib402, vitrina).unidades_caja_abierta) == (404, 4)

    def vender(unidades, por_caja=False):
        asignaciones = s.asignar_salida(p, sede(db), unidades, por_caja=por_caja)
        s.registrar_salida(p, asignaciones, "venta", "venta", documento())
        return {(a[1].numero, a[2].nombre): a[3] for a in asignaciones}

    # Vender 3 unidades: de la caja abierta de IB402
    assert vender(3) == {("IB402", "Vitrina A-2"): 3}
    assert (existencia(db, ib402, vitrina).unidades, existencia(db, ib402, vitrina).unidades_caja_abierta) == (401, 1)
    assert formato(401, 50) == "8 cajas + 1 u"
    # 1 blíster (10 u): 1 de la caja abierta y abre otra de IB402 → 391 (7 cajas + 41 u)
    assert vender(10) == {("IB402", "Vitrina A-2"): 10}
    assert (existencia(db, ib402, vitrina).unidades, existencia(db, ib402, vitrina).unidades_caja_abierta) == (391, 41)
    # 2 cajas: cerradas de IB402 → 291 (5 cajas + 41 u)
    assert vender(100, por_caja=True) == {("IB402", "Vitrina A-2"): 100}
    assert (existencia(db, ib402, vitrina).unidades, existencia(db, ib402, vitrina).unidades_caja_abierta) == (291, 41)
    # 6 cajas: 5 de IB402 y 1 de IB517; IB402 queda 41 u (0 cajas + 41 u)
    assert vender(300, por_caja=True) == {("IB402", "Vitrina A-2"): 250, ("IB517", "Bodega"): 50}
    assert existencia(db, ib402, vitrina).unidades == 41 and existencia(db, ib517, bodega).unidades == 450
    # 1 caja con IB402 sin cajas cerradas: sale de IB517 aunque IB402 vence antes
    assert vender(50, por_caja=True) == {("IB517", "Bodega"): 50}
    # No se completan cajas con sueltas: pedir 10 cajas con 8 cerradas + 41 sueltas
    with pytest.raises(CustomException, match="8 cajas cerradas \\+ 41 u"):
        s.asignar_salida(p, sede(db), 500, por_caja=True)


# ---------- FEFO, vencidos y cuarentena ----------

def test_fefo_y_prioridad_de_ubicacion(db):
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Loratadina", fraccionable=False)
    exhibicion, bodega = ubicacion(db, "Exhibición", prioridad=10), ubicacion(db, "Bodega", prioridad=50)
    pronto, tarde = s.lote(p, "L1", HOY + timedelta(days=60)), s.lote(p, "L2", HOY + timedelta(days=300))
    s.registrar_entrada(p, tarde, exhibicion, 10, "carga_inicial", "ajuste", documento())
    s.registrar_entrada(p, pronto, bodega, 10, "carga_inicial", "ajuste", documento())
    s.registrar_entrada(p, pronto, exhibicion, 10, "carga_inicial", "ajuste", documento())
    orden = [(a[1].numero, a[2].nombre, a[3]) for a in s.asignar_salida(p, sede(db), 25)]
    # Vence primero L1; a igual vencimiento, exhibición antes que bodega
    assert orden == [("L1", "Exhibición", 10), ("L1", "Bodega", 10), ("L2", "Exhibición", 5)]
    # Con lote preferido, se respeta el que eligió la persona
    assert s.asignar_salida(p, sede(db), 5, lote_preferido=tarde.id)[0][1].numero == "L2"


def test_lote_vencido_y_cuarentena_no_se_asignan(db):
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Suero oral", fraccionable=False)
    vitrina = ubicacion(db, "Vitrina")
    cuarentena = ubicacion(db, "Cuarentena T", condicion="cuarentena", vendible=False)
    vencido = s.lote(p, "V1", HOY - timedelta(days=2))
    vigente = s.lote(p, "V2", HOY + timedelta(days=100))
    s.registrar_entrada(p, vencido, vitrina, 10, "carga_inicial", "ajuste", documento())
    s.registrar_entrada(p, vigente, cuarentena, 10, "carga_inicial", "ajuste", documento())
    with pytest.raises(CustomException, match="No hay suficiente"):
        s.asignar_salida(p, sede(db), 1)


def test_ubicacion_incompatible(db):
    s = ServicioInventario(db, contexto(db))
    nevera = ubicacion(db, "Nevera", condicion="refrigerado")
    ambiente = ubicacion(db, "Vitrina")
    p = producto(db, "Insulina", fraccionable=False, refrigerado=True, temp_min=2, temp_max=8)
    lote = s.lote(p, "IG1", HOY + timedelta(days=100))
    with pytest.raises(CustomException, match="refrigerado: solo puede ir a una ubicación refrigerada"):
        s.registrar_entrada(p, lote, ambiente, 4, "carga_inicial", "ajuste", documento())
    s.registrar_entrada(p, lote, nevera, 4, "carga_inicial", "ajuste", documento())
    controlado = producto(db, "Clonazepam", fraccionable=False, tipo_venta="controlado", forma_farmaceutica="tableta",
                          registro_invima="INVIMA X", principios=[{"nombre": "Clonazepam", "valor": 2, "unidad": "mg"}])
    with pytest.raises(CustomException, match="control especial"):
        s.registrar_entrada(controlado, s.lote(controlado, "C1", HOY + timedelta(days=100)), ambiente, 4, "carga_inicial", "ajuste", documento())
    # Una ubicación con hijas no guarda existencias: hay que elegir la hoja
    hija = ubicacion(db, "Vitrina · nivel 1")
    hija.padre_id = ambiente.id
    db.flush()
    sin_lote = producto(db, "Gasa", fraccionable=False, maneja_lote=False)
    with pytest.raises(CustomException, match="ubicaciones adentro"):
        s.registrar_entrada(sin_lote, s.lote(sin_lote), ambiente, 1, "carga_inicial", "ajuste", documento())


# ---------- Costo promedio ----------

def test_costo_promedio_ponderado(db):
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Naproxeno", fraccionable=False)
    vitrina = ubicacion(db, "Vitrina")
    lote = s.lote(p, "N1", HOY + timedelta(days=100))
    s.registrar_entrada(p, lote, vitrina, 100, "compra", "compra", documento(), costo_milesimas=1000)
    s.registrar_entrada(p, lote, vitrina, 100, "compra", "compra", documento(), costo_milesimas=2000)
    assert s.costo(p.id, sede(db)) == 1500
    salida = s.registrar_salida(p, s.asignar_salida(p, sede(db), 10), "venta", "venta", documento())
    assert salida[0].costo_unitario_milesimas == 1500
    # Un ajuste positivo sin costo entra al costo vigente y no lo mueve
    s.registrar_entrada(p, lote, vitrina, 10, "ajuste_positivo", "ajuste", documento(), motivo="encontrado")
    assert s.costo(p.id, sede(db)) == 1500


# ---------- Inmutabilidad ----------

def test_movimientos_y_ajustes_no_se_modifican(db):
    from Models.ajuste_model import AjusteModel
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Inmutable", fraccionable=False)
    vitrina = ubicacion(db, "Vitrina I")
    ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": EMPRESA, "sede_id": sede(db), "tipo": "carga_inicial", "motivo_codigo": "carga_inicial",
                          "usuario_id": contexto(db)["usuario_id"]})
    db.add(ajuste)
    db.flush()
    s.registrar_entrada(p, s.lote(p, "I1", HOY + timedelta(days=90)), vitrina, 5, "carga_inicial", "ajuste", ajuste.id)
    for sql in ("UPDATE movimiento_inventario SET unidades = 1 WHERE documento_id = :d", "DELETE FROM movimiento_inventario WHERE documento_id = :d",
                "UPDATE ajuste SET observacion = 'x' WHERE id = :d", "DELETE FROM ajuste WHERE id = :d",
                "DELETE FROM ubicacion WHERE id = :u", "DELETE FROM lote WHERE producto_id = :p"):
        punto = db.begin_nested()
        with pytest.raises(DBAPIError):
            db.execute(text(sql), {"d": ajuste.id, "u": vitrina.id, "p": p.id})
        punto.rollback()


# ---------- Concurrencia (§7) ----------

def test_veinte_ventas_simultaneas_sobre_diez_unidades():
    db = sesion()
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Concurrencia", fraccionable=False)
    vitrina = ubicacion(db, "Vitrina C")
    lote = s.lote(p, "CC1", HOY + timedelta(days=100))
    s.registrar_entrada(p, lote, vitrina, 10, "carga_inicial", "ajuste", documento())
    db.commit()
    producto_id, sede_id = p.id, sede(db)
    db.close()

    # Pool propio: el de la aplicación admite 15 conexiones y aquí hay 20 cajas a la vez
    import sqlalchemy
    from sqlalchemy.orm import sessionmaker
    from Config.db import engine
    pool = sqlalchemy.create_engine(engine.url, pool_size=25, max_overflow=0, connect_args={"options": "-c timezone=UTC"})
    Sesiones = sessionmaker(bind=pool)
    resultados = []
    barrera = threading.Barrier(20, timeout=30)

    def vender():
        d = Sesiones()
        fijar_empresa(d, EMPRESA)
        try:
            servicio = ServicioInventario(d, contexto(d))
            pr = servicio.producto(producto_id)
            barrera.wait()
            servicio.registrar_salida(pr, servicio.asignar_salida(pr, sede_id, 1), "venta", "venta", documento())
            d.commit()
            resultados.append("ok")
        except CustomException as error:
            d.rollback()
            resultados.append(error.codigo)
        finally:
            d.close()

    hilos = [threading.Thread(target=vender) for _ in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    pool.dispose()
    assert resultados.count("ok") == 10 and len(resultados) == 20
    d = sesion()
    try:
        assert d.execute(text("SELECT unidades FROM existencia WHERE producto_id = :p"), {"p": producto_id}).scalar() == 0
    finally:
        d.close()


# ---------- Propiedades: invariante de caja abierta y consistencia ----------

def revisar_consistencia(db, producto_id, f=None):
    filas = db.execute(text("""
        SELECT e.unidades, e.unidades_caja_abierta, coalesce(sum(m.unidades), 0), coalesce(sum(m.delta_caja_abierta), 0)
        FROM existencia e LEFT JOIN movimiento_inventario m ON m.lote_id = e.lote_id AND m.ubicacion_id = e.ubicacion_id
        WHERE e.producto_id = :p GROUP BY e.lote_id, e.ubicacion_id, e.unidades, e.unidades_caja_abierta"""), {"p": producto_id}).all()
    for unidades, abierta, suma, suma_abierta in filas:
        assert unidades == suma and abierta == suma_abierta
        if f:
            assert 0 <= abierta < f and (unidades - abierta) % f == 0


operacion = st.one_of(
    st.tuples(st.just("entrada"), st.integers(0, 2), st.integers(1, 3), st.integers(0, 49)),
    st.tuples(st.just("sueltas"), st.integers(1, 120)),
    st.tuples(st.just("cajas"), st.integers(1, 3)),
)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.lists(operacion, min_size=1, max_size=15))
def test_invariante_de_caja_abierta(operaciones):
    db = sesion()
    try:
        s = ServicioInventario(db, contexto(db))
        p = producto(db, "Propiedad")
        ubicaciones = [ubicacion(db, f"U{i}", prioridad=10 * i) for i in range(2)]
        lotes = [s.lote(p, f"P{i}", HOY + timedelta(days=30 * (i + 1))) for i in range(3)]
        for op in operaciones:
            try:
                if op[0] == "entrada":
                    s.registrar_entrada(p, lotes[op[1]], ubicaciones[op[1] % 2], op[2] * 50 + op[3], "carga_inicial", "ajuste", documento())
                elif op[0] == "sueltas":
                    s.registrar_salida(p, s.asignar_salida(p, sede(db), op[1]), "venta", "venta", documento())
                else:
                    s.registrar_salida(p, s.asignar_salida(p, sede(db), op[1] * 50, por_caja=True), "venta", "venta", documento())
            except CustomException as error:
                assert error.codigo == 409  # solo por existencia insuficiente
            revisar_consistencia(db, p.id, 50)
            assert db.execute(text("SELECT count(*) FROM existencia WHERE producto_id = :p AND unidades < 0"), {"p": p.id}).scalar() == 0
    finally:
        db.rollback()
        db.close()


def test_mil_operaciones_aleatorias_cuadran(db):
    azar = random.Random(42)
    s = ServicioInventario(db, contexto(db))
    p = producto(db, "Aleatorio")
    ubicaciones = [ubicacion(db, f"R{i}", prioridad=10 * i) for i in range(3)]
    lotes = [s.lote(p, f"R{i}", HOY + timedelta(days=20 * (i + 1))) for i in range(4)]
    for _ in range(1000):
        tipo = azar.random()
        try:
            if tipo < 0.4:
                s.registrar_entrada(p, azar.choice(lotes), azar.choice(ubicaciones), azar.randint(1, 120), "compra", "compra", documento(),
                                    costo_milesimas=azar.randint(100, 900))
            elif tipo < 0.75:
                s.registrar_salida(p, s.asignar_salida(p, sede(db), azar.randint(1, 60)), "venta", "venta", documento())
            elif tipo < 0.9:
                s.registrar_salida(p, s.asignar_salida(p, sede(db), 50 * azar.randint(1, 2), por_caja=True), "venta", "venta", documento())
            else:
                origen, destino = azar.sample(ubicaciones, 2)
                s.trasladar(p, azar.choice(lotes), origen, destino, azar.randint(1, 30), documento())
        except CustomException:
            pass
    revisar_consistencia(db, p.id, 50)
