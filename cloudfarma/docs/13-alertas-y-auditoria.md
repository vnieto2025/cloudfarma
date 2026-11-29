> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 13. Alertas, notificaciones y auditoría

### 13.1 Alertas operativas [MVP]

Aparecen en el tablero y en los módulos: lotes por vencer y vencidos, agotados y bajo el mínimo, registros INVIMA por vencer, certificado de firma por vencer, rangos de numeración DIAN por agotarse, documentos sin transmitir, tomas de temperatura faltantes o fuera de rango, pagos y cobros vencidos.

### 13.2 Alertas inteligentes ("Para revisar esta semana") [MVP básicas · F2 ampliadas]

Comparan la semana actual con el promedio de las **4 semanas anteriores** y avisan solo lo anormal:

| Alerta | Condición de ejemplo |
|---|---|
| Mermas por vencimiento suben | > 30 % sobre el promedio |
| Descuadres repetidos | Misma caja o cajero con diferencia en 3 turnos seguidos |
| Producto que dejó de venderse | Ventas semanales < 20 % de su promedio, con existencia |
| Descuentos o anulaciones anormales | Usuario con > 2× el promedio |
| Ventas perdidas crecen | Producto buscado sin existencia > N veces |
| Margen cae | Margen semanal baja más de X puntos |

Cada alerta trae su acción (Ver detalle, Revisar turnos, Ver producto, Ver auditoría).

### 13.3 Notificaciones en tiempo real al dueño [F2]

El dueño elige qué eventos recibir y por qué canal (correo, WhatsApp, notificación del navegador/celular):

- Anulación de venta.
- Apertura de cajón sin venta (registrada por el botón del sistema).
- Descuento manual alto.
- Ajuste de inventario o merma.
- Cierre de caja con descuadre.
- Inicio de sesión desde un dispositivo o IP nuevos.

### 13.4 Auditoría [MVP]

- **Qué se registra:** inicio y cierre de sesión, apertura y cierre de turno, ventas, anulaciones, devoluciones, descuentos manuales, cambios de precio, autorizaciones del supervisor (quién autorizó a quién), aperturas de cajón, ajustes y mermas, cambios en productos y precios, cambios de configuración y permisos, consultas a datos sensibles (fórmulas, pacientes, controlados), exportaciones.
- **Cada registro:** empresa, sede, usuario, terminal, IP, fecha y hora, acción, entidad, valores antes y después, motivo.
- **Retención:** según plan (90 días / 1 año / completa) para la consulta en pantalla; el almacenamiento completo se conserva según la política legal [POR VERIFICAR plazos].
- **Pantalla:** filtros por usuario, acción, fecha, sede; vista de **sesiones activas** con sospechosas y cierre remoto.
