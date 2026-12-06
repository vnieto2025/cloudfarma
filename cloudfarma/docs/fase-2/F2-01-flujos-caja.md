# F2-01 · Flujos de la caja

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Pantalla base: [09-caja.md](../09-caja.md) · Facturación: [F2-00-facturacion.md](F2-00-facturacion.md) · Bocetos: [docs/bocetos/](../bocetos/README.md) (05 a 08)

Este documento dice **qué pasa, en qué orden y qué se valida** en cada acción de la caja. El aspecto visual está en los bocetos; la distribución de la pantalla, en la sección 9. Cuando algo aquí contradiga un boceto en lo visual, manda el boceto; en reglas y validaciones, manda este documento.

---

## 0. Convenciones

### 0.1 Estados de una venta

```
borrador ──(F6)──► en_espera ──(retomar)──► borrador
   │
   └──(F8 Cobrar)──► en_cobro ──(Esc)──► borrador
                        │
                        └──(Enter / Finalizar)──► finalizada ──► (devolución parcial/total) ──► con_devolucion
                                                       └──(anulación)──► anulada
```

- `borrador` y `en_espera` viven en el **navegador** (IndexedDB de la PWA) y en el servidor como **ventas abiertas** de la caja (para recuperarlas si se cierra la pestaña o se cambia de equipo). No mueven inventario ni dinero.
- Solo `finalizar` mueve inventario, caja y genera `documento_venta` (una transacción).
- `anulada` y `con_devolucion` se logran **con documentos**, nunca editando la venta (RG-01).

### 0.2 Atajos (únicos en toda la caja)

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| F2 | Foco al buscador | F8 | Cobrar |
| F3 | Consultar precio | F9 | Efectivo exacto (en cobro) |
| F4 | Cliente | Supr | Quitar línea seleccionada |
| F6 | Poner en espera / ver en espera | Ctrl+R | Reimprimir último comprobante |
| ↑ / ↓ | Moverse entre líneas | Ctrl+D | Devolución |
| + / − | Cantidad de la línea seleccionada | Esc | Cerrar ventana / volver |
| Enter | Confirmar | Ctrl+L | Selector de lote de la línea |

En tablet, todo lo anterior existe como botón (sección 9.15).

### 0.3 Reglas generales de las ventanas

- Una ventana a la vez; **Esc** siempre cierra sin perder lo escrito en la venta.
- Al cerrar cualquier ventana el foco vuelve al **buscador**.
- Ninguna ventana se abre sola por un error de un producto: lo pendiente se resuelve **al cobrar** (regla de oro, 9.9).
- Todo dinero en pesos enteros; todo cálculo de totales en el **servidor** y replicado en la PWA con la misma función (pruebas comparan ambos).

---

## 1. Apertura y cierre de turno (requisito previo)

**Apertura**
1. El cajero inicia sesión en una **terminal emparejada** (F1-02). Si la terminal no está autorizada, no puede abrir caja.
2. Si la caja no tiene turno abierto: ventana **Abrir turno** → base sugerida (`caja.base_defecto`), conteo opcional por denominación, confirmación.
3. Se crea el turno (cajero, caja, sede, base, hora). Sin turno abierto, F8 está deshabilitado y la pantalla lo indica.
4. Un cajero tiene **un** turno abierto a la vez; una caja tiene **un** turno abierto a la vez.

**Cierre (arqueo)** — detalle del módulo Turnos (11-xx); aquí solo lo que toca la caja:
1. No se puede cerrar con ventas `en_cobro`. Las ventas `en_espera` se listan y deben retomarse o descartarse (descartar queda auditado).
2. Arqueo **ciego** si está configurado (el cajero cuenta sin ver el esperado).
3. Diferencias por encima del umbral piden **autorización del supervisor** y motivo.
4. Se imprime/descarga el resumen del turno.

---

## 2. Agregar productos a la venta

### 2.1 Por escáner

1. El lector "teclea" el código + Enter en el buscador (que siempre tiene el foco).
2. El sistema detecta el tipo: EAN/UPC, código interno (prefijo 29), **GS1 DataMatrix** (trae GTIN, lote y vencimiento).
3. Busca el código en `codigo_barras` → obtiene **presentación** (unidad, blíster, caja…).
4. Agrega la línea con la cantidad del campo "Cantidad" (por defecto 1) y la deja **seleccionada**.
5. Si el mismo código se escanea de nuevo y la línea seleccionada es del mismo producto, presentación y lote, **suma 1** (no crea línea nueva). Configurable: "agrupar escaneos repetidos" (activo por defecto).
6. Si el DataMatrix trae lote, se usa **ese lote** (si existe y no está vencido) en lugar del FEFO.
7. Sonido corto de éxito; sonido distinto si falla.

### 2.2 Por búsqueda

1. Escribir ≥ 2 caracteres filtra el catálogo local (MiniSearch): nombre, principio activo, laboratorio, código.
2. Prefijos de cantidad: `5u acet` = 5 unidades; `2b` = 2 blísteres; `1c` = 1 caja.
3. ↑/↓ recorre resultados, Enter agrega el resaltado; clic también agrega.
4. Si el producto tiene varias presentaciones y no se usó prefijo, se agrega la **presentación por defecto de venta** del producto; la línea permite cambiarla.

### 2.3 Asignación de lote (FEFO)

- Al agregar, el servidor/PWA **sugiere** lotes con `asignar_salida` en modo simulación (F1-04, sin bloquear). La línea muestra el lote y la ubicación de donde sacar el producto y el semáforo de vencimiento.
- La asignación **definitiva** y con bloqueo ocurre al **finalizar** (sección 3.8). Si entre agregar y finalizar otra caja vendió ese lote, se reasigna con el siguiente FEFO y se avisa en la línea solo si cambia la ubicación física.
- Cambio manual de lote (Ctrl+L): lista de lotes con existencia, vencimiento y ubicación. Elegir un lote que **no** es el más próximo a vencer queda registrado (motivo opcional).

### 2.4 Casos especiales al agregar

| Caso | Qué pasa |
|---|---|
| Código no encontrado | Ventana "Código no encontrado": buscar en catálogo maestro y crear (permiso), asignar a producto existente (permiso) o cerrar. La venta sigue |
| Sin existencia | La línea **no** se agrega. Banner de **equivalentes** (mismo principio activo, concentración y forma, ADR-007) con existencia en la sede; existencias en otras sedes; "Dejar encargo" [F2]; "No se llevó nada" registra venta perdida |
| Existencia parcial | Avisa "Hay N"; opción vender N y registrar el faltante como venta perdida parcial |
| Lote vencido | Nunca se asigna. Si solo quedan vencidos: igual que sin existencia, y alerta de vencidos en estante al administrador |
| Requiere fórmula | Se agrega con etiqueta **"Rx · fórmula pendiente"** |
| Controlado | Se agrega con etiqueta **"Controlado · registro pendiente"**; el cobro se bloquea hasta completar |
| Refrigerado | Etiqueta azul "Cadena de frío" |
| Promoción aplicable | Se aplica sola; la línea muestra el precio original tachado y el nombre de la promoción |

### 2.5 Editar líneas

- **Cantidad:** +/−, escribir número, o cambiar presentación. Bajar a 0 = quitar.
- **Quitar línea (Supr):** libre mientras la venta está en borrador. Si el turno tiene la opción "quitar líneas requiere supervisor", pide autorización (registro antifraude).
- **Descuento manual:** por línea o al total, en % o $. Por encima del tope del rol → autorización del supervisor. Nunca bajo el costo, salvo liquidación configurada o supervisor.
- **Cambio de precio manual:** solo con permiso `caja.cambiar_precio` o supervisor.

---

## 3. Cobro (F8)

### 3.1 Antes de abrir

F8 valida en este orden y, si algo falta, abre la ventana correspondiente **primero**:

1. Hay al menos una línea.
2. Hay turno abierto.
3. **Controlados** sin registro → ventana Fórmula y controlados (bloqueante).
4. **Fórmula** pendiente → ventana Fórmula (se puede marcar "el paciente no trae fórmula" solo si la norma lo permite para ese producto y con permiso; si no, debe quitar la línea) [POR VERIFICAR norma, P-03].
5. Si el tipo de documento previsto es **factura electrónica** (F2-00 §4) y el cliente no tiene los datos obligatorios → ventana Cliente con los campos obligatorios en rojo.

### 3.2 Ventana de cobro (boceto "Caja · ventana Cobro")

Contenido, de arriba abajo:

1. **Resumen:** número de productos, subtotal, descuentos y promociones, impuestos, **total** (grande). Documento que saldrá (Comprobante de venta / Tiquete POS / Factura electrónica) y botón **"Pide factura"** (oculto en modo Básico; en modo Facturación electrónica no hace falta).
2. **Cliente:** el seleccionado o "Consumidor final", con botón "Cambiar (F4)".
3. **Medios de pago:** botones de los métodos activos de la empresa (Efectivo, Nequi, Daviplata, Bancolombia, Tarjeta, Crédito, Sistecrédito, Addi…). **Efectivo** seleccionado por defecto.
4. **Efectivo:** campo "Recibido" con foco; botones de billetes ($10.000, $20.000, $50.000, $100.000) que **suman** al recibido; **"Exacto (F9)"**. **Cambio** en grande y verde.
5. **Pagos agregados:** lista de pagos (método, valor, referencia) con quitar; barra **Pagado / Falta**.
6. **Comprobante:** ¿Cómo lo quiere? Impreso · QR en pantalla · WhatsApp · Correo · Ninguno (preseleccionado según configuración o preferencia guardada del cliente). WhatsApp y correo muestran el número/correo del cliente o un campo para escribirlo.
7. **Autorizaciones de datos** (solo si se pide número o correo): ☑ enviar comprobante · ☐ recibir promociones (desmarcada por defecto, RG-17).
8. Botones: **Cancelar (Esc)** y **Finalizar (Enter)**, este último deshabilitado mientras "Falta" > 0.

### 3.3 Pago en efectivo

1. Escribe el recibido o suma billetes. El cambio se calcula en vivo.
2. Enter con recibido ≥ total → finaliza.
3. Recibido < total en un pago **solo** efectivo → no finaliza; muestra "Falta $X".
4. El **cambio** solo existe en efectivo; si el último pago es efectivo y excede lo que falta, el excedente es el cambio. Un pago electrónico **nunca** puede exceder lo que falta.

### 3.4 Pago mixto

1. Se elige un método, se escribe el valor (por defecto propone lo que falta) y se agrega a la lista.
2. Métodos electrónicos piden **referencia** opcional (obligatoria si la empresa lo configura, p. ej. últimos 4 dígitos o número de aprobación).
3. Se pueden combinar sin límite. El orden recomendado es: electrónicos primero, efectivo al final (el efectivo cubre el resto y da cambio).
4. "Falta" llega a 0 → Finalizar se habilita.

### 3.5 Venta a crédito (plan Profesional o superior)

1. Método **Crédito** exige cliente identificado con **crédito habilitado** y cupo disponible.
2. Campos: abono inicial (puede ser 0, pagado con otros métodos en la misma ventana), modalidad (cuotas o abonos libres), periodicidad (diaria, semanal, quincenal, mensual), fecha límite.
3. Si el valor supera el cupo → autorización del supervisor.
4. Clientes con mora → aviso; vender a crédito requiere supervisor (configurable).
5. En modos con DIAN, la factura sale **a crédito** con su fecha de vencimiento.

### 3.6 Comprobante y QR

- **Impreso:** se envía al conector de impresión (9.13). El cajón se abre si hubo efectivo (en el conector navegador se abre siempre, limitación conocida).
- **QR en pantalla:** tras finalizar, la ventana muestra el QR del enlace `/c/{token}` durante 20 s o hasta Enter (y en el visor de cliente [F2]).
- **WhatsApp:** abre `wa.me/<número>?text=<mensaje con enlace>`; el cajero pulsa enviar. Se registra el envío.
- **Correo:** se envía en segundo plano.
- La preferencia de canal se guarda en el cliente identificado.

### 3.7 Finalizar (transacción)

En **una sola transacción** del servidor (o en la cola local si no hay internet, sección 9):

1. Validar idempotencia (`idempotencia` con la llave de la venta generada en la PWA).
2. Recalcular totales y promociones en el servidor; si difieren de la PWA → rechazar con "Los precios cambiaron, revise" y recargar la venta (no cobrar diferente a lo mostrado).
3. Para cada línea: `asignar_salida` con bloqueo (F1-04), respetando lote elegido.
4. Registrar venta, líneas (con lote, ubicación, costo), pagos, movimiento de caja, uso de cupones, y `documento_venta` en `pendiente` (F2-00).
5. Commit → emitir evento `venta.registrada` (facturación, impresión, mensajería, alertas de mínimos).
6. Respuesta a la PWA: número de documento previsto, token del comprobante.
7. La caja queda **limpia**, el foco en el buscador, y la venta anterior disponible para **Ctrl+R**.

Si falla por existencia (otra caja vendió la última unidad), se informa **qué línea** y se ofrece equivalentes; nada se cobra.

### 3.8 Rendimiento esperado

- Abrir la ventana de cobro: < 150 ms.
- Finalizar en línea (p95): < 800 ms hasta la caja limpia; la impresión puede llegar después.

---

## 4. Fórmula médica y controlados (boceto "Caja · ventana Fórmula médica")

### 4.1 Cuándo se abre

- Automáticamente al presionar F8 si hay líneas "Rx" o "Controlado" sin datos.
- Manualmente al hacer clic en la etiqueta de la línea.
- Una sola fórmula puede cubrir **varias líneas** de la venta (checkbox por línea dentro de la ventana).

### 4.2 Campos

| Bloque | Campos | Obligatorio |
|---|---|---|
| Paciente | Tipo y número de documento, nombre (si ya existe como cliente, se trae), teléfono opcional | Documento y nombre |
| Médico | Buscar en el **directorio de médicos** por nombre o registro profesional; si no existe, crear (nombre, registro, especialidad opcional) | Nombre y registro |
| Fórmula | Número, fecha de expedición, entidad/EPS opcional | Fecha |
| Soporte | **Foto de la fórmula** (cámara del equipo/tablet o archivo) | Configurable (obligatorio en controlados) |
| Líneas cubiertas | Lista de líneas Rx/Controlado de la venta con su cantidad formulada vs. dispensada | Al menos una |
| Controlados | Campos adicionales exigidos por la norma (p. ej. recetario oficial, número) [POR VERIFICAR P-03] | Todos los marcados |

### 4.3 Validaciones

- Fecha de fórmula no futura; antigüedad máxima configurable (p. ej. 30 días) [POR VERIFICAR].
- Cantidad dispensada ≤ cantidad formulada; si es menor, se registra **dispensación parcial**.
- Controlados: no se puede guardar con campos incompletos; el cobro sigue bloqueado.
- Datos de fórmula = **dato sensible** (RG-18): no se muestran en el comprobante ni en la página pública.

### 4.4 Al guardar

- Las etiquetas de las líneas cambian a "Rx · fórmula registrada" (verde) / "Controlado · registrado".
- Si se abrió desde F8, continúa a la siguiente validación del cobro (3.1).
- La fórmula se guarda **con la venta al finalizar**; si se cancela la venta, no queda nada (la foto subida se elimina del almacenamiento temporal en 24 h).

---

## 5. Cliente (F4) (boceto "Caja · ventana Cliente")

### 5.1 Flujo rápido

1. F4 abre la ventana con el foco en **Documento**.
2. Escribir cédula/NIT + Enter:
   - **Existe:** se muestra la ficha resumida (nombre, tipo de cliente/lista de precios, cupo de crédito, puntos [F2], preferencias de comprobante, última compra) y Enter lo asigna.
   - **No existe:** se despliega el formulario corto con el documento ya escrito.
3. Al asignar: la venta recalcula precios si el cliente tiene **lista de precios** o **promociones por tipo de cliente**; las líneas que cambian se resaltan un momento.
4. "Consumidor final" quita el cliente.

### 5.2 Campos según el documento que saldrá

| Documento | Campos obligatorios |
|---|---|
| Comprobante de venta (Básico) | Ninguno (nombre opcional) |
| Tiquete POS electrónico | Ninguno; si se identifica: tipo y número de documento y nombre |
| Factura electrónica | Tipo de persona, tipo y número de documento (con **dígito de verificación** si es NIT, calculado y validado), nombre o razón social, correo, dirección, municipio, responsabilidad fiscal [POR VERIFICAR lista exacta del anexo] |

- Los campos obligatorios para el documento previsto se marcan en **rojo** hasta completarlos.
- Si la empresa activa la consulta de datos en el proveedor (F2-00) y el proveedor la ofrece, botón "Traer datos" por NIT [F2].

### 5.3 Datos personales

- Casillas separadas: ☑ enviar comprobante por WhatsApp/correo · ☐ recibir promociones (RG-17). Se guarda evidencia (usuario, fecha, terminal).
- Teléfono y correo se validan en formato.

---

## 6. Ventas en espera (F6)

1. F6 con venta en borrador → la pone **en espera** con nombre opcional (p. ej. "Señora de azul") y deja la caja limpia.
2. F6 con la caja vacía → lista de ventas en espera de **esa caja** (hora, cliente/nombre, ítems, total). Enter la retoma.
3. Límite configurable (por defecto 10 por caja). Ventas en espera de más de 12 h se avisan; al cerrar turno se deben retomar o descartar.
4. Las ventas en espera **no reservan** inventario (al retomarlas se recalculan existencia y precios; si cambió algo, se avisa en la línea).

---

## 7. Devolución (Ctrl+D) (boceto "Caja · ventana Devolución")

### 7.1 Buscar la venta

- Por **escaneo del QR o código del comprobante**, número de documento, cliente, o fecha + total.
- Solo ventas de la **misma empresa**; de otra sede, solo si la configuración lo permite (y la mercancía entra a la sede que recibe).
- Plazo máximo configurable (p. ej. 30 días); fuera de plazo → supervisor.

### 7.2 Elegir qué se devuelve

1. Lista de líneas de la venta con cantidad vendida, ya devuelta y **disponible para devolver**.
2. Por cada línea: cantidad a devolver (por defecto 0), en la **misma presentación o en unidades mínimas**.
3. **Motivo** obligatorio por devolución (lista: producto equivocado, cliente desistió, producto defectuoso, error de precio, vencido, otro + texto).
4. **Estado del producto** por línea: *Apto para venta* (regresa al **mismo lote** y su ubicación) o *No apto* (entra como **merma** con el motivo; no vuelve a existencia vendible).
5. Productos con restricción (refrigerados, controlados) → por defecto *No apto*; volver a apto requiere permiso del director técnico/regente [POR VERIFICAR norma].

### 7.3 Reembolso

- Medio: por defecto, el **mismo medio** del pago original (proporcional en pago mixto). Alternativas: efectivo, **saldo a favor** del cliente, abono a su **crédito**.
- Reembolso en efectivo > tope configurable → supervisor.
- Si la venta original tuvo promoción por cantidad (p. ej. 3x2) y se devuelve parte, el valor a devolver se **recalcula** con las reglas de la promoción (nunca se devuelve más de lo pagado por esas unidades).

### 7.4 Confirmar

1. Resumen: líneas, cantidades, valor a devolver, medio, documento que se generará (comprobante de devolución / nota de ajuste / nota crédito, F2-00 §7).
2. **Autorización del supervisor** si la configuración lo exige para toda devolución (por defecto: sí en plan Profesional+).
3. En una transacción: movimientos de inventario (entrada al lote o merma), movimiento de caja (salida), documento de devolución `pendiente`, actualización de "ya devuelto" de cada línea.
4. Impresión/envío del comprobante de la devolución con el mismo selector de canal.

### 7.5 Cambio de producto

Se hace como **devolución + venta nueva**: tras confirmar la devolución, botón "Hacer venta con el saldo" abre una venta con el **saldo a favor** como primer pago.

---

## 8. Anulación

- Solo ventas **del turno abierto** y **del mismo día**; después de eso, usar devolución.
- Requiere permiso `caja.anular` + supervisor + motivo.
- Equivale a devolución **total** con todo *Apto* y reembolso por los mismos medios, y genera el documento correspondiente (F2-00 §7). La venta queda `anulada`.
- No se puede anular una venta con cupón de un solo uso ya **reutilizado**; el cupón vuelve a estar disponible al anular.

---

## 9. Sin internet

1. La barra superior cambia a "Sin conexión · N ventas en cola".
2. Se puede: buscar, escanear, vender, cobrar en **efectivo y métodos sin verificación en línea**, imprimir (conector navegador), poner en espera.
3. No se puede: consultar otras sedes, usar cupones de un solo uso, vender a crédito con cupo no sincronizado (configurable: permitir con tope), WhatsApp automático.
4. La venta se guarda en la **cola local** con su llave de idempotencia y la asignación de lote **provisional** de la PWA.
5. Al volver la conexión, la cola se envía **en orden**; el servidor reasigna lotes si hace falta (nunca falla por eso; si de verdad no había existencia, queda un **faltante** para revisión del administrador, porque el producto ya salió).
6. Numeración: se usa el **bloque reservado** de la caja (F2-00 §8). Documentos electrónicos van en **contingencia** (48 h).
7. Si la PWA lleva más de 24 h sin sincronizar precios, aviso fijo en la barra superior.

---

## 10. Autorización del supervisor (dentro de los flujos)

| Acción | Cuándo pide supervisor (por defecto) |
|---|---|
| Descuento manual | Por encima del tope del rol |
| Precio bajo el costo | Siempre (salvo liquidación configurada) |
| Quitar línea | Si está activado "control de líneas" |
| Venta a crédito | Cupo excedido o cliente en mora |
| Devolución | Siempre en Profesional+; fuera de plazo siempre |
| Reembolso en efectivo | Sobre el tope configurado |
| Anulación | Siempre |
| Abrir cajón sin venta | Siempre |
| Diferencia en arqueo | Sobre el umbral |
| Descartar venta en espera al cierre | Siempre |

Flujo: ventana con motivo → supervisor se identifica en el mismo equipo (clave o WebAuthn) → token de un solo uso de 2 min en `X-Autorizacion` → la acción se ejecuta y queda auditada con ambos usuarios. El supervisor **no** puede autorizarse a sí mismo.

---

## 11. Mensajes de error (lenguaje claro)

| Situación | Mensaje |
|---|---|
| Otra caja vendió la última unidad | "Ya no hay existencia de *Producto*. Le mostramos equivalentes." |
| Precio cambió entre agregar y cobrar | "El precio de *Producto* cambió a $X. Revise antes de cobrar." |
| Sin turno | "Abra el turno para empezar a vender." |
| Terminal no autorizada | "Este equipo no está autorizado como caja. Pida al administrador que lo empareje." |
| Pago electrónico mayor a lo que falta | "Ese valor supera lo que falta. Solo el efectivo puede dar cambio." |
| Factura sin datos | "Para la factura electrónica faltan: *campos*." |
| Controlado sin registro | "Complete el registro del medicamento controlado para cobrar." |

---

## 12. Pruebas de extremo a extremo obligatorias (Playwright)

1. Venta solo con escáner (5 productos, uno repetido agrupado) y efectivo con billetes → cambio correcto, inventario FEFO correcto, documento según modo.
2. Venta con prefijos de cantidad (`5u`, `2b`) que abre una caja (cajas abiertas F1-04).
3. Pago mixto Nequi + tarjeta + efectivo con cambio.
4. Venta que cruza 5 UVT en modo POS electrónico → la cabecera cambia a factura y exige datos del cliente.
5. Venta con fórmula: F8 abre fórmula primero, luego cobro.
6. Controlado incompleto: el cobro no se habilita.
7. Cliente con lista de precios: al asignarlo, los precios se recalculan.
8. Venta en espera, otra venta, retomar la primera.
9. Devolución parcial apta → vuelve al mismo lote; no apta → merma.
10. Anulación con supervisor; intento de autoautorización rechazado.
11. Sin internet: 3 ventas, reconexión, sincronización en orden y sin duplicados.
12. Dos cajas vendiendo la última unidad a la vez: una finaliza, la otra recibe el mensaje de existencia.
13. Toda la suite anterior en **tablet** (1280 × 800) con interacción táctil.
14. Las pruebas 1, 3, 9 y 11 en los **3 modos** de facturación con resultados de inventario y caja idénticos (RG-19).
