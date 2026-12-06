> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 5. Reglas globales del sistema

### Integridad de datos

- **RG-01. Nada se borra.** Ventas, compras, movimientos de inventario, pagos, documentos electrónicos y registros de controlados **no se eliminan ni se editan** una vez confirmados. Se corrigen con un documento nuevo (anulación, nota crédito, devolución, ajuste) que referencia al original.
- **RG-02. Movimientos inmutables.** Toda variación de existencia genera un `movimiento_inventario` con tipo, documento origen, usuario, fecha, lote, ubicación y cantidad. La existencia es la suma de movimientos (se puede materializar por rendimiento, pero el kardex manda).
- **RG-03. Maestros se inactivan.** Productos, clientes, proveedores, usuarios, ubicaciones y presentaciones se **inactivan**, nunca se borran si tienen historia.
- **RG-04. Motivo obligatorio** en anulaciones, ajustes, mermas, descuentos manuales, cambios de precio en caja y aperturas de cajón sin venta.

### Inventario

- **RG-05. Unidad mínima.** Todo inventario, mínimo, máximo y movimiento se guarda en **unidades mínimas enteras**. Las presentaciones son conversiones.
- **RG-06. FEFO por defecto.** Toda salida asigna el lote vendible que vence primero, salvo elección explícita del usuario (que queda registrada). Excepción: en ventas de unidades sueltas se consume primero la **caja abierta** (RN-INV-06).
- **RG-07. Lotes vencidos bloqueados.** Un lote vencido no se puede vender. Un lote en ubicación de cuarentena no es vendible.
- **RG-08. Devolución al mismo lote.** Una devolución o anulación regresa las unidades **al lote y ubicación de origen**.
- **RG-09. Descuento inmediato.** La venta descuenta la existencia **en la misma transacción**, nunca en segundo plano.

### Dinero

- **RG-10. Pesos enteros.** Todo valor monetario se guarda como **entero en pesos colombianos (COP)**, sin decimales. Formato de pantalla: `$1.850.000`. Los cálculos de impuestos redondean según la regla configurada [POR VERIFICAR regla DIAN de redondeo].
- **RG-11. Precio por presentación.** Cada presentación tiene su precio propio. No se deriva automáticamente de la unidad.

### Plataforma

- **RG-12. Multiempresa.** Toda tabla de negocio tiene `empresa_id` y se protege con seguridad a nivel de fila en la base de datos. Ninguna consulta puede cruzar empresas.
- **RG-13. Zona horaria.** Toda fecha se guarda en UTC y se muestra en `America/Bogota`.
- **RG-14. Auditoría.** Toda acción sensible (sección 13.4) queda en la bitácora con usuario, terminal, IP, fecha, antes y después.
- **RG-15. Parámetros, no constantes.** UVT, topes, rangos de temperatura, ventanas de alerta, impuestos y reglas de redondeo son **parámetros configurables con vigencia**, nunca valores en el código.
- **RG-16. Idioma y formatos.** Español de Colombia; fechas `27 nov 2026` o `27/11/2026`; horas `4:30 p. m.`; cantidades mixtas `2 cajas + 37 u`.

### Datos personales y salud

- **RG-17. Autorizaciones separadas.** El uso de datos para enviar comprobantes y para mensajes comerciales son autorizaciones distintas, con evidencia (quién, cuándo, para qué, desde qué terminal). Ley 1581 de 2012.
- **RG-18. Datos sensibles.** Fórmulas, historial por paciente, datos de controlados y huellas son datos sensibles: acceso por rol, cifrado, y cada consulta queda auditada.

### Facturación

- **RG-19. Independencia de la facturación.** Venta, inventario, caja, compras, cartera y reportes nunca dependen del módulo de facturación; la venta se registra igual en los 3 modos y el documento se genera después. Detalle: [fase-2/F2-00-facturacion.md](fase-2/F2-00-facturacion.md).
