> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 7. Sistema de diseño de la interfaz

La interfaz debe verse y comportarse **como los bocetos aprobados** (lienzo "CloudFarma – Pantallas", exportado como imágenes en [bocetos/](bocetos/README.md)): caja de venta de escritorio, caja en tablet, inicio del administrador y los 14 módulos del menú. Esta sección fija los valores exactos.

### 7.1 Principios visuales

1. **Sobrio y clínico:** fondo claro, superficies blancas, un verde azulado como color de marca.
2. **El color significa algo:** verde = bien/vigente, ámbar = atención, rojo = problema/vencido, azul = fórmula (Rx), morado = controlado, celeste = refrigerado. **Nunca solo color:** siempre va con texto ("12 días", "Rx", "Controlado").
3. **La información farmacéutica siempre a la vista:** lote, vencimiento y ubicación junto a cada producto.
4. **Densidad en escritorio, amplitud en tablet:** el mismo diseño con tamaños distintos.
5. **Sin adornos:** sin degradados decorativos, sin emojis como íconos, sin sombras exageradas.

### 7.2 Paleta de colores

**Base**

| Token | Valor | Uso |
|---|---|---|
| `color-marca` | `#0E7C66` | Botón principal, foco del buscador, selección, barras de gráficos |
| `color-marca-oscuro` | `#0F2A24` | Barra superior, menú lateral, chip activo |
| `color-marca-medio` | `#173A32` | Botones sobre fondo oscuro |
| `color-borde-oscuro` | `#2A5148` | Bordes sobre fondo oscuro |
| `color-menta` | `#2BB596` | Ítem activo del menú, "Lector listo", indicador en línea |
| `color-texto-sobre-oscuro` | `#E6F0ED` | Texto en menú y barra superior |
| `color-texto-apagado-oscuro` | `#9FBDB5` / `#B9D2CB` | Texto secundario sobre oscuro |
| `color-fondo` | `#F4F7F6` | Fondo de la aplicación |
| `color-superficie` | `#FFFFFF` | Tarjetas, paneles, tablas |
| `color-superficie-suave` | `#F7FAF9` / `#FAFCFB` / `#F3F8F6` | Encabezados de tabla, pie del carrito, recuadros informativos |
| `color-seleccion` | `#E8F4F0` | Fila seleccionada (con borde izquierdo de 3–4 px en `color-marca`) |
| `color-texto` | `#12201C` | Texto principal |
| `color-texto-secundario` | `#3E4F48` | Texto de apoyo |
| `color-texto-apagado` | `#56665F` | Etiquetas, subtítulos, encabezados de tabla |
| `color-borde` | `#DDE6E2` | Bordes de tarjetas |
| `color-borde-campo` | `#C9D6D1` | Bordes de campos y botones secundarios |
| `color-divisor` | `#EDF2F0` | Líneas entre filas |

**Estados (fondo / texto)**

| Estado | Fondo | Texto | Ejemplo |
|---|---|---|---|
| Verde (vigente, al día, en rango) | `#E3F3EE` | `#0B5747` | "● vence 08/2027", "Al día" |
| Ámbar (atención, por vencer, pendiente) | `#FFF3DC` | `#7A3E00` | "47 días", "Pendiente" |
| Rojo (urgente, vencido, mora) | `#FDECEA` | `#8A1C12` | "12 días", "En mora" |
| Rojo fuerte (vencido) | `#8A1C12` | `#FFFFFF` | "Vencido" |
| Rojo de texto (descuentos, faltantes) | — | `#B42318` | "−$4.200" |
| Azul (fórmula, Rx, información) | `#DCE8FB` | `#1D4A9E` | "Rx · fórmula pendiente" |
| Morado (controlado) | `#F3E3F7` | `#6B1F7A` | "Controlado" |
| Celeste (refrigerado) | `#E1F1FB` | `#0B5A86` | "Refrigerado" |
| Neutro | `#ECEFEE` | `#33443F` | "Sin acción", "Pagado" |
| Aviso (banner) | `#FFF4E5`, borde `#F3C98B` | `#5A2E00`; botón `#9A4D00` | "Agotado", "3 documentos sin enviar a la DIAN" |

**Colores por categoría** (miniatura cuando el producto no tiene foto)

| Categoría | Fondo | Texto |
|---|---|---|
| Éticos | `#DCE8FB` | `#1D4A9E` |
| Populares | `#E3F3EE` | `#0B5747` |
| Cuidado personal | `#EFE6FA` | `#5B2C91` |
| Bebé | `#FFF0E0` | `#8A4300` |
| Servicios | `#ECEFEE` | `#33443F` |

Todo texto cumple contraste **4,5:1** (3:1 a 24 px o más).

### 7.3 Tipografía

| Uso | Fuente | Tamaño / peso |
|---|---|---|
| Títulos, cifras grandes, total de la venta, logo | **Space Grotesk** | 18–38 px, 600–700 |
| Todo lo demás | **Inter** | 11–17 px, 400–700 |
| Título de página | Space Grotesk | 26–28 px, 700 |
| Título de tarjeta | Space Grotesk | 17–18 px, 600–700 |
| Cifra de indicador | Space Grotesk | 25–28 px, 700 |
| Total de la caja | Space Grotesk | 36–38 px, 700 |
| Texto de tabla | Inter | 13 px |
| Etiquetas de sección | Inter | 11–12 px, 600, MAYÚSCULAS, espaciado 0,6 px |

### 7.4 Espaciado, radios y tamaños

- Escala de espaciado: **4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28 px**.
- Radios: chips y badges **999 px** (píldora); botones y campos **8–10 px**; tarjetas **14 px**; tarjetas de tablet **16 px**.
- Alturas de botón: escritorio **32–40 px** (cobrar: **52 px**); tablet **44–64 px**.
- Área táctil mínima: **44 px** en tablet.

### 7.5 Componentes base

| Componente | Especificación |
|---|---|
| **Botón principal** | Fondo `color-marca`, texto blanco 14 px 600, radio 10 px |
| **Botón secundario** | Fondo blanco, borde `#C9D6D1`, texto `#12201C` 600 |
| **Botón sobre oscuro** | Fondo `#173A32`, borde `#2A5148`, texto `#E6F0ED`; atajo en `#9FBDB5` entre paréntesis |
| **Chip de filtro** | Píldora 32–36 px; inactivo blanco con borde; activo `#0F2A24` con texto blanco |
| **Selector segmentado** | Contenedor blanco con borde; opción activa con fondo `color-marca` y texto blanco (vistas, presentaciones) |
| **Badge de estado** | Píldora 11–12 px 600 con colores de la tabla de estados |
| **Tarjeta** | Blanca, borde `#DDE6E2`, radio 14 px, padding 16–18 px |
| **Indicador (KPI)** | Tarjeta con etiqueta 13 px, cifra en Space Grotesk 25–28 px y línea de comparación ("▲ 12 % vs. viernes pasado") en verde/rojo/ámbar |
| **Tabla** | Encabezado `#F7FAF9` 12 px `#56665F`; filas 13 px con divisor `#EDF2F0`; fila seleccionada `#E8F4F0` con borde izquierdo de marca |
| **Banner de aviso** | Fondo `#FFF4E5`, borde `#F3C98B`, ícono de alerta, botón de acción `#9A4D00` |
| **Panel deslizable (tablet)** | Panel blanco sobre velo `rgba(15,42,36,0.35)`, sombra lateral |
| **Atajo de teclado** | `kbd` con fondo `#EEF3F1`, borde `#C9D6D1`, texto 700 |
| **Miniatura sin foto** | Cuadro del color de su categoría con **iniciales** del producto y la **forma farmacéutica** |

### 7.6 Íconos

Íconos de trazo (línea) de un mismo juego (por ejemplo Lucide), 16–22 px. Nunca emojis. Íconos solos llevan `aria-label`.

### 7.7 Formatos de datos en pantalla

| Dato | Formato |
|---|---|
| Dinero | `$1.850.000` (sin decimales) |
| Existencia mixta | `2 cajas + 37 u`; `8 cajas + 4 u`; `18 u`; `Agotado` |
| Vencimiento | `● vence 08/2027`, `● vence en 21 días`, `12 días` |
| Lote y ubicación | `Lote IB402 · Vitrina A-2` |
| Fecha corta | `27 nov`, `mié 25` |
| Porcentajes | `28 %` (con espacio) |
| Temperatura | `21,4 °C · 55 %` |
| Documento de identidad en listas | `CC ****4231` (enmascarado) |
| Teléfono en listas | `300 ··· 4521` (enmascarado) |

### 7.8 Adaptación por dispositivo

| Dispositivo | Ancho | Distribución |
|---|---|---|
| **Escritorio** | ≥ 1400 px (diseño base 1440) | Menú lateral fijo de 248 px; caja en **3 columnas** |
| **Tablet horizontal** | 1180–1366 px (diseño base 1280 × 800) | Caja en **2 columnas**; detalle como **panel deslizable**; íconos grandes por defecto; sin barra de atajos |
| **Tablet vertical / celular** | < 900 px | **1 columna**; venta como barra inferior con total que se expande; menú colapsado |

Todas las páginas de módulos son **fluidas**: tablas anchas con desplazamiento horizontal dentro de su tarjeta, barras de herramientas que se acomodan en varias líneas y el menú que se apila en pantallas angostas.

### 7.9 Accesibilidad

- Elementos interactivos reales (`button`, `a`, `input` con `label`).
- Navegación completa con teclado en escritorio; foco visible.
- Gráficos con descripción textual (`role="img"` y `aria-label`).
- Estados con texto además de color.
- Sonidos de la caja con alternativa visual.
