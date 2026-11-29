# F1-04 · Inventario: movimientos, lotes, ubicaciones, FEFO, cajas abiertas, ajustes, traslados y conteos

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Reglas: [05-reglas-globales.md](../05-reglas-globales.md) (RG-02, RG-05 a RG-09) · Tablas: [F1-01](F1-01-esquema-base-de-datos.md) §5 · Pantallas: [modulos/11-05](../modulos/11-05-lotes-y-vencimientos.md), [modulos/11-06](../modulos/11-06-ubicaciones.md)

Este es el corazón técnico de CloudFarma. Todo lo que vende, compra, devuelve o ajusta usará las funciones de este documento.

## 1. Principio: el movimiento manda

- Toda variación de existencia es **una o más filas** en `movimiento_inventario` (solo inserción).
- `existencia` es una **materialización** de la suma de movimientos por `(lote, ubicacion)`, actualizada **en la misma transacción** que el movimiento (RG-09).
- Debe cumplirse siempre: `existencia.unidades = Σ movimiento.unidades` y `existencia.unidades_caja_abierta = Σ movimiento.delta_caja_abierta` para cada `(lote, ubicacion)`. Un proceso nocturno lo verifica y genera alerta si no coincide.

## 2. Servicio único de inventario

Ningún módulo escribe en `existencia` ni en `movimiento_inventario` directamente. Todos usan el **servicio de inventario**:

| Función | Uso |
|---|---|
| `registrar_entrada(producto, lote(numero, vence), ubicacion, unidades, costo, documento, motivo?)` | Carga inicial, compra (fase 3), ajuste positivo, devolución de venta |
| `asignar_salida(producto, presentacion, cantidad, sede, lote_preferido?, ubicacion_preferida?)` → `[(lote, ubicacion, unidades, delta_caja_abierta)]` | Calcula **de dónde** sale (FEFO + cajas abiertas) sin escribir |
| `registrar_salida(asignaciones, tipo, documento, motivo?)` | Escribe las salidas calculadas (venta, merma, ajuste negativo, devolución a proveedor) |
| `trasladar(lote, origen, destino, unidades, documento)` | Salida + entrada en una transacción |
| `existencias(producto, sede)` | Consulta con formato mixto y semáforo |
| `kardex(producto, filtros)` | Historial |

Todas reciben y devuelven **unidades mínimas**. La conversión desde presentación se hace al entrar al servicio.

## 3. Lotes

- **RN-INV-01.** Un lote se identifica por `(producto, numero, vence_en)`. Si llega el mismo número con otra fecha, es otro lote (y se avisa al usuario porque suele ser un error de digitación).
- **RN-INV-02.** Productos que no manejan lote (`maneja_lote = false`, servicios no tienen inventario) usan un lote técnico `SIN-LOTE` sin vencimiento.
- **RN-INV-03.** Estado de un lote calculado a la fecha (zona Bogotá):

| Estado | Condición | Color |
|---|---|---|
| Vencido | `vence_en < hoy` | Rojo fuerte, **no vendible** |
| Rojo | `vence_en − hoy ≤ semaforo.rojo_dias` | Rojo |
| Ámbar | `≤ semaforo.ambar_dias` | Ámbar |
| Verde | Mayor | Verde |

- **RN-INV-04.** Un lote vencido no se vende (RG-07), aunque tenga existencia en una ubicación vendible. Al pasar la medianoche, un proceso genera la alerta "lotes vencidos por mover a cuarentena".

## 4. Ubicaciones

- Árbol por sede (`padre_id`). Solo las **hojas** contienen existencias (validación de la aplicación).
- `vendible = false` para cuarentena y devoluciones (restricción en la base).
- `prioridad_venta`: menor número = se vende primero. Por defecto: exhibición (10) antes que bodega (50). Así la caja descuenta de lo que está en el mostrador.
- **RN-UBI-02.** Un producto refrigerado solo puede **entrar** a ubicaciones con condición `refrigerado`; un producto `controlado` solo a `control_especial`. Error claro si se intenta otra cosa.
- Si el parámetro `ubicaciones_activas` es `false`, la interfaz oculta las ubicaciones y todo usa `GENERAL` (y `CUARENTENA` para lo no vendible).

## 5. Cajas abiertas

### 5.1 Modelo

Para productos **fraccionables** con presentación cerrada de factor `F` (por ejemplo, Caja x50 → F = 50), cada `existencia(lote, ubicacion)` guarda:

- `unidades`: total en unidades mínimas.
- `unidades_caja_abierta` (`A`): unidades sueltas que quedan en la caja abierta.

Derivados:

```
cajas_cerradas = (unidades − A) / F        -- debe ser entero
formato        = "{cajas_cerradas} cajas + {A} u"
```

**Invariante:** `0 ≤ A < F` y `(unidades − A) mod F = 0` cuando `unidades ≥ 0`. Hay como máximo **una caja abierta por lote y ubicación**.

> **Consecuencia:** con el invariante, `A = unidades mod F`. La columna `unidades_caja_abierta` es una materialización para consultas rápidas y para verificar consistencia; nunca puede contradecir esa fórmula. El valor de este modelo está en la **regla de asignación** (§5.2 y §5.3): las cajas completas salen solo de cajas cerradas y las sueltas salen primero del lote que tiene caja abierta.

Para productos **no fraccionables**, `A = 0` siempre y la existencia se muestra en unidades de la presentación de venta.

### 5.2 Salidas por caja completa

Una salida en la presentación cerrada (ej.: 2 cajas) solo puede tomar **cajas cerradas** (RN-INV-07):

```
necesita = cantidad × F
por cada (lote, ubicacion) en orden FEFO (§6) con cajas_cerradas > 0:
    tomar = min(cajas_cerradas, cajas_pendientes) × F
    asignar(lote, ubicacion, unidades = −tomar, delta_caja_abierta = 0)
```

Si no hay cajas cerradas suficientes pero sí unidades sueltas, **no** se completan cajas con sueltas: se informa "solo hay 1 caja cerrada + 37 u".

### 5.3 Salidas por unidades sueltas o presentaciones menores

Una salida de `u` unidades (blíster x10 → u = 10 × cantidad; unidad → u = cantidad):

```
pendiente = u
1) Cajas ya abiertas: por cada (lote, ubicacion) con A > 0, en orden FEFO:
       tomar = min(A, pendiente)
       asignar(lote, ubicacion, unidades = −tomar, delta_caja_abierta = −tomar)
       pendiente −= tomar
2) Si pendiente > 0: abrir cajas nuevas, en orden FEFO, de (lote, ubicacion) con cajas_cerradas > 0:
       mientras pendiente > 0 y haya cajas_cerradas en ese (lote, ubicacion):
           -- abrir una caja: sus F unidades pasan a la caja abierta; la apertura y la salida
           -- se registran en el MISMO movimiento (delta_caja_abierta = F − tomar)
           tomar = min(F, pendiente)
           asignar(lote, ubicacion, unidades = −tomar, delta_caja_abierta = F − tomar)
           pendiente −= tomar
3) Si pendiente > 0: existencia insuficiente → devolver lo asignado y el faltante.
```

Así se cumplen RN-INV-05 (primero la caja abierta) y RN-INV-06 (el lote de una venta suelta es el de la caja abierta; el FEFO decide qué caja se abre después).

**Caso borde:** si `A` quedaría exactamente en 0 después de tomar, la caja "se cerró" (se vació); no hay caja abierta.

### 5.4 Entradas

- Compras y cargas iniciales entran como **cajas cerradas** (`delta_caja_abierta = 0`), salvo que se indiquen sueltas (por ejemplo, carga inicial "2 cajas + 37 u"): en ese caso la entrada lleva `delta_caja_abierta = 37` **si no existe ya** una caja abierta en ese lote y ubicación. Si ya existe, las sueltas que entran se suman a la caja abierta mientras `A < F`; si `A` llegaría a `F` o más, se forma una caja cerrada (`A −= F`).
- Devoluciones de venta (fase 2): vuelven al **mismo lote y ubicación** (RG-08); si la venta original fue suelta, regresan a la caja abierta con la misma regla.

### 5.5 Ejemplos (prueba obligatoria)

Producto Ibuprofeno 400 mg, F = 50. Lote IB402 en Vitrina A-2: 404 u (8 cajas + 4 u, A = 4). Lote IB517 en Bodega: 500 u (10 cajas, A = 0). IB402 vence antes.

| Operación | Resultado esperado |
|---|---|
| Vender 3 unidades | IB402 Vitrina: −3, A = 1 → 401 u (8 cajas + 1 u) |
| Luego vender 1 blíster (10 u) | IB402 Vitrina: toma 1 de la caja abierta (A = 0), abre una caja (A = 50) y toma 9 → A = 41; total 391 u (7 cajas + 41 u) |
| Vender 2 cajas | IB402 Vitrina: −100 → 291 u (5 cajas + 41 u) |
| Vender 6 cajas | IB402 Vitrina 5 cajas (−250) + IB517 Bodega 1 caja (−50); IB402 queda 41 u (0 cajas + 41 u) |
| Vender 1 caja con IB402 sin cajas cerradas | Sale de IB517 aunque IB402 vence antes (solo hay sueltas en IB402) |

## 6. Orden FEFO

Para asignar salidas en una sede:

```
candidatos = existencia
  WHERE producto = :p AND sede = :s AND unidades > 0
    AND ubicacion.vendible AND ubicacion.activo
    AND (lote.vence_en IS NULL OR lote.vence_en >= hoy)
ORDER BY
  (lote_id = :lote_preferido) DESC,          -- si el usuario eligió un lote
  (ubicacion_id = :ubicacion_preferida) DESC,
  lote.vence_en ASC NULLS LAST,               -- FEFO
  ubicacion.prioridad_venta ASC,              -- exhibición antes que bodega
  lote.creado_en ASC                          -- desempate estable
```

Un **lote preferido** distinto al FEFO queda registrado en el movimiento (`motivo = 'lote elegido por el usuario'`) y en la auditoría de la venta.

## 7. Concurrencia

Dos cajas pueden vender el mismo producto al mismo tiempo. Para que nunca se descuente dos veces la misma unidad:

1. `asignar_salida` + `registrar_salida` ocurren en **una transacción**.
2. Antes de calcular, se bloquean las filas de existencia del producto en la sede:
   ```sql
   SELECT … FROM existencia
   WHERE empresa_id = :e AND sede_id = :s AND producto_id = :p
   ORDER BY lote_id, ubicacion_id
   FOR UPDATE;
   ```
   El orden fijo evita bloqueos mutuos. Una venta con varios productos bloquea los productos **en orden de `producto_id`**.
3. Se actualiza `existencia.version += 1` en cada cambio (útil para la sincronización de la caché de la caja).
4. Tiempo máximo de espera del bloqueo: 3 s (`lock_timeout`); si se supera, se reintenta hasta 3 veces y luego se devuelve un error claro.

**Excepción sin conexión (fase 2):** una venta hecha sin internet se registra **siempre** aunque deje `unidades < 0` (ya ocurrió físicamente), con `sin_conexion = true`, y genera una alerta de inconsistencia. Fuera de ese caso, una salida que deje existencia negativa se rechaza.

## 8. Costo promedio

- Se lleva **costo promedio ponderado por producto y sede**, por unidad mínima, en milésimas de peso (`costo_promedio`).
- En cada **entrada con costo** (compra, carga inicial):
  ```
  nuevo_costo = (costo_actual × unidades_actuales + costo_entrada × unidades_entrada)
                / (unidades_actuales + unidades_entrada)
  ```
  usando las unidades vendibles y no vendibles de la sede (sin las negativas).
- Las **salidas** registran el costo promedio vigente en el movimiento (`costo_unitario_milesimas`); así el kardex y la utilidad usan el costo del momento.
- Ajustes positivos sin costo (encontrado en conteo) entran al costo promedio vigente.
- El costo solo es visible con `ver.costos`.

## 9. Operaciones de la fase 1

### 9.1 Carga inicial de inventario

- Por pantalla o con el **asistente de importación** (F1-03 §8), columnas: código o producto, lote, vencimiento, ubicación (código), cantidad (admite "2 cajas + 37 u" o columnas separadas de cajas y sueltas), costo unitario de la presentación.
- Crea un `ajuste` de tipo `carga_inicial` y movimientos `carga_inicial`.
- Validaciones: producto existente y activo, lote y vencimiento obligatorios si maneja lote, ubicación hoja de la sede y compatible con el producto (refrigerado, controlado), vencimientos pasados → advertencia y destino sugerido a cuarentena.

### 9.2 Ajustes y mermas

| Tipo | Motivos (código) | Permiso |
|---|---|---|
| Ajuste positivo | `error_conteo`, `encontrado`, `correccion` | inventario.ajustar (supervisable) |
| Ajuste negativo | `error_conteo`, `correccion` | inventario.ajustar (supervisable) |
| Merma | `vencido`, `averiado`, `roto`, `robo`, `devolucion_no_apta`, `otro` | inventario.merma (supervisable) |

- Observación obligatoria si el motivo es `otro` o `robo`.
- Cada ajuste es un documento `ajuste` inmutable con sus movimientos. Se corrige con **otro ajuste**.
- Mermas registran el **costo perdido** (unidades × costo promedio) para los reportes.

### 9.3 Traslados

- **Dentro de la misma sede** (bodega → exhibición, exhibición → cuarentena): inmediatos, estado `recibido` al crearse.
- **Entre sedes:** `en_transito` al enviar (sale del origen); `recibido` al confirmar en el destino (entra). Mientras está en tránsito no es vendible en ninguna sede. Anular un traslado en tránsito devuelve las unidades al origen.
- Se trasladan **lote por lote**; se conserva el lote y su vencimiento.
- Mover a cuarentena es un traslado a una ubicación no vendible (atajo "Mover a cuarentena" en Lotes y vencimientos).
- Escaneo: estante origen → productos (cantidad) → estante destino.

### 9.4 Conteos

1. Abrir un conteo por **ubicación** (conteo cíclico). Por defecto **ciego**: el contador no ve la existencia del sistema.
2. Registrar por lote lo contado, idealmente escaneando; para fraccionables se cuenta **cajas cerradas y sueltas** y el sistema calcula las unidades.
3. Al cerrar (permiso `inventario.cerrar_conteo`, supervisable) se toma la foto de `unidades_sistema` y se generan **ajustes** por las diferencias (motivo `error_conteo`). La caja abierta se recalcula sola por el invariante (§5.1).
4. Mientras un conteo está abierto en una ubicación, las ventas siguen; las diferencias se calculan contra la foto tomada al **cerrar**, descontando los movimientos ocurridos durante el conteo [DECISIÓN PENDIENTE: o bloquear la ubicación durante conteos cortos].

### 9.5 Kardex

`GET /api/v1/inventario/kardex?producto_id=&sede_id=&ubicacion_id=&lote_id=&desde=&hasta=`

Devuelve saldo inicial, cada movimiento (fecha, documento, tipo, lote, ubicación, entrada, salida, saldo, costo si tiene permiso, usuario) y saldo final. Exportable a Excel.

## 10. Endpoints

| Método | Ruta | Permiso |
|---|---|---|
| GET | `/api/v1/inventario/existencias?sede_id=&producto_id=&ubicacion_id=&estado_lote=` | inventario.ver |
| GET | `/api/v1/inventario/lotes?sede_id=&vence_antes=&estado=` | inventario.ver |
| GET | `/api/v1/inventario/kardex` | inventario.ver |
| POST | `/api/v1/inventario/carga-inicial` (o importación) | inventario.carga_inicial |
| POST | `/api/v1/inventario/ajustes` (incluye mermas) | inventario.ajustar / inventario.merma |
| POST | `/api/v1/inventario/traslados` | inventario.trasladar |
| POST | `/api/v1/inventario/traslados/{id}/recibir` · `/anular` | inventario.trasladar |
| POST | `/api/v1/inventario/conteos` · `/{id}/lineas` · `/{id}/cerrar` | inventario.contar / cerrar_conteo |
| POST | `/api/v1/inventario/simular-salida` (devuelve asignaciones sin escribir; para pruebas y para la caja) | inventario.ver |
| GET/POST/PATCH | `/api/v1/ubicaciones` · `/{id}/inactivar` · `/{id}/etiqueta` | ubicaciones.editar |

Todas las escrituras exigen `Idempotency-Key`.

## 11. Interfaz de la fase 1

| Pantalla | Base |
|---|---|
| Lotes y vencimientos | Boceto del módulo: semáforo, filtros, tabla, acción "Mover a cuarentena" (la liquidación se activa en la fase de promociones) |
| Ubicaciones | Boceto del módulo: árbol, condición, contenido, etiqueta del estante con código de barras imprimible |
| Existencias del producto | Pestaña "Lotes" de la ficha: por lote y ubicación, formato "cajas + u", semáforo |
| Ajustes y mermas | Formulario con producto, lote, ubicación, cantidad (en presentación), motivo, observación; ventana del supervisor si aplica |
| Traslados | Origen, destino, líneas por lote; escaneo |
| Conteos | Lista de conteos, captura ciega, cierre con diferencias |
| Kardex | Tabla con filtros y exportación |

## 12. Pruebas obligatorias

1. **Ejemplos de §5.5** exactos.
2. **FEFO:** con lotes de vencimientos distintos en exhibición y bodega, la salida toma el que vence primero y, a igual vencimiento, exhibición antes que bodega.
3. **Lote vencido** con existencia en ubicación vendible: no se asigna.
4. **Cuarentena:** existencia en cuarentena no se asigna nunca.
5. **Concurrencia:** 20 salidas simultáneas de 1 unidad sobre 10 unidades → 10 exitosas, 10 rechazadas por existencia, existencia final 0, nunca negativa.
6. **Invariante de caja abierta** después de cualquier secuencia aleatoria de entradas y salidas (prueba de propiedades con Hypothesis): `0 ≤ A < F` y `(unidades − A) mod F = 0`.
7. **Consistencia:** la suma de movimientos coincide con `existencia` tras 1.000 operaciones aleatorias.
8. **Inmutabilidad:** no se puede editar ni borrar un movimiento ni un ajuste.
9. **Traslado entre sedes:** en tránsito no es vendible en ninguna; al recibir aparece en destino con el mismo lote y vencimiento.
10. **Conteo ciego:** el contador no recibe `unidades_sistema` por la API antes del cierre.
11. **Costo promedio:** dos entradas con costos distintos dan el promedio ponderado esperado; la salida registra ese costo.
12. **Ubicación incompatible:** entrar un refrigerado a una ubicación ambiente falla con mensaje claro.
