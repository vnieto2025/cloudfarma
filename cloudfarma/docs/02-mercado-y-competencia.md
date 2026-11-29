> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 2. Mercado y competencia

### 2.1 Mapa competitivo

| Competidor | Tipo | Fuerte en | Débil en |
|---|---|---|---|
| **GridPOS** (Colombia) | Nube, por sectores, 210+ farmacias | Lo farmacéutico (fórmulas, temperatura), integraciones, cierre de caja muy completo | Presentaciones como "combos", auditoría de 30 días, sin ubicaciones en la venta, soporte en horario hábil |
| **MasControl / +Control** (Colombia) | Nube, licencia anual | Inventario por presentaciones, modo sin internet, sugerencia de compra con IA | Precios por presentación elegidos a mano por el cajero, INVIMA opcional, poco regulatorio |
| **SureSell POS** (Colombia) | Nube, cobro por sede | FEFO, devolución al mismo lote, alertas "para revisar esta semana", controlados con registro obligatorio | Existencia con 1–2 min de retraso |
| **Alegra** (Colombia) | Nube, plan mensual | Facturación, contabilidad, marca, certificaciones ISO | Nada farmacéutico en su POS |
| **Dynamia ERP** (Colombia) | Nube | ERP general, impresión directa con agente | Nada farmacéutico |
| **SISMEDSOFT** (Colombia) | Escritorio, red local | Archivos SISMED | Tecnología antigua |
| **MERLÍN** (Colombia) | Escritorio | Equivalencias, presentaciones múltiples | Interfaz muy antigua |
| **BusinessPro** (Colombia) | Escritorio/administrativo | Contabilidad | Poco farmacéutico |
| **UNOFARM** (Perú) | Escritorio | Documentos por producto, cuarentena, flujo institucional | Otro país |
| **Aspel SAE / SIFO** (México) | Escritorio | Campos libres, notificaciones antirrobo, directorio de médicos | Otro país |

### 2.2 Precios de referencia del mercado (por sede)

| Competidor | Precio aproximado |
|---|---|
| SureSell | $59.900/mes ($44.300 en pago anual), usuarios ilimitados |
| Dynamia (Pro) | ≈ $82.500/mes, 2 usuarios |
| MasControl | $600.000 – $1.530.000/año según cajas y usuarios |
| Alegra | Plan mensual con prueba de 15 días |
| Software gratuito de escritorio | $0 – US$40 (pago único) |

### 2.3 Diferenciadores de CloudFarma

1. **Ubicaciones en estantes ligadas al FEFO**, visibles en la caja.
2. **Unidad mínima con control de cajas abiertas** y presentaciones con código y precio propios.
3. **Equivalencias automáticas** cuando no hay existencia y **registro de ventas perdidas**.
4. **Liquidación automática** de lotes próximos a vencer, por lote.
5. **Motor de promociones** completo (laboratorio, población objetivo, horas, días, cupones).
6. **Catálogo maestro compartido** que llena los datos al escanear.
7. **Importación del XML** de la factura del proveedor.
8. **Alertas inteligentes** y **notificaciones en tiempo real** al dueño.
9. **Auditoría completa** y **autorización personal del supervisor**.
10. **SISMED** integrado.

### 2.4 Lecciones aprendidas: lo que NO se debe hacer

Tomadas del análisis de los competidores, en especial del sistema gratuito de escritorio:

| Anti-patrón visto | Regla de CloudFarma |
|---|---|
| Usuario `admin/admin` y PIN publicados | Sin credenciales de fábrica; cambio obligatorio de la clave inicial |
| Un PIN compartido para editar y borrar | Autorización personal del supervisor, auditada |
| Una sola fecha de vencimiento por producto | Lotes con vencimiento propio |
| "Poner 0" para indicar que no se vende por caja | Presentaciones explícitas |
| El cajero elige el precio (unidad o caja) en cada venta | La presentación sale del código escaneado |
| "Caja y media a precio de caja" | Cada presentación con su precio; regla configurable para cantidades mixtas |
| Anular = borrar la venta | Anulación por documento (nota crédito), nada se borra |
| Anular compra = restar unidades sin importar ventas | Devolución al proveedor o ajuste con motivo |
| Borrar productos | Inactivar |
| Crear proveedor, laboratorio, presentación y ubicación en pantallas separadas antes del producto | Creación en línea desde el formulario y catálogo maestro |
| Importar Excel que falla si las columnas no coinciden | Asistente con relación de columnas, vista previa y reporte de errores |
| Pantalla de inicio genérica sin alertas de farmacia | Tablero con vencimientos, agotados, ventas perdidas y cumplimiento |
