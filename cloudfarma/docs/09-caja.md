> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 9. Pantalla de Caja (venta)

> Esta es la pantalla más importante de CloudFarma. Se construye **exactamente** como el boceto aprobado "Caja · venta (escritorio)", con tres columnas: **catálogo**, **detalle del producto** y **venta actual**.

### 9.1 Distribución general (escritorio, diseño base 1440 × 900)

```
┌──────────────────────────────────────── BARRA SUPERIOR (56 px, #0F2A24) ───────────────────────────────────────┐
│ CloudFarma │ Caja 1 · Sede Centro · Turno de Laura │ [Terminal autorizada] [Lector listo] [● En línea · DIAN al día] │
│                                                    [2 en espera (F6)] [Ingreso / retiro] [Abrir cajón] [Salir (Esc)] │
├───────────────────── CATÁLOGO (flexible) ─────────────┬──── DETALLE (320 px) ────┬──── VENTA (500 px) ──────────┤
│ Cantidad  Buscar · prefijos 5u, 2b, 1c                │  ┌────────────────────┐  │ Cliente (F4)   Documento     │
│ [ 1 ]   [ Escanea o escribe nombre, principio…  ]     │  │        IB          │  │ Consumidor     Tiquete POS   │
│ (★ Rápidos)(Más vendidos)(Éticos)(Populares)(…)      │  │ Tableta · sin foto │  │ final          electrónico   │
│ [Lista][Íconos pequeños][Íconos grandes]              │  └────────────────────┘  │ Vendedor ▾     Lista precios▾│
│ ┌───────────────────────────────────────────────────┐ │ Ibuprofeno 400 mg        ├──────────────────────────────┤
│ │ Producto            Lotes     Existencia   Precio │ │ Ibuprofeno · tab. recub. │▌Ibuprofeno 400 mg   $2.800  │
│ │ AC Acetaminofén…   Sin lotes  Agotado    Agotado  │ │ Lab. Sur · INVIMA …      │▌[Caja x50][Blíster x10][Unid]│
│ │ AC Acetaminofén…   2 lotes    1 caja+64u $14.200  │ │ ┌──────────────────────┐ │▌1 × Blíster… Lote IB402 ·   │
│ │▌IB Ibuprofeno…     2 lotes    8 cajas+4u $12.500  │ │ │📍 Ubicación          │ │▌Vitrina A-2 ● vence 08/2027 │
│ │ LO Loratadina…     3 lotes    6 cajas    $6.900   │ │ │  Vitrina A · nivel 2 │ │▌Quedan: 7 cajas + 44 u      │
│ │                                 −20 % por vencer  │ │ └──────────────────────┘ │ Acetaminofén… Lab. Norte $1.000│
│ │ AM Amoxicilina [Rx] 1 lote    3 cajas+20u $18.000 │ │ PRESENTACIONES           │ Suero oral 500 mL     $9.800│
│ │ IN Insulina [Rx][Refrigerado] 2 u·bajo mín.       │ │ Caja x50        $12.500  │ Liquidación −30 %           │
│ │ CL Clonazepam [Rx][Controlado] …                  │ │ Blíster x10      $2.800  │ Amoxicilina 500 mg   $18.000│
│ │ SU Suero oral …   2 lotes   18 u   $7.000 −30 %   │ │ Unidad             $300  │ [Rx · fórmula pendiente]    │
│ └───────────────────────────────────────────────────┘ │ LOTES · SALE PRIMERO …   ├──────────────────────────────┤
│ ┌─ AVISO AGOTADO ───────────────────────────────────┐ │ IB402 · 8 cajas+4u ●08/27│ [Cupón            ][Aplicar] │
│ │ Acetaminofén 500 mg x 100 (Lab. Andes) agotado.   │ │ IB517 · en bodega ●05/28 │ Subtotal · 4 productos $35.800│
│ │ [Lab. Norte x100 · $14.200] [Lab. Sur x10 · $2.300]│ │ Elegir otro lote         │ Promociones aplicadas −$4.200│
│ │ Sede Norte: 30 u    [Dejar encargo][No se llevó…] │ │ Información para el      │ Total            $31.600     │
│ └───────────────────────────────────────────────────┘ │ cliente …                │ ▬▬▭▭▭ Tope tiquete POS 5 UVT │
│                                                       │ [Ver equivalentes y …]   │ [1 producto con fórmula…]    │
│                                                       │                          │ [En espera (F6)][Cobrar (F8)]│
├───────────────────────────────────── BARRA DE ATAJOS (38 px, blanca) ────────────────────────────────────────────┤
│ F2 Buscar · F3 Consultar precio · F4 Cliente · F6 En espera · F8 Cobrar · F9 Efectivo exacto · Supr Quitar línea │
│ · Ctrl+R Reimprimir · Ctrl+D Devolución                                                                           │
└───────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Medidas: padding del área de trabajo 14 px (vertical) y 16 px (horizontal); separación entre columnas 14 px; columnas con fondo blanco, borde `#DDE6E2` y radio 14 px.

### 9.2 Barra superior

| Elemento | Detalle |
|---|---|
| **CloudFarma** | Space Grotesk 19 px, 700 |
| **Contexto** | "Caja 1 · Sede Centro · Turno de Laura" (13 px, `#B9D2CB`) |
| **Terminal autorizada** | Píldora con borde; si la terminal no está autorizada, la caja no permite abrir turno ni facturar |
| **Lector listo** | Píldora menta. Cambia a "Lector sin señal" (ámbar) si no se detecta escaneo en la prueba inicial, o "Lector Bluetooth conectado" en tablet |
| **Estado de conexión** | Punto + texto: "En línea · DIAN al día" (verde); "Sin conexión · 3 ventas por sincronizar" (ámbar); "3 documentos sin enviar a la DIAN · 20 h" (rojo si quedan menos de 6 horas) |
| **N en espera (F6)** | Abre la lista de ventas en espera |
| **Ingreso / retiro** | Movimiento de efectivo que no es venta (con motivo; retiro puede exigir supervisor) |
| **Abrir cajón** | Exige motivo y, por defecto, autorización del supervisor; genera notificación al dueño ([F2]) |
| **Salir (Esc)** | Cierra la caja sin cerrar el turno (para cerrar turno, ir a Turnos) |

### 9.3 Columna 1: catálogo

**Fila de búsqueda**

- **Cantidad** (84 px de ancho): número que se aplica al próximo producto. Vuelve a 1 después de agregar.
- **Buscador** (borde de 2 px en `color-marca`, 46 px de alto, 16 px de texto): placeholder *"Escanea o escribe nombre, principio activo o código"*. Etiqueta superior: *"Buscar · prefijos 5u, 2b, 1c"*.
- El buscador **siempre recupera el foco** después de cualquier acción (ver 9.7).

**Prefijos rápidos** (escribir antes de escanear o de Enter):

| Prefijo | Efecto |
|---|---|
| `5u` | 5 unidades sueltas |
| `2b` | 2 blísteres |
| `1c` | 1 caja (igual que escanear el código de la caja) |
| `6*` | Multiplica la cantidad: 6 de la presentación escaneada |

**Categorías** (chips): ★ Rápidos · Más vendidos · Éticos · Populares · Cuidado personal · Bebé · Dispositivos · Servicios. "★ Rápidos" son los que la droguería elige (bolsas, servicios, fracciones frecuentes). "Más vendidos" se calcula solo (del día).

**Selector de vista** (segmentado): **Lista** · **Íconos pequeños** · **Íconos grandes**. Se recuerda por usuario y por terminal. Escritorio: Lista por defecto; tablet: Íconos grandes.

**Vista Lista** (tabla con desplazamiento interno):

| Columna | Contenido |
|---|---|
| Producto | Miniatura 34 px (foto o iniciales con color de categoría) · **nombre con concentración** · presentación y laboratorio en gris · badges Rx / Controlado / Refrigerado |
| Lotes | Badge "2 lotes" con el color del semáforo del lote que sale primero; "Sin lotes" o "No aplica" (servicios) |
| Existencia | Formato mixto: "1 caja + 64 u", "2 u · bajo mínimo", "Agotado" |
| Precio | Precio de la presentación principal; si hay promoción, línea roja debajo ("−20 % por vencer", "−30 % liquidación"); si está agotado, "Agotado" |

- Clic o flechas + Enter seleccionan; Enter agrega.
- La fila seleccionada se resalta (`#E8F4F0` + borde izquierdo) y **actualiza el panel de detalle**.
- Las filas agotadas tienen fondo cálido `#FFFBF5`.

**Vista Íconos pequeños / grandes** (tarjetas):

- Pequeños: 3 columnas en escritorio (6 si la columna es más ancha), tarjeta ≥ 140 px de alto, miniatura 60 px.
- Grandes: 2 columnas en escritorio, 3 en tablet, tarjeta ≥ 230 px, miniatura 110–120 px.
- Cada tarjeta: miniatura con **número de lotes en la esquina** (círculo con color del semáforo), nombre, presentación (solo en grandes), badges, precio y existencia.
- **Toque largo / clic derecho:** despliega Caja / Blíster / Unidad para agregar esa presentación.
- Agotado: tarjeta atenuada con borde ámbar y texto **"Agotado · ver equivalentes"** (nunca bloqueada sin salida).

**Rendimiento:** lista virtual (solo se dibujan las filas/tarjetas visibles), miniaturas livianas cargadas al aparecer y guardadas en caché local.

**Aviso de agotado y equivalencias** (banner ámbar al pie del catálogo, aparece cuando el producto buscado no tiene existencia):

- Texto: **"Acetaminofén 500 mg x 100 (Lab. Andes) agotado."** Equivalentes con existencia:
- Botones de equivalentes con laboratorio, presentación y precio (un clic agrega).
- Existencia en otras sedes: "Sede Norte: 30 u" (enlace para solicitar traslado).
- **[Dejar encargo]** ([F2]) y **[No se llevó nada]** (botón ámbar oscuro): registra la venta perdida.

### 9.4 Columna 2: detalle del producto (320 px)

Muestra el producto seleccionado en el catálogo o la última línea agregada.

| Bloque | Contenido |
|---|---|
| **Foto** (150 px de alto) | Foto principal o miniatura grande con iniciales y "Tableta · sin foto cargada" |
| **Identificación** | Nombre con concentración (Space Grotesk 18 px) · principio activo y forma · laboratorio · INVIMA |
| **Ubicación** (bloque oscuro destacado) | Ícono de ubicación + "Ubicación" + **"Vitrina A · nivel 2"** en 15 px 700. Es lo que le dice al cajero dónde está el producto |
| **Presentaciones** | Lista con precio: Caja x50 $12.500 · Blíster x10 $2.800 · Unidad $300 |
| **Lotes · sale primero el de arriba** | Lote, existencia y vencimiento con color (IB402 · 8 cajas + 4 u · ● vence 08/2027; IB517 · en bodega · ● vence 05/2028). Enlace **"Elegir otro lote"** |
| **Información para el cliente** | Texto de campos libres de la ficha (venta libre/fórmula, indicaciones del empaque). Es información de apoyo, no recomendación médica |
| **Ver equivalentes y precios** | Abre la lista de equivalentes aunque haya existencia (para ofrecer opciones más económicas) |

### 9.5 Columna 3: venta actual (500 px)

**Cabecera** (cuadrícula de 2 columnas):

| Campo | Detalle |
|---|---|
| Cliente (F4) | "Consumidor final" por defecto; cédula + Enter busca o crea |
| Documento | **Automático**: "Tiquete POS electrónico" o "Factura electrónica" (ver 9.10) |
| Vendedor / asesor | Selector; por defecto el cajero. Base para comisiones |
| Lista de precios | Selector; por defecto la del cliente o "Público general" |

**Líneas de la venta**

- La línea seleccionada se muestra con fondo `#F3F8F6` y borde izquierdo de 4 px en `color-marca`.
- Cada línea muestra:
  - **Nombre** (14 px, 600) y **total de la línea** a la derecha (15 px, 700).
  - En la línea seleccionada de un producto fraccionable: **selector Caja x50 / Blíster x10 / Unidad**. Al cambiarlo se recalculan precio, total y existencia restante.
  - Detalle: `cantidad × presentación a precio · Lote · Ubicación · ● vencimiento` (color del semáforo).
  - **Quedan:** existencia que quedará después de la venta ("7 cajas + 44 u").
  - **Notas** según el caso:
    - Promoción aplicada en rojo: "Liquidación por vencimiento −30 % ($4.200 menos)".
    - Fórmula: badge azul "Rx · fórmula pendiente".
    - Controlado: badge morado "Controlado · registro pendiente".
- Controles: − / + cantidad, **Supr** para quitar (con supervisor si aplica).
- Escanear de nuevo el mismo producto **suma cantidad** en la misma línea (configurable).

**Pie del carrito** (fondo `#FAFCFB`):

1. **Cupón** (campo + "Aplicar") [F2 para cupones; el campo se muestra desde el MVP si hay promociones con código].
2. **Subtotal · N productos** (valor antes de promociones).
3. **Promociones aplicadas** en rojo (−$4.200).
4. **Total** (Space Grotesk 36 px).
5. **Barra del tope de 5 UVT**: progreso del total frente al tope del tiquete POS, con el texto *"Tope tiquete POS: 5 UVT ($261.870). Faltan $230.270; al superarlo se emite factura electrónica."*
6. **Aviso de fórmula** (azul): "1 producto con fórmula: se piden los datos al cobrar."
7. Botones: **En espera (F6)** (secundario) y **Cobrar $31.600 (F8)** (principal, 52 px, 18 px de texto).

### 9.6 Barra de atajos (38 px)

`F2` Buscar · `F3` Consultar precio · `F4` Cliente · `F6` En espera · `F8` Cobrar · `F9` Efectivo exacto · `Supr` Quitar línea · `Ctrl+R` Reimprimir · `Ctrl+D` Devolución.

Todas las acciones de la caja se pueden hacer **sin mouse**.

### 9.7 Escaneo de códigos de barras

**Detección**

- Los lectores USB/Bluetooth funcionan como teclado: escriben el código y un Enter.
- CloudFarma distingue **escaneo** (caracteres en ráfaga, < 30 ms entre teclas, terminados en Enter) de **escritura humana**.
- Escaneo → agrega directo al carrito. Escritura → muestra sugerencias en el catálogo.
- **Captura de respaldo:** si el foco quedó en otro elemento y llega una ráfaga, se dirige igual al carrito. **Cero escaneos perdidos.**

**Búsqueda local**

- El catálogo de la sede (códigos, presentaciones, precios, lotes, ubicaciones, promociones vigentes) se guarda en el navegador (IndexedDB).
- Búsqueda local **< 100 ms**, también sin internet. Sincronización en segundo plano.

**Al escanear**

1. El código identifica la **presentación exacta** (caja, blíster o unidad), con su precio.
2. Se asigna el lote por **FEFO** (o el de la caja abierta si es venta suelta) y se muestra con su color.
3. Se aplican precio del cliente y promociones vigentes.
4. Si el producto ya está en el carrito con la misma presentación y lote, **suma cantidad**.
5. **Confirmación:** pitido corto si todo está bien, tono distinto si hay un problema; la línea se resalta un instante; el total se actualiza.

**GS1 DataMatrix (código 2D)**

- Si el lector es 2D y el empaque trae DataMatrix, CloudFarma interpreta producto (GTIN), **lote** y **vencimiento**, y descuenta **exactamente ese lote**.
- Se recomienda vender a los clientes **lectores 2D**.

**Configuración del lector**

- Pantalla de prueba en Configuración: el usuario escanea y el sistema confirma sufijo Enter y distribución de teclado correcta.

### 9.8 Venta por unidades mínimas (fraccionada)

**Reglas del producto**

- Marca **"Venta fraccionada"** en la ficha, con unidad mínima (tableta, cápsula, sobre).
- Presentaciones con **código de barras propio y precio propio**.
- Productos no fraccionables (jarabes, cremas) no muestran selector.

**Formas de vender fracciones** (se combinan):

1. **Selector en la línea:** al escanear la caja aparece `[Caja x50] [Blíster x10] [Unidad]`; teclas 1, 2, 3 para elegir sin soltar el lector. Si no se toca, queda la presentación escaneada.
2. **Prefijo:** `5u` + escaneo = 5 unidades.
3. **Códigos internos para fracciones:** CloudFarma genera códigos para blíster y unidad e imprime **etiquetas** o una **tarjeta de códigos plastificada** para el mostrador.
4. **Cambio en la línea:** se cambia la presentación y se recalcula.

**Cajas abiertas** (por lote):

- La existencia de cada lote se lleva como **cajas cerradas + unidades en caja abierta**.
- **RN-INV-05.** La venta por unidades consume primero las unidades de la caja abierta; si se agotan, "abre" una caja cerrada.
- **RN-INV-06.** Para ventas sueltas, el lote que se descuenta es **el de la caja abierta**, aunque otro lote venza antes; el FEFO decide **qué caja se abre a continuación**.
- **RN-INV-07.** Una caja completa solo se vende de las cajas **cerradas**.
- Existencia mostrada: **"2 cajas + 37 u"**.

**Precio de cantidades mixtas** (configurable por droguería):

| Regla | Ejemplo: 15 tabletas, blíster x10 |
|---|---|
| **Optimizar** | 1 blíster + 5 unidades, cada parte a su precio |
| **Todo a precio de unidad** | 15 × precio unidad |

**Nunca** se cobra una cantidad suelta al precio de la presentación mayor ("caja y media a precio de caja").

**Normativa:** [POR VERIFICAR] requisitos de la venta fraccionada (información de lote y vencimiento entregada al cliente). Si aplica, el comprobante o una etiqueta pequeña incluye nombre, concentración, lote y vencimiento de lo vendido suelto.

### 9.9 Manejo de problemas sin frenar la venta

**Regla de oro:** un problema con un producto **no bloquea** el resto de la venta; lo pendiente se resuelve al cobrar.

| Situación | Comportamiento |
|---|---|
| Código no encontrado | Aviso discreto: buscar en el **catálogo maestro** y crearlo con un clic, **asignar el código** a un producto existente, o buscar a mano (según permisos) |
| Sin existencia | Banner de **equivalentes**; existencias en otras sedes; "Dejar encargo"; "No se llevó nada" registra la **venta perdida** |
| Lote vencido | Se salta al siguiente lote válido; si no hay, se bloquea con aviso |
| Medicamento con fórmula | La línea se marca "Rx · fórmula pendiente"; los datos se piden al cobrar |
| Controlado | La línea se marca; **el cobro se bloquea** hasta completar el registro |
| Refrigerado / controlado | Badge de color para que el cajero lo note |
| Precio bajo el costo | Solo con liquidación configurada o autorización del supervisor |
| Existencia insuficiente para la cantidad | Avisa cuántas hay; permite vender lo disponible y registrar el faltante como venta perdida parcial |

### 9.10 Documento electrónico automático

- **RN-CAJ-01.** Si el total **no supera 5 UVT** y el cliente no pide factura → **tiquete POS electrónico**.
- **RN-CAJ-02.** Si el total **supera 5 UVT** o el cliente **pide factura** → **factura electrónica** con los datos del adquirente. El sistema lo indica en la cabecera ("Documento") y exige los campos obligatorios.
- El tope se calcula con el **parámetro UVT del año** (2026: $52.374 → 5 UVT = $261.870).
- **Decidido (ADR-012):** las reglas anteriores aplican al modo **POS electrónico**. En modo **Básico** sale un comprobante de venta interno y en modo **Facturación electrónica**, factura en toda venta. Detalle: [fase-2/F2-00-facturacion.md](fase-2/F2-00-facturacion.md).

### 9.11 Ventanas de la venta

> Flujos detallados: [fase-2/F2-01-flujos-caja.md](fase-2/F2-01-flujos-caja.md). Bocetos aprobados de cobro, fórmula, cliente y devolución: [bocetos/](bocetos/README.md) (05 a 08).

**Cobro (F8)** [MVP]

- Efectivo seleccionado por defecto; botones de billetes ($10.000, $20.000, $50.000, $100.000) y **"Exacto" (F9)**; cambio en grande.
- **Pago mixto** sin límite de métodos (efectivo, Nequi, Daviplata, Bancolombia, tarjeta, Sistecrédito, Addi, etc., según los activos en Configuración), con indicador "Pagado / Falta".
- **Crédito:** abono inicial, cuotas o abonos libres, periodicidad (diaria, semanal, quincenal, mensual) y fecha límite (DIAN) en factura a crédito.
- Si hay productos con fórmula o controlados, **primero** se abre su ventana.
- **Comprobante:** ¿Cómo quiere su comprobante? → Impreso · QR en pantalla · WhatsApp · Correo · Ninguno (opción por defecto configurable; se recuerda la preferencia del cliente).
- Autorizaciones de datos en dos casillas separadas: ☑ enviar comprobante · ☐ recibir promociones (desmarcada).
- **Enter** finaliza; la caja queda limpia con el foco en el buscador.

**Fórmula y controlados** [MVP]

- Paciente (documento, nombre), **médico del directorio** (nombre, registro profesional; buscar o crear), número de fórmula, fecha, **foto de la fórmula** (cámara o archivo).
- Para controlados, campos adicionales según la norma [POR VERIFICAR]; el cobro queda bloqueado hasta completarlos.
- Los datos quedan como **dato sensible** (RG-18).

**Cliente rápido (F4)** [MVP]

- Cédula/NIT + Enter: si existe, lo trae; si no, formulario corto.
- Tiquete POS: nombre e identificación. Factura electrónica: campos obligatorios marcados en rojo.

**Autorización del supervisor** [MVP]

- Se abre ante una acción protegida (6.3). El supervisor se identifica con **clave o huella (WebAuthn)** en el mismo dispositivo. Motivo obligatorio. Queda en auditoría.

**Código no encontrado** [MVP] · **Selector de lote** [MVP] · **Ventas en espera** (lista con hora, cliente y total) [MVP] · **Devolución / nota crédito** (buscar venta, elegir líneas y motivo; regresa al **mismo lote**) [MVP] · **Consultar precio (F3)** sin agregar [MVP] · **Encargo** [F2].

### 9.12 Comprobante digital

- El QR **no contiene toda la información**: contiene un **enlace único, largo y aleatorio** a la página pública del comprobante: `https://cloudfarma.co/c/{token}`.
- Página del comprobante: logo y datos de la droguería, productos, cantidades, precios, descuentos, total, **descarga PDF** (y XML si es factura), y el **QR/enlace de verificación de la DIAN**.
- No muestra la cédula completa; páginas no indexables por buscadores; opción configurable de pedir los últimos 4 dígitos de la cédula para clientes identificados.
- El mismo enlace se usa para QR, WhatsApp, correo y pie del tiquete impreso.
- **WhatsApp [MVP]:** enlace de WhatsApp (gratis) que abre WhatsApp Web con el número del cliente y el mensaje redactado; el cajero pulsa enviar. **[F2]:** envío automático por la API oficial de WhatsApp Business con plantilla aprobada, con cupo por plan.
- **Visor de cliente [F2]:** segunda pantalla o tablet barata que muestra los productos en vivo y el QR al final.
- Cada envío queda registrado: canal, destino, fecha y estado; botón de **reenviar** desde el historial.

### 9.13 Impresión y cajón (100 % navegador en el MVP)

| Conector | Cómo funciona | Cuándo |
|---|---|---|
| **Navegador** [MVP] | Tiquete HTML/CSS de 80 o 58 mm; Chrome/Edge con acceso directo `--kiosk-printing` (impresión silenciosa en la impresora predeterminada); cajón por la opción del driver "abrir cajón al imprimir" | Computadores |
| **Impresora en la nube** [F2] | Star CloudPRNT o Epson Server Direct Print: la impresora consulta a CloudFarma y descarga los trabajos; cajón por comando (solo en efectivo); estado de la impresora | Tablets, impresión remota, control fino del cajón |
| **Agente local** [F3, solo si se necesita] | Servicio de Windows (.NET) emparejado con token, escucha solo en `127.0.0.1` | Hardware especial |

**Limitaciones conocidas del conector navegador:** el cajón se abre en cada impresión; solo imprime en la impresora predeterminada; no funciona en tablets. Por eso la impresión va detrás de un **servicio con conectores** (15.6): el resto del sistema solo dice "imprime este comprobante en la Caja 1".

### 9.14 Sin internet

- La caja es una **PWA**: guarda catálogo, precios, promociones y lotes de la sede.
- Las ventas sin conexión se guardan en una **cola local** con identificador único (idempotencia) y se sincronizan al volver.
- Los documentos electrónicos emitidos sin validación previa se transmiten **dentro del plazo de contingencia** (48 horas); la barra superior muestra el conteo y el tiempo restante.
- La impresión con el conector navegador funciona sin internet.
- Límites: sin internet no se consultan existencias de otras sedes, no se envía WhatsApp automático y no se usan cupones de un solo uso (para evitar uso doble en dos cajas).

### 9.15 Caja en tablet (boceto "Caja · venta (tablet horizontal)", 1280 × 800)

- **Barra superior 64 px:** CloudFarma · "Tablet 2 · Sede Centro · Laura" · "● En línea · lector Bluetooth conectado" · [2 en espera] · [⋯ más opciones] (botones de 48 px).
- **Dos columnas:** catálogo (flexible) y venta (440 px).
- **Catálogo:** buscador de 52 px, botón **Cámara** (escanear con la cámara), selector Íconos / Lista, chips de 44 px, **íconos grandes en 3 columnas** (tarjetas de 244 px, miniatura 110 px). Texto de ayuda: *"Toca un producto para ver su detalle · mantén presionado para elegir caja, blíster o unidad"*.
- **Detalle como panel deslizable** (384 px) sobre el catálogo, con velo oscuro; botón **Cerrar**; ubicación destacada; **botones grandes de presentación con precio** (Caja / Blíster / Unidad) para agregar directo; existencia.
- **Venta:** cliente y vendedor como botones grandes (52 px); líneas con **− / + de 48 px**; selector de presentación de 44 px; **deslizar a la izquierda para quitar** (botón rojo "Quitar"); total 38 px; **En espera** y **Cobrar** de 64 px.
- **Sin barra de atajos.** Teclado numérico en pantalla para cantidades. Ventanas como paneles que suben desde abajo.
- **Lector Bluetooth** recomendado (comportamiento de teclado); verificar en los modelos recomendados que el teclado de pantalla no se oculte.
- **Impresión:** impresora en la nube o comprobante digital (el conector navegador no sirve en tablets).

### 9.16 Metas de rendimiento de la caja

| Meta | Valor |
|---|---|
| Escaneo → línea visible | **< 100 ms** |
| Venta típica de 3 productos en efectivo | **< 15 s** de principio a fin |
| Escaneos perdidos | **0**, aunque el foco esté en otro lado |
| Funcionamiento sin internet | Venta, cobro e impresión |
| Apertura de la caja con catálogo de 6.000 productos | < 3 s con caché |
