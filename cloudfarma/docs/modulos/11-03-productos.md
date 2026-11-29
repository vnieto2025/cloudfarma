> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.3 Productos [MVP]

**Propósito:** catálogo con datos farmacéuticos, presentaciones, códigos, fotos, precios e impuestos.

**Pantalla**
- Encabezado: *Productos* · "4.126 productos · 3.980 activos · catálogo maestro conectado" · [Importar Excel] [Imprimir etiquetas] [+ Nuevo producto].
- Filtros: Todos · Éticos · Populares · Controlados · Refrigerados · **Sin foto** · **Sin costo** · **Sin INVIMA**.
- Indicadores: inventario a costo · margen promedio · productos quietos (+60 días, valor inmovilizado) · datos incompletos.
- Tabla: Producto (nombre, laboratorio, ubicación predeterminada, badges) · Principio activo · forma · Presentaciones · Precio · Costo · margen · Existencia · Registro INVIMA (vigente / vence en X días / sin registro).
- Panel (ficha) con pestañas **General · Presentaciones · Precios · Lotes · Documentos**:
  - Identificación: códigos de barras, principio activo, forma, tipo de venta (libre / fórmula / controlado).
  - Inventario: venta fraccionada y unidad mínima, mínimo/máximo (en presentación de compra), ubicación predeterminada, equivalencias.
  - Documentos: registro INVIMA con vencimiento, ficha técnica, certificado de análisis.
  - [Ver kardex] [Editar].

**Ficha de producto: campos**

| Grupo | Campos |
|---|---|
| Identificación | Nombre comercial · principio(s) activo(s) con concentración (número + unidad) · forma farmacéutica · vía · tipo de liberación (inmediata/prolongada) · laboratorio · marca · categoría y subcategoría · población objetivo (pediátrico / adulto / geriátrico) |
| Regulatorio | Tipo de venta (libre / fórmula / controlado) · registro INVIMA y vencimiento · CUM [POR VERIFICAR] · precio máximo regulado (si aplica) [POR VERIFICAR] · grupo con libro de movimientos (controlados, antibióticos u otro) |
| Conservación | Refrigerado (rango de temperatura) · condiciones especiales |
| Inventario | Unidad mínima · fraccionable · maneja lote · mínimo y máximo · ubicación predeterminada |
| Presentaciones | Nombre · factor en unidades mínimas · código(s) de barras · precio · es de compra / de venta |
| Precios e impuestos | Precio por presentación y por lista · impuesto asignado (de la tabla configurable) · **precio incluye impuesto o se suma** |
| Fotos | Foto principal + galería (hasta 4); miniaturas automáticas |
| Información para el cliente | Campos libres (indicaciones del empaque, advertencias) |
| Documentos | Registro sanitario, ficha técnica, certificado de análisis, otros |
| Tipo | Producto · servicio (sin inventario: inyectología, toma de presión) · combo |

**Reglas**
- **RN-PRO-01.** El formulario **no carga existencias**; las existencias entran solo por compra, ajuste o importación (RG-02).
- **RN-PRO-02.** Al escanear un código desconocido, se busca en el **catálogo maestro**; si existe, se proponen sus datos y la empresa solo pone precio.
- **RN-PRO-03.** Proveedor, laboratorio, presentación, categoría y ubicación se pueden **crear desde el mismo formulario** (botón "+").
- **RN-PRO-04.** Código de barras: se valida el dígito de control EAN-13; no se repite dentro de la empresa; si el producto no tiene, se genera uno interno (prefijo de uso interno) y se imprime la etiqueta.
- **RN-PRO-05.** Para medicamentos, el registro INVIMA es **obligatorio**; para otras categorías, opcional según configuración.
- **RN-PRO-06.** **Equivalencias:** automáticas por mismo(s) principio(s) activo(s), concentración y forma farmacéutica (y tipo de liberación); se pueden ajustar a mano. **No** se sugieren equivalencias por concentraciones distintas.
- **RN-PRO-07.** Importación con **asistente**: relación de columnas, vista previa, reporte de filas con error, plantilla descargable.
