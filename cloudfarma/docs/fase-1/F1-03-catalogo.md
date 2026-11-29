# F1-03 · Catálogo: productos, presentaciones, códigos, catálogo maestro, equivalencias, fotos e importación

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Pantalla: [modulos/11-03-productos.md](../modulos/11-03-productos.md) · Tablas: [F1-01](F1-01-esquema-base-de-datos.md) §4

## 1. Conceptos

- Un **producto** es lo que se vende (Ibuprofeno 400 mg tableta, Lab. Sur).
- Su inventario vive en **unidades mínimas** (`unidad_minima`: tableta).
- Cada **presentación** es una forma de vender o comprar con `factor_unidades` (Caja x50 = 50; Blíster x10 = 10; Unidad = 1), **código(s) de barras** y **precio propio**.
- La **presentación cerrada** (`producto.presentacion_cerrada_id`) es la "caja" de referencia para el control de **cajas abiertas** (F1-04 §5). Solo aplica a productos fraccionables.

## 2. Crear un producto

**Flujo en la interfaz**

1. *+ Nuevo producto* → primer campo: **escanear o escribir el código de barras**.
2. Si el código existe en el **catálogo maestro** (§4), se precargan nombre, principio(s) activo(s), concentración, forma, laboratorio, registro INVIMA y foto; el usuario revisa y solo pone **precios**.
3. Si no existe, formulario completo en pestañas: **General · Presentaciones · Precios · Documentos**.
4. Laboratorio, categoría, principio activo y ubicación se eligen de una lista **o se crean ahí mismo** con "+" (RN-PRO-03).
5. Guardar crea en una transacción: producto, principios, presentaciones, códigos y precios. **No crea existencias** (RN-PRO-01).

**Validaciones**

| Campo | Regla |
|---|---|
| Nombre | Obligatorio, 3–120 caracteres |
| Principios activos | Obligatorio para medicamentos (`tipo_venta` ≠ libre o categoría ética/popular de medicamento); concentración con valor > 0 y unidad de la lista |
| Forma farmacéutica | Obligatoria para medicamentos (lista: tableta, tableta recubierta, cápsula, jarabe, suspensión, solución oral, solución inyectable, crema, gel, ungüento, gotas oftálmicas, gotas óticas, supositorio, óvulo, inhalador, polvo, sobre, parche, otro) |
| Registro INVIMA | Obligatorio para medicamentos (RN-PRO-05), opcional para otras categorías según parámetro; con fecha de vencimiento |
| Refrigerado | Si es sí, rango de temperatura obligatorio |
| Presentaciones | Al menos una de venta; factores enteros ≥ 1 sin repetir; si es fraccionable, debe existir la de factor 1 (unidad) o la unidad mínima declarada, y la **presentación cerrada** |
| Mínimo / máximo | Se capturan **en la presentación de compra** y se guardan en unidades (`minimo_u`, `maximo_u`) |
| Servicio | Sin lote, sin inventario, sin presentaciones múltiples |

## 3. Códigos de barras

**RN-COD-01. EAN-13:** si el código tiene 13 dígitos, se valida el dígito de control:

```
suma = Σ d[i] × (1 si i es impar, 3 si i es par)   para i = 1..12 (de izquierda a derecha)
control = (10 − (suma mod 10)) mod 10
válido si control == d[13]
```

EAN-8 y UPC-A se validan con su propio algoritmo; otros formatos se aceptan como `otro`.

**RN-COD-02.** Un código no se repite dentro de la empresa (índice único). Al escanear uno existente en otro producto, el sistema lo informa y no lo duplica.

**RN-COD-03. Códigos internos:** si una presentación no tiene código (blíster, unidad, productos a granel), el sistema genera un **EAN-13 interno** con prefijo de circulación restringida `29` + secuencia por empresa + dígito de control, y permite **imprimir la etiqueta**. [POR VERIFICAR] que el rango elegido no choque con códigos de peso variable si se usan básculas.

**RN-COD-04.** Una presentación puede tener varios códigos (cambios de empaque del laboratorio); uno es el **principal** (el que se imprime).

**RN-COD-05. GS1 DataMatrix:** el lector 2D entrega una cadena con identificadores de aplicación: `(01)` GTIN, `(10)` lote, `(17)` vencimiento AAMMDD, `(21)` serie. El analizador (fase 1, para usar en caja e inventario) extrae GTIN, lote y vencimiento, respetando el separador de grupo `FNC1` (carácter ASCII 29).

## 4. Catálogo maestro

**Propósito:** que una droguería nueva no tenga que digitar sus miles de productos.

- Tabla global `producto_maestro` (sin `empresa_id`), solo lectura para las empresas.
- **Siembra inicial:** [DECISIÓN PENDIENTE P-06] fuente de datos públicos oficiales de medicamentos (por ejemplo, el listado de registros sanitarios o del CUM si su licencia lo permite). Mientras tanto: carga curada manualmente con los productos más vendidos.
- **Crecimiento:** cuando una empresa crea un producto con código GTIN que no está en el maestro, se propone (opcional, configurable) como **candidato** con `fuente = 'empresa'` y `verificado = false`. Solo un proceso de curaduría de CloudFarma lo marca como verificado. Un dato no verificado se muestra con aviso.
- **Protección:** precios, costos y existencias **nunca** salen de la empresa; el maestro solo tiene datos descriptivos.

**Búsqueda:** `GET /api/v1/catalogo-maestro?codigo=` (exacta) y `?q=` (por nombre con `pg_trgm`).

## 5. Precios

- `presentacion.precio_base` = precio de la lista por defecto.
- `precio_lista` = precio de una presentación en otra lista (convenio, mayorista).
- **RG-11:** cada presentación tiene su precio; el sistema **sugiere** (no impone) el precio de una presentación derivado de otra.
- Cada cambio de precio inserta en `historial_precio` y se audita.
- **Margen** = (precio sin impuesto − costo promedio de la presentación) / precio sin impuesto. El costo viene de inventario (F1-04 §8). Solo visible con `ver.costos`.
- Cambio masivo de precios (por porcentaje, por categoría o laboratorio) con vista previa y confirmación [MVP].

## 6. Equivalencias

**Firma de equivalencia** (`producto.firma_equivalencia`), calculada al guardar:

```
firma = hash( ordenar([ (principio_normalizado, valor_normalizado, unidad_normalizada) … ])
              + forma_farmaceutica_normalizada
              + liberacion )
```

- Normalización: minúsculas, sin tildes; unidades convertidas a una base (g → mg, mcg → mg con decimales exactos); "tableta" y "tableta recubierta" se tratan como **distintas** salvo que se defina un grupo [DECISIÓN PENDIENTE: grupos de formas intercambiables].
- **Equivalentes de un producto** = productos activos de la misma empresa con la misma firma, **más** los agregados manualmente, **menos** los excluidos manualmente (`equivalencia_manual`).
- **ADR-007:** nunca se consideran equivalentes concentraciones distintas, formas distintas, tipos de liberación distintos ni combinaciones de principios distintas.
- Productos sin principios activos (cuidado personal, dispositivos) no tienen equivalencias automáticas; solo manuales.

**Endpoint:** `GET /api/v1/productos/{id}/equivalentes?sede_id=` → lista con existencia vendible en la sede, precio de la presentación principal y semáforo del primer lote (usado por la caja en la fase 2).

## 7. Fotos

1. La interfaz pide una **URL firmada** de carga (`POST /api/v1/productos/{id}/fotos/carga`), sube el archivo directo al almacenamiento.
2. Formatos JPG, PNG o WebP; máximo 5 MB; se rechazan otros.
3. Un trabajador genera miniaturas **96 px** y **320 px** en WebP y actualiza `foto_producto`.
4. Máximo 1 principal + 4 de galería.
5. Sin foto: la interfaz muestra la miniatura de iniciales con el color de la categoría ([07-sistema-de-diseno.md](../07-sistema-de-diseno.md) §7.2).

## 8. Importación (asistente)

Para **productos**, **precios** e **inventario inicial** (este último en F1-04 §9).

**Pasos**

1. **Subir archivo**: Excel (`.xlsx`) o CSV (separador detectado), hasta 20.000 filas. Se ofrece **plantilla descargable**.
2. **Relacionar columnas**: el sistema propone la relación por similitud de nombres; el usuario la ajusta con listas desplegables. Columnas obligatorias marcadas. La relación se puede **guardar** para la próxima vez.
3. **Vista previa y validación**: muestra las primeras 50 filas como quedarían; valida todo el archivo en segundo plano: códigos (formato, dígito, duplicados en el archivo y en la base), números, presentaciones, categorías y laboratorios (los inexistentes se proponen para crear).
4. **Resultado de validación**: filas correctas, con advertencia y con error. Se descarga un **archivo de errores** con la fila, la columna y el motivo en lenguaje claro.
5. **Aplicar**: se aplican solo las filas correctas (o todo o nada, a elección del usuario), en lotes de 500 filas por transacción, con progreso visible.
6. Todo queda en `importacion` y en la auditoría.

**Criterios de aceptación**
- Un archivo con columnas en otro orden o con otros nombres se puede importar relacionando columnas.
- Un archivo con 3 filas malas de 1.000 importa 997 y entrega el detalle de las 3.
- Nunca queda una importación a medias sin registro de qué se aplicó.

## 9. Endpoints principales

| Método | Ruta | Permiso |
|---|---|---|
| GET | `/api/v1/productos?q=&categoria=&estado=&incompletos=` | catalogo.ver |
| POST | `/api/v1/productos` | catalogo.editar |
| GET | `/api/v1/productos/{id}` | catalogo.ver |
| PATCH | `/api/v1/productos/{id}` | catalogo.editar |
| POST | `/api/v1/productos/{id}/inactivar` | catalogo.editar |
| POST | `/api/v1/productos/{id}/presentaciones` | catalogo.editar |
| PATCH | `/api/v1/presentaciones/{id}` | catalogo.editar / catalogo.precios |
| POST | `/api/v1/presentaciones/{id}/codigos` | catalogo.editar |
| POST | `/api/v1/codigos/generar-interno` | catalogo.editar |
| GET | `/api/v1/codigos/{codigo}` | catalogo.ver (resolución de código → presentación) |
| POST | `/api/v1/codigos/analizar-gs1` | catalogo.ver |
| GET | `/api/v1/productos/{id}/equivalentes` | catalogo.ver |
| POST/DELETE* | `/api/v1/productos/{id}/equivalencias-manuales` | catalogo.editar (*DELETE inactiva la regla manual) |
| POST | `/api/v1/precios/cambio-masivo` (con `vista_previa=true`) | catalogo.precios |
| GET | `/api/v1/catalogo-maestro` | catalogo.ver |
| POST | `/api/v1/importaciones` · `/{id}/mapeo` · `/{id}/validar` · `/{id}/aplicar` | catalogo.importar |
| GET | `/api/v1/catalogo/sincronizacion?desde=` | catalogo.ver (para la caché de la caja, fase 2) |

## 10. Pruebas clave

1. EAN-13 válido e inválido (incluye casos con dígito 0).
2. Código duplicado en la misma empresa → error claro; en otra empresa → permitido.
3. Producto del catálogo maestro: al crearlo, la empresa no puede modificar el maestro, solo su copia.
4. Firma de equivalencia: "Acetaminofén 500 mg tableta" de dos laboratorios → equivalentes; 500 mg vs 250 mg → no; tableta vs jarabe → no; combinación acetaminofén + cafeína vs acetaminofén solo → no.
5. Exclusión manual quita un equivalente automático; agregado manual suma uno.
6. Usuario sin `ver.costos` no recibe margen ni costo.
7. Importación con columnas desordenadas, duplicados y errores produce el reporte esperado.
8. Inactivar un producto con historia funciona; borrarlo es imposible.
