# F2-03 · Cierre de la fase 2

> Plan: [F2-02](F2-02-plan-de-trabajo.md) · Facturación: [F2-00](F2-00-facturacion.md) · Flujos: [F2-01](F2-01-flujos-caja.md) · Decisiones: [21-decisiones.md](../21-decisiones.md) (ADR-025 a ADR-032)

Fecha de cierre: 2026-12-10. Estado: **los seis bloques del plan están hechos y en verde**, con los pendientes de la sección 6.

Totales: **214 pruebas automáticas** (`backend/tests`) y **13 recorridos de interfaz** (`e2e/correr_todo.py`), todos en verde.

## 1. Lo que entrega la fase

| Bloque | Qué quedó | ADR |
|---|---|---|
| 1 · Venta y dinero en el servidor | Turnos con base y arqueo por método, métodos de pago, tablas de facturación con RLS, `elegir_tipo_documento` como único punto de decisión, precios con cantidades mixtas, `/venta/finalizar` en una transacción, ventas abiertas, comprobante público | ADR-025 |
| 2 · Pantalla de caja y cobro | Caja de escritorio (bocetos 01 a 03 y 05): catálogo local, prefijos, lector por ráfaga sin escaneos perdidos, FEFO simulado, cobro con pago mixto, QR, impresión, F6 | ADR-026 |
| 3 · Cliente, fórmula, espera y turnos | Cliente F4 (boceto 07), descuento por línea, código no encontrado, venta perdida, F3; fórmula médica y controlados cifrados (boceto 06); módulo Turnos y arqueos (boceto 17) | ADR-027, 028, 029 |
| 4 · Devoluciones y anulaciones | Devolución (boceto 08) al mismo lote o como merma, reembolso proporcional, documento según el original; anulación del turno con supervisor | ADR-030 |
| 5 · Facturación electrónica | Conector con proveedor simulado, cola con reintentos y contingencia de 48 h, numeración DIAN, cambio de modo con 2FA, declaración de régimen y tope de no obligados, Configuración → Facturación, página pública `/c/{token}` | ADR-031 |
| 6 · Tablet, sin internet y cierre | PWA (service worker y copia del catálogo en IndexedDB), cola de ventas sin conexión con números por bloques, caja en tablet (boceto 04), pruebas de cierre | ADR-032 |

## 2. Pruebas de extremo a extremo de F2-01 §12

| # | Prueba | Evidencia |
|---|---|---|
| 1 | Venta solo con escáner, repetido agrupado, efectivo con billetes; cambio, FEFO y documento | Recorrido `e2e/caja.py`; `test_caja.py::test_venta_completa_en_modo_basico` |
| 2 | Prefijos `5u` y `2b` que abren una caja | `e2e/caja.py` (revisa en la base que sale del lote que vence primero); `test_caja.py::test_caja_completa_y_lote_elegido` |
| 3 | Pago mixto Nequi + tarjeta + efectivo con cambio | `e2e/caja.py`; `test_caja.py::test_validaciones_del_cobro` |
| 4 | Cruza 5 UVT en POS: la cabecera dice factura y exige datos del cliente | `e2e/caja_cliente.py`; `test_caja_clientes.py::test_cruzar_el_tope_pos_exige_los_datos_del_cliente` |
| 5 | Venta con fórmula: F8 abre la fórmula y luego el cobro | `e2e/caja_formula.py`; `test_caja_formulas.py::test_venta_con_formula_y_controlado` |
| 6 | Controlado incompleto: el cobro no se habilita | `e2e/caja_formula.py`, `e2e/caja.py`; `test_caja_formulas.py::test_sin_formula_no_se_cobra`, `::test_validaciones_de_la_formula` |
| 7 | Cliente con lista de precios: los precios se recalculan | `e2e/caja_cliente.py`; `test_caja_clientes.py::test_lista_del_cliente_y_cliente_en_el_comprobante` |
| 8 | Venta en espera, otra venta, retomar la primera | `e2e/caja.py`; `test_caja.py::test_ventas_abiertas_en_espera` |
| 9 | Devolución parcial apta al mismo lote; no apta a merma | `e2e/devolucion.py`; `test_devoluciones.py::test_devolucion_parcial_apto_y_no_apto` |
| 10 | Anulación con supervisor; autoautorización rechazada | `e2e/devolucion.py`; `test_devoluciones.py::test_anulacion_con_supervisor` |
| 11 | Sin internet: 3 ventas, reconexión, sincronización en orden y sin duplicados | `e2e/sin_conexion.py` (incluye recargar la página sin internet); `test_sin_conexion.py::test_bloque_reservado_y_ventas_en_orden_sin_duplicados` |
| 12 | Dos cajas vendiendo la última unidad: una finaliza, la otra recibe el mensaje | `test_sin_conexion.py::test_dos_cajas_la_ultima_unidad` (dos cajas a la vez, una 201 y otra 409 con el mensaje de §11); `e2e/sin_conexion.py` (la caja muestra el mensaje y los equivalentes) |
| 13 | La suite en tablet 1280 × 800 táctil | `e2e/tablet.py`: tocar para ver el detalle, presentación con precio, − / +, teclado numérico, deslizar para quitar, menú ⋯, ventana que sube desde abajo, cobro táctil con comprobante digital. **Parcial:** no repite en tablet las 12 pruebas anteriores una por una (sección 6) |
| 14 | Pruebas 1, 3, 9 y 11 en los 3 modos con inventario y caja idénticos | `test_tres_modos.py::test_venta_devolucion_y_sin_conexion_iguales_en_los_tres_modos` y `test_caja.py::test_mismos_efectos_en_los_tres_modos` (en el servidor; el recorrido `e2e/facturacion.py` cubre la caja en POS electrónico) |

## 3. Pruebas obligatorias de F2-00 §14

| # | Prueba | Evidencia |
|---|---|---|
| 1 | Mismos efectos en los 3 modos | `test_caja.py::test_mismos_efectos_en_los_tres_modos`, `test_tres_modos.py` |
| 2 | `elegir_tipo_documento` en el tope ± 1, con y sin "pide factura" (Hypothesis) | `test_caja.py::test_tipo_de_documento_en_el_tope`, `::test_tipo_de_documento_propiedades` |
| 3 | Básico: nada dice "factura" salvo la leyenda obligatoria | `test_caja.py::test_venta_completa_en_modo_basico`; `e2e/caja.py` (tiquete con la leyenda) |
| 4 | Proveedor caído: contingencia, reintento y validado | `test_facturacion.py::test_proveedor_caido_contingencia_y_reintento`; `e2e/facturacion.py` |
| 5 | Alerta de contingencia por horas | `test_facturacion.py::test_proveedor_caido_contingencia_y_reintento` (alarma con menos de 6 h) |
| 6 | Rechazo sin tocar venta ni inventario; reenvío validado | `test_facturacion.py::test_rechazo_reenvio_e_idempotencia` |
| 7 | Idempotencia con el proveedor | `test_facturacion.py::test_rechazo_reenvio_e_idempotencia` |
| 8 | Concurrencia de numeración | `test_facturacion.py::test_numeracion_concurrente` (10 a la vez), `test_caja.py::test_numeracion_concurrente_nunca_repite` |
| 9 | Rango agotado o vencido: la caja no se bloquea | `test_facturacion.py::test_rango_agotado_no_bloquea_la_caja` |
| 10 | Devolución en cada modo con el documento correcto | `test_devoluciones.py::test_documento_segun_el_modo`, `test_tres_modos.py` |
| 11 | Cambio de modo con 2FA, requisitos, motivo, auditoría; sin tocar lo anterior | `test_facturacion.py::test_configurar_proveedor_y_cambiar_a_pos`, `::test_volver_a_basico_con_declaracion_y_tope`; `e2e/facturacion.py` |
| 12 | Alerta de tope de no obligados al 80 % y 100 % sin bloquear | `test_facturacion.py::test_volver_a_basico_con_declaracion_y_tope` |
| 13 | RLS de documentos, numeraciones y configuración | `test_facturacion.py::test_rls_facturacion`; `test_esquema.py` (todas las tablas con `empresa_id`, también las nuevas) |
| 14 | Las credenciales nunca salen en la API ni en la auditoría | `test_facturacion.py::test_configurar_proveedor_y_cambiar_a_pos` |

## 4. Seguridad

| Tema | Estado |
|---|---|
| Aislamiento | Las 23 tablas nuevas de la fase tienen RLS forzado y entran solas en `test_esquema.py` y en el recorrido de todas las rutas de `test_seguridad.py` |
| Datos sensibles (RG-18) | Paciente y recetario cifrados en la aplicación con huella HMAC para buscar; foto cifrada fuera de `/media`; consultar exige `ver.datos_sensibles` y queda auditado; la caja no guarda fórmulas en el navegador ni las vende sin conexión |
| Credenciales del proveedor | Cifradas; nunca vuelven en una respuesta ni en la auditoría |
| Dinero e inventario | Venta, líneas, pagos, movimientos, arqueos, devoluciones y fórmulas de solo inserción por trigger; `Idempotency-Key` en cobrar, devolver, anular y en la cola sin conexión |
| Supervisor | Descuento sobre el tope, abrir cajón, diferencia de arqueo, devolución y anulación; nadie se autoriza a sí mismo |
| Sesión sin conexión | Solo en terminales verificadas, sin token, vence a las 12 h; al volver la red se renueva la sesión real antes de enviar la cola |

## 5. Rendimiento (09-caja §9.16)

Medido con `backend/pruebas_carga.py` (6.000 productos, 12.000 presentaciones, 20.000 lotes; equipo de desarrollo):

| Caso | Mediana | p95 | Meta |
|---|---:|---:|---|
| Catálogo de la caja (lo que descarga al abrir) | 1.437 ms | 1.569 ms | < 3 s |
| Buscar por nombre / principio / código | 65–92 ms | 67–97 ms | < 200 ms |
| Escanear (resolver código) | 13 ms | 15 ms | — |

La medición encontró que el catálogo tardaba 2,2 s porque la respuesta se convertía a JSON valor por valor (`jsonable_encoder`); ahora usa una salida directa. En la caja, buscar y escanear son locales (sin ir al servidor) y la venta de 3 productos se recorre en los e2e en pocos segundos.

## 6. Pendientes que pasan a la siguiente fase

| Pendiente | Motivo | Dónde |
|---|---|---|
| Primer proveedor real de facturación electrónica | Decisión P-01; todo corre contra el simulado detrás del conector | ADR-031 |
| Identificación de consumidor final, nombre de la nota de ajuste POS, rango propio para las notas, reglas de contingencia y saltos de numeración | Verificar con contador y anexo técnico (P-10) | ADR-031, ADR-032 |
| Normativa de fórmula y controlados (campos del recetario, antigüedad, devolución de controlados) | P-03 | ADR-028, ADR-030 |
| Venta a crédito, saldo a favor, abono a crédito y "Hacer venta con el saldo" | Módulos Créditos y Cartera | ADR-030 |
| Promociones y cupones | Motor propio (doc 12) | F2-02 |
| Descuento al total de la venta; anular un cierre de turno (RN-TUR-06) | No entraron en el bloque 3 | ADR-027, ADR-029 |
| Pantallas completas de Clientes (11-01) y Controlados (11-10) | Módulos de la fase siguiente | ADR-027, ADR-028 |
| Municipios DIVIPOLA para la factura | Con el proveedor real | ADR-027 |
| Impresora en la nube y visor de cliente para tablet | Marcados [F2] en 09-caja | 09-caja §9.13 |
| Las 12 pruebas de F2-01 §12 repetidas una por una en tablet | Hoy `e2e/tablet.py` cubre la interacción táctil y el cobro; el resto comparte el mismo código de la caja | §2, prueba 13 |
| QR impreso en el tiquete hecho sin conexión | El QR se genera en el servidor; sin conexión el tiquete lleva el enlace escrito | ADR-032 |
| Heredados de la fase 1: WebAuthn, módulo de alertas, consola de soporte, P-06, Redis/S3, `VITE_SOPORTE_URL` | — | F1-06 |
