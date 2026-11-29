> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.4 Compras [MVP]

**Propósito:** registrar la mercancía que entra, con lote, vencimiento y ubicación.

**Pantalla**
- Encabezado: *Compras* · "Registra la mercancía con lote, vencimiento y ubicación" · [Órdenes de compra] [Importar XML de factura] [+ Nueva compra].
- Banner verde cuando la compra viene del XML: "Factura importada desde el XML del proveedor. Productos, cantidades y costos se llenaron solos. Completa lote, vencimiento y ubicación donde falte."
- Tabla de la compra en registro: Producto · **Llega en** (10 cajas x50) · Unidades (500) · Lote · Vence · Ubicación · Costo (con variación frente a la última compra) · Precio de venta (con margen resultante).
- Panel resumen: proveedor, factura, forma de pago (contado / crédito X días y vencimiento), subtotal, impuestos, total; **avisos** (productos sin lote, alza de costo con opción de actualizar precio, refrigerados: verificar cadena de frío); [Imprimir etiquetas de lo recibido] [Confirmar recepción].

**Flujos**
1. **Factura directa** [MVP]: un paso, registra la compra y alimenta el inventario.
2. **Importar XML** [MVP]: lee la factura electrónica del proveedor (productos, cantidades, costos, impuestos); el usuario completa lote, vencimiento y ubicación. Los productos se relacionan con el catálogo por código; los no reconocidos se relacionan una vez y el sistema lo recuerda para ese proveedor.
3. **Orden de compra → recepción → factura** [F2], con recepción parcial.
4. **Sugerencia de compra** [MVP]: productos bajo el mínimo, cantidad a pedir para llegar al máximo, **redondeada a la presentación de compra**; considera ventas perdidas.

**Reglas**
- **RN-COM-01.** Se registra en la **presentación en que llega** y se convierte a unidades mínimas.
- **RN-COM-02.** Lote y vencimiento son obligatorios para productos que manejan lote; la recepción no se confirma sin ellos.
- **RN-COM-03.** Una compra confirmada no se edita ni se borra; se corrige con **devolución al proveedor** o **ajuste con motivo**.
- **RN-COM-04.** Al confirmar, si el costo cambió más de X %, se sugiere revisar el precio de venta.
- **RN-COM-05.** Compra a crédito → genera cuenta por pagar (11.9). Descuento por pronto pago configurable por proveedor.
