> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 16. Facturación electrónica

### 16.1 Lo que se sabe

| Tema | Regla | Fuente |
|---|---|---|
| Validación | Toda factura electrónica debe validarse antes de su expedición por la DIAN o un proveedor autorizado; se entiende expedida cuando se valida y se entrega al adquirente | Resolución DIAN 165 de 2023; Decreto 358 de 2020 |
| Tiquete POS electrónico | Solo si la venta no supera **5 UVT** por documento; si el cliente pide factura, se expide factura electrónica | Resolución DIAN 165 de 2023 |
| UVT 2026 | **$52.374** → 5 UVT = **$261.870** | Resolución DIAN 238 de 2025 |
| Tiquete POS y el comprador | No da derecho a IVA descontable ni a costos y deducciones | Oficio DIAN 20900 de 2024 |
| Contingencia | Si no se puede validar por razones tecnológicas de la DIAN o del proveedor, se entrega al adquirente y se envía a validación **dentro de las 48 horas** | Decreto 358 de 2020 |
| Modalidades | Software gratuito DIAN, software propio/adquirido o proveedor tecnológico | Micrositio DIAN; Resolución 165 de 2023 |
| Firma digital | Obligatoria; el proveedor tecnológico puede firmar por mandato | DIAN; proveedores |

### 16.2 Opciones para CloudFarma

| Opción | Descripción | Ventajas | Desventajas |
|---|---|---|---|
| **A. Proveedor tecnológico por API** | CloudFarma envía la venta; el proveedor genera el XML, firma, valida y devuelve el CUFE | Rápido de implementar; firma por mandato (la droguería no compra certificado) | **Costo por documento** |
| **B. Software adquirido (transmisión directa)** | CloudFarma implementa el anexo técnico (UBL 2.1, firma, CUFE/CUDE, servicios DIAN); cada droguería se habilita con su NIT | Sin costo por documento | Mucho desarrollo y mantenimiento; cada droguería compra y renueva certificado; acompañar habilitación [POR VERIFICAR aplicabilidad a SaaS] |
| **C. Ser proveedor tecnológico** | Habilitación propia ante la DIAN | Control total | Requisitos altos (sociedad, facturador electrónico, requisito económico del orden de 20.000 UVT, habilitación por 5 años); solo con gran escala |

> **Decisión tomada (ADR-012):** 3 modos de operación (Básico, POS electrónico, Facturación electrónica). Detalle completo en [fase-2/F2-00-facturacion.md](fase-2/F2-00-facturacion.md). Sigue pendiente el proveedor real y los costos (P-01).

### 16.3 El problema de costos [DECISIÓN PENDIENTE]

Una droguería con ~150 ventas diarias emite ~4.500 documentos al mes. Con precios publicados de proveedores entre ~$17 y ~$60 por documento, el costo por sede puede ir de ~$76.000 a ~$270.000 al mes, más que el precio del plan Esencial. **Por decisión del responsable, la estrategia de costos DIAN se evalúa después.** Mientras tanto:

- La arquitectura usa el **conector** (15.6) para cambiar de opción sin tocar el resto.
- Cada plan tendrá un **cupo de documentos** cuando se definan los precios.
- Se evaluará emitir **factura electrónica en todas las ventas** vs. tiquete POS + factura.

### 16.4 Comportamiento en el sistema

- Numeraciones y resoluciones configurables con alertas de rango y vigencia.
- Estado de cada documento visible (pendiente, enviado, validado, rechazado) con reintentos automáticos.
- Rechazos con el mensaje de la DIAN traducido a lenguaje claro y acción sugerida.
- Notas crédito para anulaciones y devoluciones (RG-01).
- Recepción de facturas de proveedores (XML) y eventos RADIAN [F2].
