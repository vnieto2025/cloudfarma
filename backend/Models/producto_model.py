from Config.db import BASE
from Models.base import SinCreado
from Utils.tools import now
from sqlalchemy import (Column, Text, Boolean, SmallInteger, Integer, Date, DateTime, Uuid, ForeignKey, CheckConstraint,
                        Index, text)

TIPOS_PRODUCTO = ["producto", "servicio", "combo"]
LIBERACIONES = ["inmediata", "prolongada", "retardada"]
TIPOS_VENTA = ["libre", "formula", "controlado"]
POBLACIONES = ["pediatrico", "adulto", "geriatrico", "general"]
FORMAS = ["tableta", "tableta recubierta", "cápsula", "jarabe", "suspensión", "solución oral", "solución inyectable", "crema",
          "gel", "ungüento", "gotas oftálmicas", "gotas óticas", "supositorio", "óvulo", "inhalador", "polvo", "sobre", "parche", "otro"]


# Lo que se vende (F1-03 §1). Su inventario vive en unidades mínimas; cada presentación es una conversión
class ProductoModel(SinCreado, BASE):

    __tablename__ = "producto"
    __table_args__ = (
        CheckConstraint("tipo IN ('producto','servicio','combo')", name="ck_producto_tipo"),
        CheckConstraint("liberacion IN ('inmediata','prolongada','retardada')", name="ck_producto_liberacion"),
        CheckConstraint("tipo_venta IN ('libre','formula','controlado')", name="ck_producto_tipo_venta"),
        CheckConstraint("poblacion_objetivo IN ('pediatrico','adulto','geriatrico','general')", name="ck_producto_poblacion"),
        CheckConstraint("minimo_u >= 0", name="ck_producto_minimo"),
        CheckConstraint("maximo_u >= 0", name="ck_producto_maximo"),
        CheckConstraint("maximo_u IS NULL OR minimo_u IS NULL OR maximo_u >= minimo_u", name="ck_producto_min_max"),
        CheckConstraint("tipo <> 'servicio' OR maneja_lote = false", name="ck_producto_servicio_sin_lote"),
        CheckConstraint("NOT refrigerado OR (temp_min_c10 IS NOT NULL AND temp_max_c10 IS NOT NULL)", name="ck_producto_refrigerado"),
        Index("producto_nombre", "nombre", postgresql_using="gin", postgresql_ops={"nombre": "gin_trgm_ops"}),
        Index("producto_equivalencia", "empresa_id", "firma_equivalencia", postgresql_where=text("activo")),
    )

    producto_maestro_id = Column(Uuid, ForeignKey("producto_maestro.id"))
    nombre = Column(Text, nullable=False)
    tipo = Column(Text, nullable=False, default="producto", server_default="producto")
    categoria_id = Column(Uuid, ForeignKey("categoria.id"))
    laboratorio_id = Column(Uuid, ForeignKey("laboratorio.id"))
    marca = Column(Text)
    forma_farmaceutica = Column(Text)
    via = Column(Text)
    liberacion = Column(Text)
    tipo_venta = Column(Text, nullable=False, default="libre", server_default="libre")
    poblacion_objetivo = Column(Text)
    refrigerado = Column(Boolean, nullable=False, default=False, server_default="false")
    # Uso crónico: al vender con liquidación un lote que vence antes de un tratamiento típico, la caja advierte (RN-PRM-06)
    uso_cronico = Column(Boolean, nullable=False, default=False, server_default="false")
    temp_min_c10 = Column(SmallInteger)
    temp_max_c10 = Column(SmallInteger)
    maneja_lote = Column(Boolean, nullable=False, default=True, server_default="true")
    fraccionable = Column(Boolean, nullable=False, default=False, server_default="false")
    unidad_minima = Column(Text, nullable=False, default="unidad", server_default="unidad")
    # La "caja" de referencia para las cajas abiertas; FK diferida a presentacion (en la migración)
    presentacion_cerrada_id = Column(Uuid)
    minimo_u = Column(Integer)
    maximo_u = Column(Integer)
    ubicacion_defecto_id = Column(Uuid, ForeignKey("ubicacion.id"))
    impuesto_id = Column(Uuid, ForeignKey("impuesto.id"))
    precio_incluye_impuesto = Column(Boolean, nullable=False, default=True, server_default="true")
    registro_invima = Column(Text)
    registro_invima_vence = Column(Date)
    info_cliente = Column(Text)
    rapido = Column(Boolean, nullable=False, default=False, server_default="false")  # chip "★ Rápidos" de la caja (09-caja §9.3)
    firma_equivalencia = Column(Text)
    libro_grupo = Column(Text)
    # Código único de medicamento y la presentación comercial a la que corresponde (SISMED, F4-01 tarea 4.1)
    cum = Column(Text)
    cum_presentacion_id = Column(Uuid)
    activo = Column(Boolean, nullable=False, default=True, server_default="true")
    creado_en = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text("now()"))
    creado_por = Column(Uuid)
    actualizado_en = Column(DateTime(timezone=True))
    actualizado_por = Column(Uuid)
