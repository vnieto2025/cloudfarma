# F3-02 · Cierre de la fase 3

> Plan: [F3-01](F3-01-plan-de-trabajo.md) · Decisiones: [21-decisiones.md](../21-decisiones.md) (ADR-033 a ADR-039)

Fecha de cierre: 2026-12-13. Estado: **los siete bloques del plan están hechos y en verde**, con los pendientes de la sección 6.

Totales: **298 pruebas automáticas** (`backend/tests`) y **21 recorridos de interfaz** (`e2e/correr_todo.py`), todos en verde.

## 1. Lo que entrega la fase

| Bloque | Qué quedó | ADR |
|---|---|---|
| 1 · Proveedores y compras | Proveedores, compra por factura directa con lotes y ubicaciones, borrador compartido, costo promedio, devolución al proveedor con supervisor | ADR-033 |
| 2 · XML y pedido sugerido | Importar la factura electrónica del proveedor (UBL 2.1), emparejar productos por código y por proveedor, CUFE repetido; pedido sugerido a Excel y WhatsApp | ADR-034 |
| 3 · Clientes y créditos | Clientes con historial, venta a crédito con cupo y cuotas, abonos en la caja, saldo a favor, comprobante de abono | ADR-035 |
| 4 · Cartera y bancos | Cuentas por pagar desde la compra a crédito, pagos en abonos desde bancos o la caja, pronto pago, antigüedad de cartera por cobrar | ADR-036 |
| 5 · Gastos y caja | Gastos desde la caja y la caja menor con soporte, anulación de cierre por el administrador, descuento al total | ADR-037 |
| 6 · Promociones | Motor igual en la caja y el servidor, liquidación escalonada solo al lote que vence, piso de precio, trazabilidad en la línea, pantalla Promociones | ADR-038 |
| 7 · Tablero y alertas | Indicadores del día, alertas operativas y «Para revisar esta semana» con estado, vencimientos, inventario, ventas por hora, próximos 7 días, farmacia, versión celular, inicio por rol, pedido sugerido en PDF | ADR-039 |

## 2. Criterio de salida

| # | Criterio | Evidencia |
|---|---|---|
| 1 | Compra a mano y desde el XML, con lotes y ubicaciones, y la mercancía queda vendible | `e2e/compras.py`, `e2e/compras_xml.py`; `test_compras.py`, `test_compras_xml.py` |
| 2 | Vende a crédito, recibe abonos en la caja y el arqueo cuadra | `e2e/creditos.py`; `test_creditos.py`, `test_tres_modos_credito.py` |
| 3 | Paga a un proveedor en dos abonos desde un banco y registra gastos desde caja y caja menor | `e2e/cartera.py`, `e2e/gastos.py`; `test_cartera.py`, `test_gastos.py` |
| 4 | Un lote a menos de 30 días se vende con −30 % automático y la línea dice por qué | `e2e/promociones.py` (lote L2309 a 12 días: «Liquidación por vencimiento −30 % ($2.070 menos)» y la regla guardada en la línea); `test_promociones.py::test_liquidacion_solo_al_lote_que_vence` |
| 5 | El tablero muestra ventas, vencimientos, pedido sugerido, pagos y cobros de la semana y al menos una alerta inteligente | `e2e/tablero.py` (venta del día, utilidad, efectivo, semáforo, pedido sugerido en PDF, «Piden Vitamina C y no hay»); `test_tablero.py` |
| 6 | Tablas nuevas con RLS y `test_esquema.py`; documentos confirmados de solo inserción | Las 26 tablas creadas en las migraciones de la fase tienen RLS forzado y entran solas en `test_esquema.py`; compras, pagos, abonos, gastos y sus anulaciones con trigger de solo inserción; maestras (proveedor, promoción, alerta…) con `_sin_borrado` |
| 7 | Pasan todas las pruebas automáticas y los recorridos | 298 pruebas y 21 recorridos en verde (2026-12-13) |

## 3. Pruebas del bloque 7

| Prueba | Evidencia |
|---|---|
| Los indicadores cuadran con las ventas de prueba | `test_tablero.py::test_indicadores_cuadran_con_las_ventas` (ventas, registradas, ticket, utilidad $600 de una venta con costo conocido, efectivo, ventas por hora); `e2e/tablero.py` ($6.900, utilidad $2.800, margen 40,6 %) |
| Sin `ver.costos` no llega la utilidad | `test_tablero.py::test_sin_ver_costos_no_viaja_la_utilidad` (ni utilidad, ni margen, ni valor a costo en el cuerpo) |
| Cada alerta inteligente se dispara por encima del umbral y no por debajo | Reglas puras en el umbral exacto: `test_mermas_suben_sobre_el_porcentaje`, `test_descuadres_repetidos`, `test_dejo_de_venderse`, `test_descuentos_y_anulaciones_anormales`, `test_ventas_perdidas_crecen`. Con datos sembrados en la base: `test_ventas_perdidas_avisa_sobre_el_umbral_y_lleva_su_estado` (4 no, 5 sí; vista, resuelta a mano, reabierta al crecer, resuelta por el sistema al subir el umbral) y `test_producto_que_dejo_de_venderse` |
| Recorrido `e2e/tablero.py` | En verde, con capturas `t01` a `t04` (escritorio, pedido sugerido, celular 390 px sin desborde, inicio de bodega) |
| `correr_todo` completo | 21 recorridos en verde |

## 4. Seguridad

| Tema | Estado |
|---|---|
| Aislamiento | Las rutas nuevas de la fase (compras, proveedores, clientes, créditos, cartera, gastos, promociones, tablero) entran en el recorrido de todas las rutas de `test_seguridad.py` con identificadores de la otra droguería (`alerta_id` incluido) |
| Visibilidad | Costos, márgenes y utilidad los quita la API (`Utils/visibilidad.py`) a quien no tiene `ver.costos` o `ver.utilidad`; el pedido para el proveedor (Excel y PDF) no lleva costos |
| Alertas | Las de dinero y facturación solo se muestran con su permiso; marcarlas exige `tablero.ver`, el permiso de la alerta y acceso a su sede, y queda en la auditoría |
| Dinero | `Idempotency-Key` en compras, pagos, abonos y gastos; supervisor en devolución al proveedor, crédito sobre el cupo, promoción bajo el costo y anulación de abonos y gastos |

## 5. Rendimiento

Medido con `backend/pruebas_carga.py` (6.000 productos, 20.000 lotes y 90 días de ventas: 13.575 ventas y 27.318 líneas; equipo de desarrollo):

| Caso | Mediana | p95 | Meta |
|---|---:|---:|---|
| Tablero | 83 ms | 115 ms | < 1 s [POR VERIFICAR] |
| Tablero recalculando las alertas (5 semanas de ventas) | 136 ms | 142 ms | < 1 s |
| Lotes y vencimientos (20.000 lotes) | 149 ms | 159 ms | — |
| Catálogo de la caja | 1.487 ms | 1.546 ms | < 3 s |
| Buscar por nombre / principio / código | 58–77 ms | 61–86 ms | < 200 ms |

## 6. Pendientes

| Tema | Dónde va |
|---|---|
| Probar el XML con 3 a 5 facturas reales de distribuidoras | Con una droguería piloto [POR VERIFICAR] |
| Retenciones en compras, verificaciones del contador (P-10) | Con el contador; hoy se guardan las del XML y se escriben a mano |
| Interés de créditos y tope de usura | Apagado y configurable [POR VERIFICAR] |
| Precio máximo regulado (RN-PRM-09) | [POR VERIFICAR] |
| Umbrales de las alertas inteligentes, margen mínimo de promociones, días de tratamiento crónico, soporte obligatorio de gastos, meta del tablero | Configurables; ajustar con los pilotos [POR VERIFICAR] |
| Alerta «Margen cae», notificaciones en tiempo real al dueño (§13.3) | [F2] |
| Alertas de certificado de firma y de temperatura; tarjeta de temperatura y SISMED; inicio del regente | Con el proveedor real de facturación (P-01) y la fase 4 |
| Las alertas se recalculan al abrir el tablero (no hay tarea nocturna) | Basta para el MVP; revisar si las notificaciones de [F2] lo piden |
| Conciliación bancaria, cupones, 2x1, combos | [F2] |
