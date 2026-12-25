"""
Aplica las migraciones (Alembic), crea el rol de la aplicación con sus permisos y carga el catálogo fijo
(permisos y parámetros globales). Se puede ejecutar varias veces: no duplica lo que ya existe.

Uso:
    python seed.py            (esquema, rol cf_app y catálogo)
    python seed.py --demo     (además, dos droguerías de ejemplo con sus usuarios)

El usuario de DB_USER es el dueño de las tablas (cf_migraciones en producción) y necesita BYPASSRLS
para sembrar los parámetros globales: las tablas tienen FORCE ROW LEVEL SECURITY (ADR-014).
"""
import argparse
import os
from pathlib import Path
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
import Models  # noqa: F401 (registra todas las tablas)
from Config.db import admin_engine, SessionLocal
from Models.permiso_model import PermisoModel
from Models.parametro_model import ParametroModel
from Models.usuario_model import UsuarioModel
from Models.usuario_rol_model import UsuarioRolModel
from Models.usuario_sede_model import UsuarioSedeModel
from Utils.catalogo import PERMISOS, PARAMETROS_GLOBALES, PLANTILLAS
from Utils.empresa_nueva import crear_empresa
from Utils.seguridad import hash_clave
from Utils.tools import nuevo_id

DEMO_CLAVE = "farmacia2026"


def literal(valor: str):
    return "'" + str(valor).replace("'", "''") + "'"


def migrar(engine=None):
    """ Lleva la base de datos a la última versión del esquema """
    base = Path(__file__).resolve().parent
    config = AlembicConfig(str(base / "alembic.ini"))
    config.set_main_option("script_location", str(base / "migrations"))
    if engine is not None:
        with engine.begin() as conexion:
            config.attributes["connection"] = conexion
            command.upgrade(config, "head")
    else:
        command.upgrade(config, "head")


def rol_aplicacion(engine, usuario, clave):
    """ cf_app: sin superusuario ni BYPASSRLS, así RLS la limita siempre (F1-01 §2) """
    with engine.begin() as conn:
        existe = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": usuario}).first()
        accion = "ALTER" if existe else "CREATE"
        conn.execute(text(f'{accion} ROLE "{usuario}" LOGIN PASSWORD {literal(clave)} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE'))
        base = conn.execute(text("SELECT current_database()")).scalar()
        conn.execute(text(f'GRANT CONNECT ON DATABASE "{base}" TO "{usuario}"'))
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{usuario}"'))
        conn.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{usuario}"'))
        # Catálogo global: la aplicación solo lo lee
        conn.execute(text(f'REVOKE INSERT, UPDATE, DELETE ON permiso, producto_maestro FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON historial_precio, movimiento_inventario, ajuste FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON auditoria, parametro FROM "{usuario}"'))
        # Dinero, líneas de venta y bitácoras de facturación: solo inserción (además del trigger)
        conn.execute(text(f'REVOKE UPDATE, DELETE ON movimiento_caja, arqueo, venta_linea, venta_linea_lote, pago, envio_documento, '
                          f'historial_modo_facturacion, declaracion_regimen FROM "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION venta_por_token(text) TO "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON credito, cuota, abono, abono_anulacion, saldo_favor FROM "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION abono_por_token(text) TO "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON movimiento_bancario, cuenta_por_pagar, pago_proveedor, pago_proveedor_anulacion FROM "{usuario}"'))
        conn.execute(text(f'REVOKE DELETE ON cuenta_bancaria FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON gasto, gasto_anulacion, movimiento_caja_menor, cierre_anulacion FROM "{usuario}"'))
        conn.execute(text(f'REVOKE DELETE ON categoria_gasto, caja_menor FROM "{usuario}"'))
        conn.execute(text(f'REVOKE DELETE ON promocion FROM "{usuario}"'))
        conn.execute(text(f'REVOKE DELETE ON alerta FROM "{usuario}"'))
        # Consola de soporte: las personas se crean en el servidor (soporte.py); la API solo registra intentos y sesiones
        conn.execute(text(f'REVOKE INSERT, DELETE ON soporte_usuario FROM "{usuario}"'))
        conn.execute(text(f'REVOKE DELETE ON soporte_sesion, evento_error FROM "{usuario}"'))
        conn.execute(text(f'REVOKE UPDATE, DELETE ON soporte_auditoria FROM "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION soporte_empresas() TO "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION cola_facturacion_atrasada(integer) TO "{usuario}"'))
        conn.execute(text(f'REVOKE ALL ON alembic_version FROM "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION ingreso_empresas(citext) TO "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION nit_registrado(text) TO "{usuario}"'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION empresas_para_procesos() TO "{usuario}"'))


def catalogo(engine):
    db = sessionmaker(bind=engine)()
    try:
        nuevos = []
        for codigo, (modulo, tipo, supervisable, descripcion) in PERMISOS.items():
            permiso = db.get(PermisoModel, codigo)
            if not permiso:
                db.add(PermisoModel({"codigo": codigo, "modulo": modulo, "tipo": tipo,
                                     "supervisable": supervisable, "descripcion": descripcion}))
                nuevos.append(codigo)
            else:
                permiso.modulo, permiso.tipo, permiso.supervisable, permiso.descripcion = modulo, tipo, supervisable, descripcion
        for clave, (valor, desde) in PARAMETROS_GLOBALES.items():
            existe = db.query(ParametroModel).filter(ParametroModel.clave == clave, ParametroModel.empresa_id.is_(None)).first()
            if not existe:
                db.add(ParametroModel({"id": nuevo_id(), "clave": clave, "valor": valor, "vigente_desde": desde}))
        db.flush()
        # Un permiso que aparece en una versión nueva llega a los roles que nacieron de su plantilla (una sola vez:
        # si después el administrador se lo quita a un rol, no vuelve)
        if nuevos:
            for rol_id, empresa_id, plantilla in db.execute(text("SELECT id, empresa_id, plantilla FROM rol WHERE plantilla IS NOT NULL")).all():
                for codigo in nuevos:
                    modo = PLANTILLAS.get(plantilla, {}).get("permisos", {}).get(codigo)
                    if modo:
                        db.execute(text("INSERT INTO rol_permiso (empresa_id, rol_id, permiso, modo) VALUES (:e, :r, :p, :m) ON CONFLICT DO NOTHING"),
                                   {"e": empresa_id, "r": rol_id, "p": codigo, "m": modo})
        # Empresas y sedes creadas antes de la fase 2: métodos de pago y consecutivos internos (F2-00 §2 y §8)
        from Utils.caja_inicial import METODOS_INICIALES, crear_numeracion_interna
        from Models.metodo_pago_model import MetodoPagoModel
        for (empresa_id,) in db.execute(text("SELECT id FROM empresa WHERE NOT EXISTS (SELECT 1 FROM metodo_pago m WHERE m.empresa_id = empresa.id)")).all():
            for orden, (nombre, tipo, referencia, manual) in enumerate(METODOS_INICIALES, start=1):
                db.add(MetodoPagoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "tipo": tipo,
                                        "requiere_referencia": referencia, "conteo_manual": manual, "orden": orden * 10}))
        # Fase 3 (bloque 3): métodos de crédito y saldo a favor, y los tipos de cliente, en las empresas que no los tengan
        from Utils.catalogo import TIPOS_CLIENTE
        for empresa_id, in db.execute(text("SELECT id FROM empresa")).all():
            for nombre, tipo, referencia, manual in METODOS_INICIALES:
                if tipo in ("credito", "saldo_favor") and not db.execute(text("SELECT 1 FROM metodo_pago WHERE empresa_id = :e AND tipo = :t"),
                                                                         {"e": empresa_id, "t": tipo}).first():
                    db.add(MetodoPagoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "tipo": tipo,
                                            "requiere_referencia": False, "conteo_manual": False, "orden": 90 if tipo == "credito" else 95}))
            for nombre in TIPOS_CLIENTE:
                if not db.execute(text("SELECT 1 FROM lista_precios WHERE empresa_id = :e AND lower(nombre) = lower(:n)"),
                                  {"e": empresa_id, "n": nombre}).first():
                    db.execute(text("INSERT INTO lista_precios (id, empresa_id, nombre) VALUES (:i, :e, :n)"),
                               {"i": nuevo_id(), "e": empresa_id, "n": nombre})
        # Fase 3 (bloque 5): categorías de gasto en las empresas que aún no tienen ninguna
        from Models.gasto_model import CATEGORIAS_INICIALES as CATEGORIAS_GASTO
        for (empresa_id,) in db.execute(text("SELECT id FROM empresa e WHERE NOT EXISTS (SELECT 1 FROM categoria_gasto c "
                                             "WHERE c.empresa_id = e.id)")).all():
            for nombre in CATEGORIAS_GASTO:
                db.execute(text("INSERT INTO categoria_gasto (id, empresa_id, nombre) VALUES (:i, :e, :n)"),
                           {"i": nuevo_id(), "e": empresa_id, "n": nombre})
        for empresa_id, sede_id in db.execute(text("SELECT empresa_id, id FROM sede s WHERE NOT EXISTS (SELECT 1 FROM numeracion n "
                                                   "WHERE n.sede_id = s.id AND n.tipo = 'comprobante_interno') ORDER BY empresa_id, creado_en")).all():
            crear_numeracion_interna(db, empresa_id, sede_id)
        db.commit()
    finally:
        db.close()


DEMO = [
    {
        "empresa": {"nit": "900123456", "dv": 8, "razon_social": "Droguería La Salud S.A.S.", "nombre_comercial": "Droguería La Salud"},
        "sede": "Sede Centro",
        "usuarios": [
            ("Paula Gómez", "admin@lasalud.demo", "administrador", False, "Dueña"),
            ("Laura Ríos", "regente@lasalud.demo", "regente", False, "Regente de farmacia"),
            ("Andrés Pérez", "cajero@lasalud.demo", "cajero", False, "Cajero"),
            ("Jorge Mesa", "bodega@lasalud.demo", "bodega", False, "Auxiliar de bodega"),
            ("Contadora Demo", "contador@demo.co", "contador", True, "Contadora externa"),
        ],
    },
    {
        "empresa": {"nit": "901765432", "dv": 1, "razon_social": "Droguería San Jorge S.A.S.", "nombre_comercial": "Droguería San Jorge"},
        "sede": "Sede Principal",
        "usuarios": [
            ("Marta Díaz", "admin@sanjorge.demo", "administrador", False, "Dueña"),
            ("Contadora Demo", "contador@demo.co", "contador", True, "Contadora externa"),
        ],
    },
]


# Fichas de demostración del catálogo maestro (sin verificar: la fuente oficial es la decisión pendiente P-06)
MAESTRO_DEMO = [
    {"gtin": "7709990000016", "nombre": "Diclofenaco 50 mg tableta", "forma_farmaceutica": "tableta", "laboratorio": "Lab. Demo",
     "registro_invima": "INVIMA DEMO-0001", "tipo_venta": "libre", "principios": [{"nombre": "Diclofenaco", "valor": 50, "unidad": "mg"}]},
    {"gtin": "7709990000023", "nombre": "Acetaminofén 500 mg tableta", "forma_farmaceutica": "tableta", "laboratorio": "Lab. Demo",
     "registro_invima": "INVIMA DEMO-0002", "tipo_venta": "libre", "principios": [{"nombre": "Acetaminofén", "valor": 500, "unidad": "mg"}]},
]


def productos_demo(db, empresa_id, usuario_id):
    """ Algunos productos para ver la pantalla con datos (solo --demo) """
    from Class.Producto import Producto
    from Models.categoria_model import CategoriaModel
    from Models.impuesto_model import ImpuestoModel
    from Utils.catalogo import PLANTILLAS
    categorias = {c.grupo: c.id for c in db.query(CategoriaModel).filter(CategoriaModel.empresa_id == empresa_id).all()}
    impuestos = {i.nombre: i.id for i in db.query(ImpuestoModel).filter(ImpuestoModel.empresa_id == empresa_id).all()}
    ctx = {"empresa_id": empresa_id, "usuario_id": usuario_id, "permisos": PLANTILLAS["administrador"]["permisos"]}
    def p(nombre, grupo, presentaciones, principios=(), forma=None, **extra):
        return {"nombre": nombre, "categoria_id": categorias[grupo], "impuesto_id": impuestos["Excluido" if grupo in ("etico", "popular") else "IVA 19 %"],
                "forma_farmaceutica": forma, "registro_invima": extra.pop("invima", "INVIMA DEMO-%04d" % (abs(hash(nombre)) % 10000)) if forma else None,
                "laboratorio_nombre": extra.pop("lab", "Lab. Sur"), "principios": [{"nombre": n, "valor": v, "unidad": u} for n, v, u in principios],
                "presentaciones": presentaciones, **extra}
    servicio = Producto(db, ctx)
    for datos in [
        # Los CUM y el precio máximo de la insulina son datos de ejemplo inventados (F4-01 bloque 4)
        p("Ibuprofeno 400 mg", "popular", [{"nombre": "Caja x50", "factor": 50, "precio": 12500, "es_compra": True, "cerrada": True, "generar_interno": True,
                                            "cum_reporte": True},
                                          {"nombre": "Blíster x10", "factor": 10, "precio": 2800, "generar_interno": True},
                                          {"nombre": "Unidad", "factor": 1, "precio": 300}],
          [("Ibuprofeno", 400, "mg")], "tableta", fraccionable=True, unidad_minima="tableta", minimo=3, maximo=12, registro_invima_vence="2029-06-30", cum="19934567-2"),
        p("Amoxicilina 500 mg", "etico", [{"nombre": "Caja x50", "factor": 50, "precio": 18000, "es_compra": True, "generar_interno": True}],
          [("Amoxicilina", 500, "mg")], "cápsula", tipo_venta="formula", lab="Lab. Norte", registro_invima_vence="2028-03-31", cum="20001234-1"),
        p("Insulina glargina 100 UI/mL", "etico", [{"nombre": "Unidad", "factor": 1, "precio": 96000, "precio_maximo": 105000, "generar_interno": True}],
          [("Insulina glargina", 100, "UI/mL")], "solución inyectable", tipo_venta="formula", refrigerado=True, temp_min=2, temp_max=8, lab="Lab. Andes",
          registro_invima_vence="2027-01-31", cum="20045678-3"),
        p("Clonazepam 2 mg", "etico", [{"nombre": "Caja x30", "factor": 30, "precio": 21500, "generar_interno": True}],
          [("Clonazepam", 2, "mg")], "tableta", tipo_venta="controlado", registro_invima_vence="2027-09-30", cum="19912345-4"),
        p("Loratadina 10 mg", "popular", [{"nombre": "Caja x10", "factor": 10, "precio": 6900, "generar_interno": True}],
          [("Loratadina", 10, "mg")], "tableta", lab="Lab. Andes", registro_invima_vence="2028-12-31", cum="19998765-1"),
        p("Vitamina C 1 g x 12", "popular", [{"nombre": "Tubo x12", "factor": 12, "precio": 9800, "generar_interno": True}],
          [("Ácido ascórbico", 1, "g")], "tableta", invima=None),
        p("Protector solar FPS 50", "cuidado_personal", [{"nombre": "Tubo 60 g", "factor": 1, "precio": 38500, "generar_interno": True}]),
    ]:
        if datos.get("registro_invima") is None and datos.get("forma_farmaceutica"):
            servicio.save(datos, commit=False, permitir_sin_invima=True)
        else:
            servicio.save(datos, commit=False)


def inventario_demo(db, empresa_id, usuario_id):
    """ Ubicaciones del boceto y existencias de ejemplo, con un lote vencido y otros por vencer (solo --demo) """
    from datetime import timedelta
    from Models.ubicacion_model import UbicacionModel
    from Models.producto_model import ProductoModel
    from Models.presentacion_model import PresentacionModel
    from Models.ajuste_model import AjusteModel
    from Utils.inventario import ServicioInventario
    from Utils.catalogo import PLANTILLAS
    from Utils.tools import fecha_local
    sede_id = db.execute(text("SELECT id FROM sede WHERE empresa_id = :e ORDER BY nombre LIMIT 1"), {"e": empresa_id}).scalar()

    def ubicacion(nombre, codigo, condicion="ambiente", prioridad=100, padre=None, descripcion=None, temps=None):
        u = UbicacionModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "nombre": nombre, "codigo": codigo, "condicion": condicion,
                            "vendible": condicion not in ("cuarentena", "devoluciones"), "prioridad_venta": prioridad, "padre_id": padre.id if padre else None,
                            "descripcion": descripcion, "temp_min_c10": temps[0] if temps else None, "temp_max_c10": temps[1] if temps else None})
        db.add(u)
        db.flush()
        return u
    exhibicion = ubicacion("Exhibición", "CEN-EXH", prioridad=10)
    vitrina1 = ubicacion("Vitrina A · nivel 1", "CEN-EXH-A-01", prioridad=10, padre=exhibicion, descripcion="Analgésicos")
    vitrina2 = ubicacion("Vitrina A · nivel 2", "CEN-EXH-A-02", prioridad=10, padre=exhibicion, descripcion="Antiinflamatorios y antialérgicos")
    gondola = ubicacion("Góndola B · nivel 1", "CEN-EXH-B-01", prioridad=10, padre=exhibicion, descripcion="Cuidado personal")
    nevera = ubicacion("Nevera 1", "CEN-NEV-1", "refrigerado", 20, descripcion="Insulinas y vacunas", temps=(20, 80))
    gabinete = ubicacion("Gabinete con llave", "CEN-CTRL", "control_especial", 30, descripcion="Medicamentos controlados")
    bodega = db.query(UbicacionModel).filter(UbicacionModel.empresa_id == empresa_id, UbicacionModel.codigo == "CEN-BOD").first()
    bodega.descripcion = "Estantes 01 a 06"

    ctx = {"empresa_id": empresa_id, "usuario_id": usuario_id, "permisos": PLANTILLAS["administrador"]["permisos"]}
    servicio = ServicioInventario(db, ctx)
    ajuste = AjusteModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "tipo": "carga_inicial", "motivo_codigo": "carga_inicial",
                          "observacion": "Inventario de ejemplo", "usuario_id": usuario_id})
    db.add(ajuste)
    db.flush()
    hoy = fecha_local()
    productos = {p.nombre: p for p in db.query(ProductoModel).filter(ProductoModel.empresa_id == empresa_id).all()}

    def cargar(nombre, lote, dias, ubic, unidades, costo_caja):
        p = productos[nombre]
        factor = servicio.factor_mostrar(p)
        servicio.registrar_entrada(p, servicio.lote(p, lote, hoy + timedelta(days=dias)), ubic, unidades, "carga_inicial", "ajuste", ajuste.id,
                                   costo_milesimas=round(costo_caja * 1000 / factor))
    cargar("Ibuprofeno 400 mg", "IB402", 200, vitrina2, 404, 8900)
    cargar("Ibuprofeno 400 mg", "IB517", 520, bodega, 500, 8700)
    cargar("Loratadina 10 mg", "L2309", 12, vitrina2, 18, 4100)
    cargar("Loratadina 10 mg", "L1999", -2, vitrina1, 4, 4100)
    cargar("Amoxicilina 500 mg", "AX774", 47, bodega, 100, 13100)
    cargar("Insulina glargina 100 UI/mL", "IG220", 120, nevera, 2, 81000)
    cargar("Clonazepam 2 mg", "CZ118", 300, gabinete, 42, 15200)
    cargar("Vitamina C 1 g x 12", "VC015", 63, vitrina1, 24, 6300)
    cargar("Protector solar FPS 50", "PS801", 700, gondola, 9, 26000)


def clientes_demo(db, empresa_id, usuario_id):
    """ Lista "Adulto mayor" con algunos precios y dos clientes de ejemplo (solo --demo) """
    from Models.lista_precios_model import ListaPreciosModel
    from Models.precio_lista_model import PrecioListaModel
    from Models.presentacion_model import PresentacionModel
    from Models.producto_model import ProductoModel
    from Models.cliente_model import ClienteModel
    from Models.autorizacion_datos_model import AutorizacionDatosModel
    from Utils.nit import digito_verificacion
    # Los tipos de cliente nacen con la empresa (Utils/empresa_nueva): aquí solo se ponen precios a "Adulto mayor"
    lista = db.query(ListaPreciosModel).filter(ListaPreciosModel.empresa_id == empresa_id, ListaPreciosModel.nombre == "Adulto mayor").one()
    convenio = db.query(ListaPreciosModel).filter(ListaPreciosModel.empresa_id == empresa_id, ListaPreciosModel.nombre == "Convenio empresa").one()
    precios = {("Ibuprofeno 400 mg", "Caja x50"): 11500, ("Ibuprofeno 400 mg", "Blíster x10"): 2600, ("Ibuprofeno 400 mg", "Unidad"): 280,
               ("Loratadina 10 mg", "Caja x10"): 6300}
    for (producto, presentacion), precio in precios.items():
        pres = db.query(PresentacionModel).join(ProductoModel, ProductoModel.id == PresentacionModel.producto_id).filter(
            ProductoModel.empresa_id == empresa_id, ProductoModel.nombre == producto, PresentacionModel.nombre == presentacion).first()
        db.add(PrecioListaModel({"empresa_id": empresa_id, "lista_precios_id": lista.id, "presentacion_id": pres.id, "precio": precio}))
    maria = ClienteModel({"id": nuevo_id(), "empresa_id": empresa_id, "tipo_persona": "natural", "tipo_documento": "CC", "documento": "52381904",
                          "nombre": "María Rodríguez Pérez", "telefono": "3104821190", "lista_precios_id": lista.id, "comprobante_preferido": "whatsapp",
                          "cupo_credito": 300000})
    hogar = ClienteModel({"id": nuevo_id(), "empresa_id": empresa_id, "tipo_persona": "juridica", "tipo_documento": "NIT", "documento": "900482117",
                          "dv": digito_verificacion("900482117"), "nombre": "Hogar Geriátrico Los Almendros S.A.S.", "telefono": "6044482210",
                          "direccion": "Cra 43 # 12-50", "responsabilidad_fiscal": "R-99-PN",
                          "lista_precios_id": convenio.id, "cupo_credito": 2000000})
    db.add_all([maria, hogar])
    db.flush()
    db.add(AutorizacionDatosModel({"id": nuevo_id(), "empresa_id": empresa_id, "cliente_id": maria.id, "finalidad": "comprobante",
                                   "otorgada": True, "canal": "modulo", "usuario_id": usuario_id}))


def proveedores_demo(db, empresa_id):
    """ Dos distribuidoras de ejemplo para registrar compras (solo --demo) """
    from Models.proveedor_model import ProveedorModel
    from Utils.nit import digito_verificacion
    for nit, nombre, plazo in (("830512778", "Distribuidora Andina S.A.S.", 30), ("900114562", "Droguería Mayorista del Valle Ltda.", 0)):
        db.add(ProveedorModel({"id": nuevo_id(), "empresa_id": empresa_id, "nit": nit, "dv": digito_verificacion(nit), "nombre": nombre,
                               "plazo_dias": plazo, "telefono": "6024418800"}))
    db.flush()


def medicos_demo(db, empresa_id):
    """ Directorio de médicos prescriptores de ejemplo (RN-CTR-04, solo --demo). Registros inventados para pruebas """
    from Models.medico_model import MedicoModel
    for nombre, registro, especialidad in [("Andrés Mejía Ruiz", "RM-10215", "Psiquiatría"), ("Laura Pardo Gil", "RM-22880", "Neurología"),
                                           ("Camilo Vélez Ríos", "RM-31563", "Medicina general")]:
        db.add(MedicoModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "registro_profesional": registro,
                            "especialidad": especialidad}))


def bancos_demo(db, empresa_id, usuario_id):
    """ Dos cuentas con su saldo inicial para la pestaña Bancos de Cartera y pagos (solo --demo) """
    from Models.cartera_model import CuentaBancariaModel, MovimientoBancarioModel
    from Utils.tools import fecha_local
    for nombre, banco, tipo, final, saldo in (("Bancolombia · cuenta empresa", "Bancolombia", "corriente", "4421", 4_900_000),
                                              ("Nequi negocio", "Nequi", "billetera", "1190", 1_520_000)):
        cuenta = CuentaBancariaModel({"id": nuevo_id(), "empresa_id": empresa_id, "nombre": nombre, "banco": banco, "tipo": tipo, "numero_final": final})
        db.add(cuenta)
        db.flush()
        db.add(MovimientoBancarioModel({"id": nuevo_id(), "empresa_id": empresa_id, "cuenta_bancaria_id": cuenta.id, "tipo": "saldo_inicial",
                                        "valor": saldo, "fecha": fecha_local(), "motivo": "Saldo del extracto (datos de ejemplo)", "usuario_id": usuario_id}))
    db.flush()


def caja_menor_demo(db, empresa_id, sede_id, usuario_id):
    """ Caja menor de la sede principal con su fondo, para el panel de Gastos (solo --demo) """
    from Models.gasto_model import CajaMenorModel, MovimientoCajaMenorModel
    menor = CajaMenorModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "fondo": 300_000})
    db.add(menor)
    db.flush()
    db.add(MovimientoCajaMenorModel({"id": nuevo_id(), "empresa_id": empresa_id, "caja_menor_id": menor.id, "tipo": "fondo", "valor": 300_000,
                                     "motivo": "Fondo asignado (datos de ejemplo)", "usuario_id": usuario_id}))
    db.flush()


def temperatura_demo(db, empresa_id, sede_id, usuario_id):
    """ Registro de temperatura activo con ambiente y nevera y 14 días de tomas hasta ayer, con una fuera de rango y su novedad
        (F4-01 bloque 3, solo --demo). Las de hoy se registran en la demostración """
    import random
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    from Models.parametro_model import ParametroModel
    from Models.area_condicion_model import AreaCondicionModel
    from Models.toma_condicion_model import TomaCondicionModel
    from Class.Temperatura import AREAS_SUGERIDAS, HORARIOS_DEFECTO, texto_rango
    from Utils.tools import fecha_local
    # Después de la fila de la empresa nueva (misma fecha): gana la más reciente
    db.add(ParametroModel({"id": nuevo_id(), "empresa_id": empresa_id, "clave": "temperatura_activa", "valor": {"valor": True},
                           "vigente_desde": fecha_local(), "creado_en": datetime.now(timezone.utc) + timedelta(seconds=1)}))
    hoy = fecha_local()
    azar = random.Random(11)
    # El registro empezó hace 14 días: antes no hay tomas que exigir
    inicio_historia = datetime.combine(hoy - timedelta(days=14), datetime.min.time(), tzinfo=ZoneInfo("America/Bogota"))
    areas = []
    for i, s in enumerate(AREAS_SUGERIDAS):
        area = AreaCondicionModel({"id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "orden": i, "horarios": HORARIOS_DEFECTO,
                                   "activo": True, "creado_en": inicio_historia, **s})
        db.add(area)
        areas.append(area)
    db.flush()
    for dias in range(14, 0, -1):
        fecha = hoy - timedelta(days=dias)
        for area in areas:
            for h in HORARIOS_DEFECTO:
                if dias == 3 and area.tipo == "ambiente" and h["hora"] == "16:00":
                    continue  # una toma que no se hizo
                fuera = dias == 5 and area.tipo == "nevera" and h["hora"] == "12:00"
                if area.tipo == "nevera":
                    temperatura = 91 if fuera else azar.randint(35, 65)
                    humedad = None
                else:
                    temperatura, humedad = azar.randint(210, 275), azar.randint(48, 62)
                db.add(TomaCondicionModel({
                    "id": nuevo_id(), "empresa_id": empresa_id, "sede_id": sede_id, "area_id": area.id, "fecha": fecha, "momento": h["hora"],
                    "temperatura": temperatura, "humedad": humedad, "rango": texto_rango(area), "fuera_de_rango": fuera,
                    "novedad_causa": "Puerta de la nevera mal cerrada al guardar un pedido" if fuera else None,
                    "novedad_accion": "Se cerró y se volvió a medir a los 30 minutos: 5,2 °C. Productos revisados" if fuera else None,
                    "origen": "manual", "usuario_id": usuario_id}))
    db.flush()


def demo():
    """ Dos droguerías de ejemplo. Se crean con el rol de la aplicación: prueba de punta a punta que RLS deja crear """
    db = SessionLocal()
    try:
        for definicion in DEMO:
            empresa = definicion["empresa"]
            existe = db.execute(text("SELECT 1 FROM ingreso_empresas(:c)"), {"c": definicion["usuarios"][0][1]}).first()
            db.rollback()
            if existe:
                print("ya existe", empresa["nombre_comercial"])
                continue
            creada = crear_empresa(db, empresa, definicion["sede"])
            for nombre, correo, plantilla, solo_lectura, cargo in definicion["usuarios"]:
                usuario = UsuarioModel({"id": nuevo_id(), "empresa_id": creada["empresa_id"], "nombre": nombre, "correo": correo,
                                        "hash_clave": hash_clave(DEMO_CLAVE), "debe_cambiar_clave": False,
                                        "es_solo_lectura": solo_lectura, "cargo": cargo})
                db.add(usuario)
                db.flush()
                db.add(UsuarioRolModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "rol_id": creada["roles"][plantilla]}))
                db.add(UsuarioSedeModel({"empresa_id": creada["empresa_id"], "usuario_id": usuario.id, "sede_id": creada["sede_id"]}))
            if definicion["usuarios"][0][1] == "admin@lasalud.demo":
                admin_id = db.execute(text("SELECT id FROM usuario WHERE correo = 'admin@lasalud.demo'")).scalar()
                productos_demo(db, creada["empresa_id"], admin_id)
                inventario_demo(db, creada["empresa_id"], admin_id)
                clientes_demo(db, creada["empresa_id"], admin_id)
                proveedores_demo(db, creada["empresa_id"])
                medicos_demo(db, creada["empresa_id"])
                bancos_demo(db, creada["empresa_id"], admin_id)
                caja_menor_demo(db, creada["empresa_id"], creada["sede_id"], admin_id)
                regente_id = db.execute(text("SELECT id FROM usuario WHERE correo = 'regente@lasalud.demo'")).scalar()
                temperatura_demo(db, creada["empresa_id"], creada["sede_id"], regente_id)
            db.commit()
            print("creada", empresa["nombre_comercial"], "- clave de los usuarios:", DEMO_CLAVE)
    finally:
        db.close()


def maestro_demo(engine):
    from Models.producto_maestro_model import ProductoMaestroModel
    db = sessionmaker(bind=engine)()
    try:
        for fila in MAESTRO_DEMO:
            if not db.query(ProductoMaestroModel).filter(ProductoMaestroModel.gtin == fila["gtin"]).first():
                db.add(ProductoMaestroModel({**fila, "id": nuevo_id(), "fuente": "curaduria", "verificado": False}))
        db.commit()
    finally:
        db.close()


def preparar(engine=None, con_demo=False):
    engine = engine or admin_engine
    migrar(engine if engine is not admin_engine else None)
    if os.getenv("DB_APP_USER"):
        rol_aplicacion(engine, os.getenv("DB_APP_USER"), os.getenv("DB_APP_PASS"))
    catalogo(engine)
    if con_demo:
        maestro_demo(engine)
        demo()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Crea dos droguerías de ejemplo")
    args = parser.parse_args()
    preparar(con_demo=args.demo)
    print("Base de datos lista.")
