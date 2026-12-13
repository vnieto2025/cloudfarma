# F3-01 · Plan de trabajo de la fase 3: operación

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Roadmap: [20-roadmap.md](../20-roadmap.md) · Alcance: [03-alcance-por-fases.md](../03-alcance-por-fases.md) · Pendientes de la fase 2: [F2-03 §6](../fase-2/F2-03-cierre-de-fase.md) · Bocetos: [bocetos/](../bocetos/README.md)

Plan propuesto por desarrollo (2026-12-10), en el mismo formato que [F1-05](../fase-1/F1-05-plan-de-trabajo.md) y [F2-02](../fase-2/F2-02-plan-de-trabajo.md). Cada bloque termina con pruebas automáticas, recorridos de interfaz y commit.

**Meta de la fase (roadmap, fase 3 «Operación MVP»):** se puede operar una droguería completa. Entra mercancía por compras (a mano o desde el XML del proveedor), se vende de contado y a crédito, se pagan proveedores y gastos, lo próximo a vencer se liquida solo y el administrador ve todo en el tablero.

A diferencia de la fase 2, no hay documentos de flujos detallados (F2-00, F2-01). Las reglas salen de los documentos de cada módulo y de sus bocetos. Lo que esos documentos no dicen se resuelve al empezar cada bloque, se registra como ADR y, si es normativo, queda configurable y marcado [POR VERIFICAR] (sección «Decisiones»).

## Bloque 1 · Proveedores y compras (factura directa)

**Estado: listo (2026-12-10).** Decisiones en ADR-033; pruebas en `backend/tests/test_compras.py` y el recorrido `e2e/compras.py`.

Documento: [11-04 Compras](../modulos/11-04-compras.md) · Boceto 14.

| # | Tarea |
|---|---|
| 1.1 | Maestro de **proveedores** (`proveedor`): NIT con dígito de verificación, nombre, contacto, plazo en días, descuento por pronto pago. Se inactivan, no se borran |
| 1.2 | Tablas `compra` y `compra_linea` con RLS. La compra confirmada es de solo inserción (RN-COM-03), con triggers como `devolucion` |
| 1.3 | Registro en la **presentación en que llega** (10 cajas x50 → 500 u) y conversión a unidades mínimas (RN-COM-01). Lote y vencimiento obligatorios si el producto maneja lote (RN-COM-02). El lote se crea o se reutiliza si ya existe con el mismo número y vencimiento |
| 1.4 | Borrador de compra guardado en el servidor, como las ventas abiertas, para registrar una factura larga en varias sesiones |
| 1.5 | **Confirmar recepción** en una transacción con idempotencia: movimientos `compra` por lote y ubicación, costo promedio actualizado, historial de costo |
| 1.6 | Avisos del panel: productos sin lote, **variación de costo** frente a la última compra (umbral en `parametro`, RN-COM-04) con opción de actualizar el precio de venta, y refrigerados con «verificar cadena de frío» |
| 1.7 | Forma de pago: contado o crédito a X días (el vencimiento sale del plazo del proveedor). La compra a crédito deja la cuenta por pagar lista para el bloque 4 (RN-COM-05) |
| 1.8 | **Devolución al proveedor**: sale del mismo lote y ubicación, con motivo y movimiento `devolucion_proveedor` (ya existe el tipo). Si la compra era a crédito, rebaja la cuenta por pagar |
| 1.9 | Pantalla **Compras** (boceto 14): lista con filtros, compra en registro, panel de resumen, *Imprimir etiquetas de lo recibido* (reutiliza `EtiquetasImpresion`) y *Confirmar recepción* |

**Pruebas:**
- Una compra de 10 cajas x50 suma 500 u al lote y la ubicación correctos.
- No se confirma una compra sin lote en un producto con lote.
- La compra confirmada no se edita (UPDATE y DELETE fallan).
- Reenviar la misma clave de idempotencia no duplica la compra.
- El costo promedio y el kardex quedan bien.
- Una devolución al proveedor de un lote ya vendido en parte no deja existencia negativa.
- Recorrido `e2e/compras.py`.

## Bloque 2 · Importar XML y sugerencia de compra

Documento: [11-04](../modulos/11-04-compras.md), flujos 2 y 4.

**Estado: listo (2026-12-10).** Decisiones en ADR-034; pruebas en `backend/tests/test_compras_xml.py` y el recorrido `e2e/compras_xml.py`. El pedido sugerido se exporta a Excel y se comparte por WhatsApp desde Compras; el PDF y el acceso desde el tablero pasan al bloque 7. Falta probar con XML reales de las distribuidoras [POR VERIFICAR].

| # | Tarea |
|---|---|
| 2.1 | Lector de la **factura electrónica del proveedor**: `AttachedDocument` con la `Invoice` UBL 2.1 embebida, o la `Invoice` sola. Lee proveedor (NIT), número, CUFE, fecha, vencimiento, líneas (código, descripción, cantidad, valor) e impuestos. El XML se valida como dato no confiable (sin entidades externas) |
| 2.2 | La misma factura (CUFE o proveedor + número) no se importa dos veces |
| 2.3 | **Relación de productos**: por código de barras, luego por el código del proveedor ya recordado (`producto_proveedor`: proveedor, código del proveedor, presentación), y si no, el usuario lo relaciona una vez y queda guardado para ese proveedor |
| 2.4 | La compra importada abre el mismo formulario del bloque 1 con el banner verde; el usuario completa lote, vencimiento y ubicación donde falte |
| 2.5 | Proveedor nuevo: si el NIT del XML no existe, se ofrece crearlo con los datos del XML |
| 2.6 | **Sugerencia de compra** (mínimo y máximo): productos bajo el mínimo, cantidad para llegar al máximo **redondeada a la presentación de compra**, sumando las ventas perdidas de los últimos N días (parámetro). Filtro por proveedor habitual (el de la última compra) |
| 2.7 | *Armar pedido sugerido* desde el tablero y desde Compras: lista editable que se exporta a Excel o PDF y se comparte por enlace de WhatsApp. Las órdenes de compra con recepción parcial son [F2] y no entran |

**Pruebas:**
- XML de muestra de al menos 3 formatos (factura sola, `AttachedDocument`, con descuentos e IVA mixto).
- Un XML con entidad externa se rechaza.
- La misma factura importada dos veces se rechaza.
- El código recordado se relaciona solo en la segunda importación.
- La sugerencia redondea 37 u a 1 caja x50.
- Recorrido `e2e/compras_xml.py`.

## Bloque 3 · Clientes y créditos

Documentos: [11-01 Clientes](../modulos/11-01-clientes.md), [11-02 Créditos](../modulos/11-02-creditos.md) · Bocetos 11 y 12.

**Estado: listo (2026-12-11).** Decisiones en ADR-035; pruebas en `backend/tests/test_creditos.py` y `backend/tests/test_tres_modos_credito.py`, y los recorridos `e2e/clientes.py` y `e2e/creditos.py`. El interés de los créditos queda apagado y configurable hasta verificar el tope de usura [POR VERIFICAR].

| # | Tarea |
|---|---|
| 3.1 | Pantalla **Clientes** (boceto 11): filtros, indicadores, tabla con documento y teléfono enmascarados, panel con autorizaciones con fecha, últimas compras y el aviso de historial de fórmulas restringido (RN-CLI-03, auditado). *Importar* desde Excel con reporte de errores, como productos |
| 3.2 | **Tipos de cliente** (público general, adulto mayor, convenio empresa, mayorista) con su lista de precios por defecto (RN-CLI-04) |
| 3.3 | Tablas `credito`, `cuota` y `abono` con RLS. El abono es de solo inserción y se anula con otro registro y motivo (RN-CRE-03) |
| 3.4 | **Venta a crédito** en el cobro: se habilita el botón Crédito. Exige cliente identificado y cupo; superar el cupo pide supervisor (RN-CRE-04). Plan en cuotas (número y periodicidad) o abonos libres. Interés opcional, apagado por defecto (ver Decisiones). El crédito nace de la venta (RN-CRE-01) y la venta sigue facturándose igual en los 3 modos |
| 3.5 | **Abonos**: desde la caja (entra como movimiento de caja del turno) y desde el módulo, con medio de pago. Comprobante del abono imprimible y por enlace |
| 3.6 | **Saldo a favor**: la devolución puede reembolsar como saldo a favor o como abono a un crédito (se habilitan los botones de la ventana de devolución). *Hacer venta con el saldo* lo usa como medio de pago |
| 3.7 | Pantalla **Créditos** (boceto 12): filtros (al día, vencen esta semana, en mora, pagados), indicadores, panel con plan de cuotas y abonos, *Registrar abono* y *Recordatorio por WhatsApp* por enlace `wa.me` (la API oficial es [F2]) |
| 3.8 | Venta a crédito **sin conexión**: no se permite, porque el cupo se valida en el servidor. Mismo criterio que las fórmulas en ADR-032 |

**Pruebas:**
- El saldo del crédito es siempre la venta menos los abonos válidos.
- Anular un abono no lo borra.
- Superar el cupo sin supervisor da 403 `REQUIERE_SUPERVISOR`.
- El abono en caja cuadra en el arqueo.
- La devolución a saldo a favor y la venta con el saldo dejan el saldo en cero.
- Venta a crédito en los 3 modos: mismos movimientos de inventario.
- El cajero sin permiso no ve el historial de fórmulas.
- Recorridos `e2e/clientes.py` y `e2e/creditos.py`.

## Bloque 4 · Cartera y bancos

Documento: [11-09 Cartera y pagos](../modulos/11-09-cartera-y-pagos.md) · Boceto 19.

**Estado: listo (2026-12-11).** Decisiones en ADR-036; pruebas en `backend/tests/test_cartera.py` y el recorrido `e2e/cartera.py`. La conciliación bancaria sigue en [F2].

| # | Tarea |
|---|---|
| 4.1 | `cuenta_por_pagar` creada al confirmar una compra a crédito (RN-CAR-01), con vencimiento y estado (pendiente, abono parcial, vence en X días, en mora, pagada) |
| 4.2 | `pago_proveedor` de solo inserción: valor, cuenta de origen, soporte (foto o PDF, privado como las fórmulas) y anulación con motivo. Pagos parciales permitidos (RN-CAR-02). Descuento por pronto pago si se paga dentro del plazo del proveedor |
| 4.3 | **Cuentas bancarias** (`cuenta_bancaria`): el saldo sale de sus movimientos, como la existencia; no es un número editable. Saldo inicial con motivo |
| 4.4 | Pantalla **Cartera y pagos** (boceto 19) con tres pestañas: *Por pagar a proveedores*, *Por cobrar a clientes* (los créditos del bloque 3 por cliente y antigüedad) y *Bancos* (saldos y movimientos). La conciliación bancaria es [F2] |
| 4.5 | Exportar la cartera por pagar y por cobrar a Excel para el contador |

**Pruebas:**
- La compra a crédito crea su cuenta por pagar.
- Dos pagos parciales la dejan pagada.
- Anular un pago reabre el saldo.
- El saldo del banco es la suma de sus movimientos.
- Un pago desde una cuenta sin saldo se permite con aviso (el banco real puede tener sobregiro).
- Recorrido `e2e/cartera.py`.

## Bloque 5 · Gastos, caja menor y pendientes de caja

Documentos: [11-08 Gastos](../modulos/11-08-gastos.md), [11-07 Turnos](../modulos/11-07-turnos-y-arqueos.md) · Boceto 18.

**Estado: listo (2026-12-12).** Decisiones en ADR-037; pruebas en `backend/tests/test_gastos.py` (y los casos compartidos del reparto en `backend/tests/casos_precios.json`) y el recorrido `e2e/gastos.py`. El valor desde el que el soporte es obligatorio ($100.000 por defecto) es configurable [POR VERIFICAR con el contador].

| # | Tarea |
|---|---|
| 5.1 | **Categorías de gasto** por empresa, con unas iniciales (arriendo, servicios, nómina, transporte, aseo, otros) que se pueden inactivar |
| 5.2 | `gasto` de solo inserción, con anulación por motivo. Pagado desde **caja** (movimiento de caja del turno abierto que se descuenta en el cierre, RN-GAS-01), desde **caja menor** o desde **banco** (movimiento de la cuenta del bloque 4) |
| 5.3 | **Caja menor** por sede: fondo, gastado, saldo y *Reembolsar caja menor* (sale de caja o de banco) |
| 5.4 | **Soporte** (foto o PDF) recomendado y obligatorio sobre un valor configurable (RN-GAS-02). Desde la caja, el cajero registra el gasto con la cámara de la tablet o un archivo |
| 5.5 | Pantalla **Gastos** (boceto 18): filtros, indicadores, tabla, gráfico de gastos por categoría y panel de caja menor |
| 5.6 | Pendiente de la fase 2: **anular un cierre de turno** (RN-TUR-06), solo el administrador, con motivo y 2FA. El turno vuelve a quedar por cerrar y el cierre anulado queda en el historial |
| 5.7 | Pendiente de la fase 2: **descuento al total** de la venta, repartido entre las líneas para que el documento electrónico y la devolución proporcional sigan funcionando. Con el mismo supervisor y motivo que el descuento por línea |

**Pruebas:**
- El gasto pagado desde caja baja el efectivo esperado del cierre.
- Sobre el valor configurado no se guarda sin soporte.
- La caja menor cuadra fondo = gastado + saldo.
- Anular un cierre sin ser administrador falla.
- El descuento al total se reparte sin perder pesos (la suma de las líneas da el total exacto).
- La devolución de una venta con descuento al total reembolsa lo proporcional.
- Recorrido `e2e/gastos.py`.

## Bloque 6 · Promociones básicas y liquidación por vencimiento

Documentos: [12 Promociones](../12-promociones.md) §12.5 [MVP], [11-05 Lotes](../modulos/11-05-lotes-y-vencimientos.md) · Boceto 15 (panel de liquidación).

**Estado: listo (2026-12-13).** Decisiones en ADR-038; pruebas en `backend/tests/test_promociones.py` (con propiedades de Hypothesis que comparan el motor de la caja y el del servidor, y casos compartidos de precio en `backend/tests/casos_precios.json`) y el recorrido `e2e/promociones.py`. La liquidación se activa por droguería desde Lotes con las reglas sugeridas. El margen mínimo (0 % por defecto) y los días de un tratamiento crónico (30) son configurables [POR VERIFICAR con el regente].

| # | Tarea |
|---|---|
| 6.1 | Tabla `promocion` (alcance, condiciones, efecto, vigencia, prioridad, estado) con RLS. Una promoción no se borra; se termina |
| 6.2 | **Motor** en el servidor, con el mismo cálculo en la caja (como los precios de F2-00): descuento % o precio especial por producto, laboratorio, categoría o población, vigencia por fechas, días y horas, y sedes. Gana la mejor para el cliente y no se acumulan, salvo las acumulables (RN-PRM-01) |
| 6.3 | **Piso de precio**: ninguna regla baja del costo ni del margen mínimo sin autorización (RN-PRM-02). Controlados excluidos por defecto (RN-PRM-03) |
| 6.4 | **Liquidación automática por lote**, escalonada (90 días −10 %, 60 −20 %, 30 −30 %, configurable), solo sobre el lote que cumple (RN-LOT-04, RN-PRM-05). La caja ofrece primero ese lote si es el FEFO. Advertencia, no bloqueo, para crónicos (RN-PRM-06) |
| 6.5 | **Trazabilidad**: cada línea de venta guarda la regla aplicada y el descuento va al documento electrónico (RN-PRM-04). La devolución respeta el precio cobrado |
| 6.6 | Caja: precio tachado y línea de promociones del boceto. Sin conexión, las promociones vigentes viajan con el catálogo local y el servidor respeta lo cobrado (ADR-032) |
| 6.7 | Pantalla **Promociones** con plantillas (*Liquidar próximos a vencer*, *Descuento por laboratorio*, *Promo de temporada*, *Día o franja horaria*), lista con estado y resultados. Panel **Liquidación automática** en Lotes (boceto 15) con reglas y resultados del mes |
| 6.8 | Fuera: cupones, 2x1, combos, topes, simulador y monedero son [F2] (§12.5) |

**Pruebas:**
- Dos promociones sobre el mismo producto: gana la mejor.
- La liquidación aplica solo al lote que vence y no al producto.
- Un controlado no recibe promoción.
- Una regla bajo el costo pide autorización.
- El mismo precio sale en la caja y en el servidor, con propiedades (Hypothesis) como en el bloque 1 de la fase 2.
- La línea guarda la regla aplicada.
- Recorrido `e2e/promociones.py`.

## Bloque 7 · Tablero, alertas básicas y cierre de fase

Documentos: [10 Tablero](../10-tablero.md), [13 Alertas](../13-alertas-y-auditoria.md) §13.1 y §13.2 · Boceto 09.

**Estado: listo (2026-12-13).** Decisiones en ADR-039; pruebas en `backend/tests/test_tablero.py` y el recorrido `e2e/tablero.py`; carga en `backend/pruebas_carga.py`. Cierre de la fase en [F3-02](F3-02-cierre-de-fase.md). Los umbrales de «Para revisar esta semana» son configurables [POR VERIFICAR con las droguerías piloto].

| # | Tarea |
|---|---|
| 7.1 | **Indicadores**: ventas hoy (contra el mismo día de la semana pasada), utilidad bruta y margen (solo con `ver.costos`; si faltan costos, la tarjeta explica por qué), ventas registradas y ticket promedio, efectivo esperado en caja |
| 7.2 | Tarjetas: **Vencimientos** (semáforo y lotes urgentes con *Liquidar*), **Inventario que pide acción** (agotados, bajo el mínimo, ventas perdidas de 7 días, *Armar pedido sugerido*), **Ventas por hora** y **Próximos 7 días** (pagos a proveedores, cobros a clientes, registros INVIMA y numeraciones por vencer). El aviso DIAN ya existe |
| 7.3 | Tabla `alerta` y **alertas operativas** (§13.1) con su estado (nueva, vista, resuelta). Es el «módulo de alertas» que quedó pendiente de la fase 1 |
| 7.4 | **Para revisar esta semana** (§13.2, básicas): mermas por vencimiento que suben, descuadres repetidos, producto que dejó de venderse, descuentos o anulaciones anormales y ventas perdidas que crecen, comparando contra el promedio de 4 semanas. Umbrales en `parametro` |
| 7.5 | **Inicio por rol** (§10.3): cajero directo a la caja, bodega con compras por recibir y lotes por ubicar, contador con exportes. El inicio del regente se completa en la fase 4 con controlados y temperatura |
| 7.6 | La tarjeta *Farmacia y cumplimiento* muestra solo lo que ya existe (productos sin INVIMA, controlados dispensados) y deja el espacio de temperatura y SISMED para la fase 4 |
| 7.7 | Versión celular del tablero: una columna con indicadores y alertas |
| 7.8 | *Armar pedido sugerido* abre desde el tablero el mismo diálogo de Compras (bloque 2) y suma la exportación a **PDF** |
| 7.9 | **Cierre de fase**: F3-02 con la evidencia de cada bloque, revisión de seguridad (las rutas nuevas entran en `test_seguridad.py`), carga (tablero con 6.000 productos y 90 días de ventas, meta de [19-requisitos](../19-requisitos-no-funcionales.md)) y pendientes |

**Pruebas:**
- Los indicadores cuadran con las ventas de prueba.
- Sin `ver.costos` no llega la utilidad.
- Cada alerta inteligente se dispara con datos sembrados por encima del umbral y no se dispara por debajo.
- Recorrido `e2e/tablero.py`.
- `correr_todo` completo en verde.

## Criterio de salida de la fase

1. Una droguería registra una compra a mano y otra desde el XML, con lotes y ubicaciones, y la mercancía queda vendible.
2. Vende a crédito, recibe abonos en la caja y el arqueo cuadra.
3. Paga a un proveedor en dos abonos desde un banco y registra gastos desde caja y caja menor.
4. Un lote a 25 días de vencer se vende con −30 % automático y la línea dice por qué.
5. El tablero muestra ventas, vencimientos, pedido sugerido, pagos y cobros de la semana y al menos una alerta inteligente.
6. Todas las tablas nuevas tienen RLS y pasan `test_esquema.py`. Los documentos confirmados son de solo inserción.
7. Pasan todas las pruebas automáticas y los recorridos de interfaz.

## Decisiones

Se resuelven al empezar el bloque. Lo marcado [POR VERIFICAR] queda configurable y no se inventa.

| Tema | Propuesta de desarrollo | Bloque |
|---|---|---|
| Retenciones en compras (retefuente, reteICA, reteIVA) | [POR VERIFICAR] con el contador. Se guardan las que trae el XML y se escriben a mano; el sistema no las calcula | 1, 2 |
| XML reales de proveedores colombianos | Se construye con el anexo técnico UBL 2.1. Hacen falta 3 a 5 XML reales de distribuidores (por ejemplo, de una droguería piloto) para probar | 2 |
| Interés en créditos | Apagado por defecto. Si se activa, la tasa se escribe a mano y el sistema no valida contra la tasa de usura [POR VERIFICAR] | 3 |
| Precio máximo regulado (RN-PRM-09) | [POR VERIFICAR]. Campo opcional en el producto; si existe, ninguna promoción ni lista lo supera | 6 |
| Ubicación de Promociones en el menú (P-07) | Grupo **Vender**, como recomienda P-07 | 6 |
| Proveedor real de facturación (P-01) y verificaciones del contador (P-10) | No bloquean la fase; se sigue con el conector simulado. Deben estar resueltos antes del piloto (fase 4) | — |

## Fuera de esta fase

| Tema | Dónde va |
|---|---|
| Controlados (pantalla y libro), temperatura, SISMED y reportes esenciales | Fase 4 «Farmacia MVP», con la normativa P-03 |
| Las 12 pruebas de F2-01 §12 repetidas en tablet | Fase 4 (el roadmap pone la caja en tablet en esa fase) |
| WebAuthn, consola de soporte, Redis y S3, `VITE_SOPORTE_URL` | Antes del piloto (fase 4): preparación para producción |
| Municipios DIVIPOLA | Con el proveedor real de facturación |
| Órdenes de compra, conciliación bancaria, cupones, fidelización, impresora en la nube, visor de cliente, WhatsApp por API | [F2] del producto (roadmap, fase 5) |
| QR impreso en el tiquete hecho sin conexión | Se revisa con la impresión en la nube |
