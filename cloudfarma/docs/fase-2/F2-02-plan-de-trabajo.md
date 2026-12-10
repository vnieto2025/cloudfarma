# F2-02 · Plan de trabajo de la fase 2

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Facturación: [F2-00](F2-00-facturacion.md) · Flujos: [F2-01](F2-01-flujos-caja.md) · Caja: [09-caja.md](../09-caja.md) · Bocetos: [bocetos/](../bocetos/README.md)

Plan propuesto por desarrollo (2026-12-06) a partir de F2-00 y F2-01, en el mismo formato que [F1-05](../fase-1/F1-05-plan-de-trabajo.md). Cada bloque termina con pruebas automáticas, recorridos de interfaz y commit.

## Bloque 1 · Venta y dinero en el servidor

**Estado: listo (2026-12-06).** Decisiones en ADR-025; pruebas en `backend/tests/test_caja.py` (F2-00 §14.1, §14.2, §14.3, §14.8 y §14.13).

| # | Tarea |
|---|---|
| 1.1 | Métodos de pago de la empresa (Configuración → Métodos de pago) con tipo, referencia obligatoria y conteo manual |
| 1.2 | Turnos: abrir (base, terminal verificada), movimientos de efectivo (ingreso, retiro, abrir cajón con supervisor), cerrar con arqueo por método (ciego configurable) |
| 1.3 | Tablas de facturación de F2-00 §11 (`config_facturacion`, `numeracion`, `documento_venta`, `envio_documento`, `historial_modo_facturacion`, `declaracion_regimen`) con RLS; modo **Básico** por defecto y numeración interna por sede |
| 1.4 | `elegir_tipo_documento` como **único punto de decisión** (prueba de propiedades con Hypothesis en los 3 modos) y `documento-previsto` para la caja |
| 1.5 | Precios de la venta: presentación, lista de precios, **cantidades mixtas** (optimizar / unidad), descuentos con supervisor; mismo cálculo en el servidor y en la caja |
| 1.6 | `registrar_venta` en **una transacción**: idempotencia, recálculo de totales, salida con bloqueo (FEFO, cajas abiertas, lote elegido), pagos y cambio, movimiento de caja, `documento_venta` pendiente / comprobante interno emitido |
| 1.7 | Ventas abiertas en el servidor (borrador y en espera) para recuperarlas |
| 1.8 | Comprobante público `/c/{token}` y tiquete imprimible con las leyendas de cada modo (en Básico nunca dice "factura") |
| 1.9 | Prueba obligatoria F2-00 §14.1: la misma venta produce **los mismos** movimientos de inventario y caja en los 3 modos |

## Bloque 2 · Pantalla de caja (escritorio) y cobro

**Estado: listo (2026-12-06).** Decisiones en ADR-026; pruebas en `backend/tests/test_caja_pantalla.py` y el recorrido `e2e/caja.py` (F2-01 §12 pruebas 1, 2, 3, 6 y 8 en modo Básico). Se adelantaron las ventas en espera (F6) del bloque 3.

Boceto 01–03 (caja) y 05 (cobro): barra superior, catálogo con búsqueda local, prefijos (`5u`, `2b`, `1c`, `6*`), vistas lista e íconos, detalle con ubicación y lotes, venta con selector de presentación y lote, tope de 5 UVT en vivo, atajos de teclado, escaneo por ráfaga sin escaneos perdidos, ventana de cobro con pago mixto, billetes, exacto (F9), cambio y canal del comprobante; impresión por navegador y QR.

## Bloque 3 · Cliente, fórmula, ventas en espera y turnos

**Primera parte lista (2026-12-06):** cliente F4, descuento manual por línea, código no encontrado, venta perdida y F3 (ADR-027; pruebas en `backend/tests/test_caja_clientes.py` y el recorrido `e2e/caja_cliente.py`, F2-01 §12 pruebas 4 y 7). **Segunda parte lista (2026-12-06):** fórmula médica y controlados (ADR-028; `backend/tests/test_caja_formulas.py` y `e2e/caja_formula.py`, F2-01 §12 pruebas 5 y 6). **Tercera parte lista (2026-12-06):** módulo Turnos y arqueos y cierre desde la caja (ADR-029; `backend/tests/test_turnos_modulo.py` y `e2e/turnos.py`). **Bloque 3 listo.**

Ventana Cliente (boceto 07) con listas de precios y campos según el documento; ventana Fórmula médica y controlados (boceto 06) con directorio de médicos y foto (dato sensible); ~~ventas en espera (F6)~~ (hecho en el bloque 2); descuento manual por línea; ventana "Código no encontrado"; equivalentes y venta perdida; consultar precio (F3); módulo **Turnos y arqueos** (boceto 17).

## Bloque 4 · Devoluciones y anulaciones

**Estado: listo (2026-12-06).** Decisiones en ADR-030; pruebas en `backend/tests/test_devoluciones.py` y el recorrido `e2e/devolucion.py` (F2-01 §12 pruebas 9 y 10).

Ventana Devolución (boceto 08): buscar por QR o número, apto al mismo lote o merma, reembolso proporcional, supervisor, documento según el modo; anulación del mismo turno.

## Bloque 5 · Facturación electrónica

**Estado: listo (2026-12-07).** Decisiones en ADR-031; pruebas en `backend/tests/test_facturacion.py` (F2-00 §14 pruebas 4 a 9 y 11 a 14) y el recorrido `e2e/facturacion.py`.

Conector **simulado** (validado, rechazado, demora, caída), cola con reintentos y contingencia de 48 h, alertas en la barra y el tablero, **Configuración → Facturación** (modos, proveedor, numeraciones con alertas de uso y vencimiento, bandeja de documentos con problema), cambio de modo con 2FA, declaración de régimen y alerta de tope de no obligados. Pruebas de F2-00 §14.

## Bloque 6 · Tablet, sin internet y cierre de fase

**Estado: listo (2026-12-10).** Decisiones en ADR-032; pruebas en `backend/tests/test_sin_conexion.py`, `test_tres_modos.py` y los recorridos `e2e/sin_conexion.py` y `e2e/tablet.py`. Cierre de la fase en [F2-03](F2-03-cierre-de-fase.md).

Caja en tablet (boceto 04), PWA con catálogo local y cola de ventas sin conexión (idempotencia, numeración por bloques), y las pruebas de extremo a extremo de F2-01 §12 en escritorio, tablet y los 3 modos.

## Fuera de esta fase o pendientes de decisión

| Tema | Por qué |
|---|---|
| Venta a **crédito** (botón Crédito del cobro) | Depende de los módulos Créditos y Cartera (11-02, 11-09) y del plan Profesional; el botón se muestra deshabilitado hasta tenerlos |
| **Promociones y cupones** (doc 12) | Motor propio; la caja deja el espacio del boceto (precio tachado, línea de promociones) y se conecta cuando exista |
| Primer proveedor real de facturación | Decisión P-01; se trabaja con el conector simulado |
| Impresora en la nube, visor de cliente, WhatsApp por API, encargos | Marcados [F2] en 09-caja como posteriores al MVP |
