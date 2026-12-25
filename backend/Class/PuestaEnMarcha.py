"""
Lista de puesta en marcha de la droguería (F4-01 tarea 8.2, ADR-047).

Cada paso se revisa contra los datos: nadie lo marca como hecho a mano. Los opcionales se pueden señalar como «no aplica». Al
arrancar queda la fecha de inicio, desde la que se mide el piloto (tarea 8.4). Ambas cosas van en el parámetro `puesta_en_marcha`.
"""
from sqlalchemy import text
from Utils.tools import Tools, CustomException, nuevo_id, fecha_local
from Utils.contexto import MODULOS_OPCIONALES
from Utils.facturacion import modo_de
from Utils.parametros import parametro, vigente, invalidar
from Querys.base import Querys
from Models.parametro_model import ParametroModel

CLAVE = "puesta_en_marcha"
NUMERACIONES = {"pos_electronico": ["tiquete_pos", "nota_ajuste_pos"], "factura_electronica": ["factura", "nota_credito"]}


def plural(n: int, uno: str, varios: str) -> str:
    return f"{n:,} {uno if n == 1 else varios}".replace(",", ".")


class PuestaEnMarcha:

    def __init__(self, db, ctx: dict):
        self.db, self.ctx, self.tools = db, ctx, Tools()
        self.querys = Querys(db, ctx)

    def contar(self, sql: str, **extra) -> int:
        return int(self.db.execute(text(f"SELECT count(*) FROM {sql}"), {"e": self.ctx["empresa_id"], **extra}).scalar())

    def guardado(self) -> dict:
        fila = vigente(self.db, self.ctx["empresa_id"], CLAVE)
        return {"no_aplica": [], "inicio": None, **(fila.valor if fila else {})}

    def pasos(self) -> list:
        pasos = []

        def paso(clave, titulo, ruta, falta, hecho, obligatorio=True, consulta=None):
            """ falta: lo que hay que hacer (None si está listo); hecho: el dato que lo demuestra """
            pasos.append({"clave": clave, "titulo": titulo, "ruta": ruta, "consulta": consulta or {}, "obligatorio": obligatorio,
                          "listo": not falta, "detalle": falta or hecho})

        sedes = self.contar("sede WHERE empresa_id = :e AND activo")
        incompletas = self.contar("sede WHERE empresa_id = :e AND activo AND (coalesce(direccion, '') = '' OR coalesce(municipio, '') = '')")
        paso("sedes", "Sedes y cajas", "config-sedes", "Escribe la dirección y el municipio de cada sede." if incompletas else None,
             plural(sedes, "sede", "sedes") + " con dirección y municipio.")

        por_rol = dict(self.db.execute(text(
            "SELECT r.plantilla, count(DISTINCT u.id) FROM usuario u JOIN usuario_rol ur ON ur.usuario_id = u.id JOIN rol r ON r.id = ur.rol_id "
            "WHERE u.empresa_id = :e AND u.activo GROUP BY r.plantilla"), {"e": self.ctx["empresa_id"]}).all())
        faltan = [n for r, n in (("regente", "un regente"), ("cajero", "un cajero")) if not por_rol.get(r)]
        paso("usuarios", "Usuarios y roles", "config-usuarios", f"Crea {' y '.join(faltan)}: cada persona entra con su propio usuario." if faltan else None,
             plural(sum(por_rol.values()), "usuario activo.", "usuarios activos."))
        sin_2fa = self.contar("usuario u WHERE u.empresa_id = :e AND u.activo AND NOT u.mfa_activo AND EXISTS (SELECT 1 FROM usuario_rol ur "
                              "JOIN rol r ON r.id = ur.rol_id WHERE ur.usuario_id = u.id AND r.plantilla = 'administrador')")
        paso("dos_pasos", "Verificación en dos pasos", "cuenta",
             f"{plural(sin_2fa, 'administrador no la tiene', 'administradores no la tienen')}: se activa al ingresar." if sin_2fa else None,
             "Todos los administradores la tienen.")
        paso("respaldo_admin", "Segundo administrador", "config-usuarios",
             "Con uno solo, perder el teléfono deja a la droguería sin administrador hasta que soporte ayude." if por_rol.get("administrador", 0) < 2 else None,
             "Hay más de un administrador.", obligatorio=False)

        cajas = self.contar("caja c JOIN sede s ON s.id = c.sede_id WHERE c.empresa_id = :e AND c.activo AND s.activo")
        sin_equipo = self.contar("caja c JOIN sede s ON s.id = c.sede_id WHERE c.empresa_id = :e AND c.activo AND s.activo AND NOT EXISTS "
                                 "(SELECT 1 FROM terminal t WHERE t.caja_id = c.id AND t.estado = 'activa')")
        paso("terminales", "Equipos de caja", "config-terminales",
             "Crea una caja en Sedes y cajas." if not cajas else f"Empareja el equipo de {plural(sin_equipo, 'caja', 'cajas')}." if sin_equipo else None,
             f"{plural(cajas, 'caja', 'cajas')} con su equipo emparejado.")

        modo = modo_de(self.db, self.ctx["empresa_id"])
        falta = None
        if modo != "basico":
            conector = self.db.execute(text("SELECT conector FROM config_facturacion WHERE empresa_id = :e"), {"e": self.ctx["empresa_id"]}).scalar()
            if conector == "simulado":
                falta = "El proveedor es el simulado: nada llega a la DIAN. Conecta el proveedor real antes de vender."
            elif self.contar("sede s WHERE s.empresa_id = :e AND s.activo AND EXISTS (SELECT 1 FROM unnest(CAST(:t AS text[])) x WHERE NOT EXISTS "
                             "(SELECT 1 FROM numeracion n WHERE n.sede_id = s.id AND n.activo AND n.tipo = x AND n.vigente_hasta >= :h))",
                             t=NUMERACIONES[modo], h=fecha_local()):
                falta = "Falta una numeración vigente de la DIAN en alguna sede."
        else:
            falta = None if self.contar("declaracion_regimen WHERE empresa_id = :e") else \
                "Confirma el modo: en Básico no se emiten documentos electrónicos y hay que declarar que la droguería no está obligada."
        paso("facturacion", "Facturación y numeraciones", "config-facturacion", falta,
             {"basico": "Modo Básico declarado.", "pos_electronico": "POS electrónico con numeración vigente.",
              "factura_electronica": "Factura electrónica con numeración vigente."}[modo])
        metodos = self.contar("metodo_pago WHERE empresa_id = :e AND activo AND tipo NOT IN ('credito', 'saldo_favor')")
        paso("metodos_pago", "Métodos de pago", "config-impuestos", None if metodos else "Activa al menos uno.",
             plural(metodos, "método activo.", "métodos activos."))

        productos = self.contar("producto WHERE empresa_id = :e AND activo")
        sin_precio = self.contar("producto p WHERE p.empresa_id = :e AND p.activo AND NOT EXISTS (SELECT 1 FROM presentacion x WHERE "
                                 "x.producto_id = p.id AND x.activo AND x.es_venta AND x.precio_base > 0)")
        paso("catalogo", "Productos con precio", "productos", "Carga los productos con la migración o desde Productos." if not productos else
             f"{plural(sin_precio, 'producto no tiene', 'productos no tienen')} precio: la caja no los vende." if sin_precio else None,
             plural(productos, "producto con precio.", "productos con precio."))
        condiciones = [n for tipo, condicion, n in (
            ("p.refrigerado", "refrigerado", "una nevera para los refrigerados"),
            ("p.tipo_venta = 'controlado'", "control_especial", "un gabinete de control especial para los controlados"))
            if self.contar(f"producto p WHERE p.empresa_id = :e AND p.activo AND {tipo} AND NOT EXISTS (SELECT 1 FROM ubicacion u WHERE "
                           "u.empresa_id = :e AND u.activo AND u.condicion = :c)", c=condicion)]
        paso("ubicaciones", "Ubicaciones", "ubicaciones", f"Crea {' y '.join(condiciones)}." if condiciones else None,
             plural(self.contar("ubicacion WHERE empresa_id = :e AND activo"), "ubicación.", "ubicaciones."))
        lotes = self.contar("existencia WHERE empresa_id = :e AND unidades > 0")
        paso("inventario", "Inventario inicial", "lotes", None if lotes else "Carga las existencias por lote con la migración o desde Lotes.",
             plural(lotes, "lote con existencia.", "lotes con existencia."))

        clientes = self.contar("cliente WHERE empresa_id = :e AND activo")
        paso("clientes", "Clientes y lo que deben", "clientes", None if clientes else "Tráelos con la migración, con sus saldos por cobrar.",
             plural(clientes, "cliente.", "clientes."), obligatorio=False)
        proveedores = self.contar("proveedor WHERE empresa_id = :e AND activo")
        paso("proveedores", "Proveedores y lo que se les debe", "compras", None if proveedores else "Tráelos con la migración, con las facturas pendientes.",
             plural(proveedores, "proveedor.", "proveedores."), obligatorio=False)
        bancos = self.contar("cuenta_bancaria WHERE empresa_id = :e AND activo")
        paso("bancos", "Cuentas bancarias", "cartera", None if bancos else "Créalas con su saldo inicial: los pagos a proveedores salen de ahí.",
             plural(bancos, "cuenta.", "cuentas."), obligatorio=False, consulta={"t": "bancos"})

        activa = bool((parametro(self.db, self.ctx["empresa_id"], MODULOS_OPCIONALES["temperatura"]) or {}).get("valor"))
        areas = self.contar("area_condicion WHERE empresa_id = :e AND activo") if activa else 0
        paso("temperatura", "Temperatura y humedad", "temperatura" if activa else "config-empresa",
             "Actívalo en Empresa si la droguería lleva el registro." if not activa else None if areas else "Crea las áreas con sus rangos y horarios.",
             plural(areas, "área de registro.", "áreas de registro."), obligatorio=activa)
        return pasos

    def estado(self, data: dict = None):
        guardado = self.guardado()
        pasos = [{**p, "no_aplica": not p["obligatorio"] and not p["listo"] and p["clave"] in guardado["no_aplica"]} for p in self.pasos()]
        obligatorios = [p for p in pasos if p["obligatorio"]]
        return self.tools.output(200, "Puesta en marcha.", {
            "pasos": pasos, "listos": sum(1 for p in pasos if p["listo"] or p["no_aplica"]), "total": len(pasos),
            "pendientes": [p["titulo"] for p in obligatorios if not p["listo"]], "inicio": guardado["inicio"]})

    def guardar(self, cambios: dict, accion: str):
        valor = {**self.guardado(), **cambios}
        self.db.add(ParametroModel({"id": nuevo_id(), "empresa_id": self.ctx["empresa_id"], "clave": CLAVE, "valor": valor, "vigente_desde": fecha_local()}))
        self.querys.audit(accion, "parametro", None, despues=cambios, commit=False)
        self.db.commit()
        invalidar(self.ctx["empresa_id"])
        return self.estado()

    def marcar(self, data: dict):
        paso = next((p for p in self.pasos() if p["clave"] == data["clave"]), None)
        if not paso:
            raise CustomException("Ese paso no existe.", 404)
        if paso["obligatorio"]:
            raise CustomException("Ese paso es obligatorio: no se puede omitir.")
        actuales = [c for c in self.guardado()["no_aplica"] if c != paso["clave"]]
        return self.guardar({"no_aplica": actuales + ([paso["clave"]] if data["no_aplica"] else [])}, "plataforma.puesta_en_marcha.marcar")

    def iniciar(self, data: dict):
        if self.guardado()["inicio"]:
            raise CustomException("La droguería ya arrancó.", 409)
        pendientes = [p["titulo"] for p in self.pasos() if p["obligatorio"] and not p["listo"]]
        if pendientes:
            raise CustomException(f"Falta: {', '.join(pendientes)}.", 409)
        return self.guardar({"inicio": fecha_local().isoformat()}, "plataforma.puesta_en_marcha.iniciar")
