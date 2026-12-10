# Fase 2: caja y facturación

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Índice: [docs/00-indice.md](../00-indice.md)

| Documento | Contenido | Estado |
|---|---|---|
| [F2-00-facturacion.md](F2-00-facturacion.md) | Los 3 modos de operación (Básico, POS electrónico, Facturación electrónica), independencia del módulo, conector de proveedores, contingencia, devoluciones, numeraciones, cambio de modo, protección del modo Básico, modelo de datos, endpoints y pruebas | Listo |
| [F2-01-flujos-caja.md](F2-01-flujos-caja.md) | Flujos detallados de la caja: turno, agregar productos, cobro, pago mixto, crédito, fórmula y controlados, cliente, ventas en espera, devolución, anulación, sin internet, supervisor, errores y pruebas E2E | Listo |
| [F2-02-plan-de-trabajo.md](F2-02-plan-de-trabajo.md) | Plan por bloques propuesto por desarrollo (venta en el servidor, pantalla de caja y cobro, cliente y fórmula, devoluciones, facturación electrónica, tablet y sin internet) | Listo |
| [F2-03-cierre-de-fase.md](F2-03-cierre-de-fase.md) | Cierre: evidencia de las pruebas de F2-01 §12 y F2-00 §14, seguridad, rendimiento y pendientes | Listo |
| Bocetos | Ventanas de **cobro**, **fórmula médica**, **cliente** y **devolución**: imágenes en [docs/bocetos/](../bocetos/README.md) y tableros "Caja · ventana …" del lienzo de diseño "CloudFarma – Pantallas". Mismo estilo que la caja aprobada (ADR-010) | Listo |

### Bocetos

| Ventana | Imagen |
|---|---|
| Cobro (F8) | [05-ventana-cobro.png](../bocetos/05-ventana-cobro.png) |
| Fórmula médica y controlados | [06-ventana-formula-medica.png](../bocetos/06-ventana-formula-medica.png) |
| Cliente (F4) | [07-ventana-cliente.png](../bocetos/07-ventana-cliente.png) |
| Devolución (Ctrl+D) | [08-ventana-devolucion.png](../bocetos/08-ventana-devolucion.png) |

Los datos de los bocetos son de ejemplo. Si un boceto y [F2-01](F2-01-flujos-caja.md) difieren: en lo visual manda el boceto; en reglas y validaciones, F2-01.
