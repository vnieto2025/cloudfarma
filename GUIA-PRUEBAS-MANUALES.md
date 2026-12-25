# Guía para probar CloudFarma a mano

Estado: fases 1 a 4 construidas (diciembre 2026). Todo corre en tu equipo con datos de ejemplo; la facturación
electrónica usa un proveedor **simulado** (nada llega a la DIAN).

## 1. Arrancar

1. Doble clic en **`iniciar.bat`** (raíz del proyecto). Abre dos ventanas (backend y frontend) y el navegador.
   - Aplicación: **http://localhost:5174**
   - API: http://localhost:8001 (no hace falta abrirla)
   - Desde otro equipo o una tablet de la misma red: `http://IP-DE-ESTE-PC:5174`.
2. Para detenerlo, cierra las dos ventanas.

### Datos de ejemplo completos (recomendado antes de probar)

La base de desarrollo puede tener datos de una versión anterior (por ejemplo, sin clientes ni proveedores). Para
dejarla como la usan las pruebas automáticas:

```
cd backend
env\Scripts\python reiniciar_demo.py
```

Pide escribir `SI`, **borra la base de desarrollo** y la crea de nuevo con las dos droguerías de ejemplo. Úsalo también
cuando quieras volver a empezar desde cero. Después arranca con `iniciar.bat`.

## 2. Usuarios

Clave de todos: **`farmacia2026`**

| Correo | Droguería | Rol | Qué ve al entrar |
|---|---|---|---|
| `admin@lasalud.demo` | La Salud (Sede Centro) | Administrador | Tablero. Todo, incluida Configuración. **Pide verificación en dos pasos** |
| `regente@lasalud.demo` | La Salud | Regente | Tablero. Todo menos Configuración, Auditoría y anular cierres |
| `cajero@lasalud.demo` | La Salud | Cajero | La **caja** directamente (solo en un equipo emparejado; ver §4) |
| `bodega@lasalud.demo` | La Salud | Bodega | Su **Inicio**: compras por recibir, lotes por ubicar, conteos |
| `contador@demo.co` | La Salud **y** San Jorge | Contador | Pregunta a qué droguería entra; luego su Inicio con exportes. Solo consulta |
| `admin@sanjorge.demo` | San Jorge | Administrador | Otra droguería, sin datos: sirve para ver que no se mezclan. Pide dos pasos |

### Verificación en dos pasos (administradores)

La primera vez que entra un administrador, la aplicación muestra un código QR: escanéalo con **Google Authenticator,
Microsoft Authenticator o Authy** y escribe el código de 6 dígitos. Las siguientes veces solo pide el código.

> Si el administrador ya tenía la verificación activada con un teléfono que no es el tuyo, corre `reiniciar_demo.py`:
> la base nueva la pide desde cero.

### Correos

No hay servidor de correo en desarrollo: los correos (crear clave de un usuario nuevo, «¿Olvidaste tu clave?», registro de
una droguería nueva) quedan en **`backend/correos_dev.jsonl`**. Ábrelo con el Bloc de notas y copia el enlace en el
navegador.

## 3. Lo que traen los datos de ejemplo (Droguería La Salud)

| Qué | Detalle |
|---|---|
| Productos | Ibuprofeno 400 mg (caja x50, blíster x10, unidad), Amoxicilina 500 mg (**con fórmula**), Loratadina 10 mg, Vitamina C 1 g x 12, Insulina glargina (**nevera**), Clonazepam 2 mg (**controlado**), Protector solar FPS 50 (con IVA) |
| Lotes | Loratadina **L1999 vencido** y **L2309 a 12 días**; Amoxicilina AX774 a 47 días (en bodega); Vitamina C VC015 a 63 días; los demás lejos de vencer |
| Ubicaciones | Vitrinas A y C, góndola B, nevera, gabinete con llave, bodega, cuarentena y devoluciones |
| Clientes | María Rodríguez Pérez (CC 52381904, lista «Adulto mayor») y Hogar Geriátrico Los Almendros S.A.S. (NIT 900482117) |
| Proveedores | Distribuidora Andina S.A.S. (crédito 30 días) y Droguería Mayorista del Valle Ltda. (contado) |
| Bancos | Bancolombia (cuenta empresa, $4.900.000) y Nequi ($1.520.000) |
| Caja menor | Fondo de $300.000 en la Sede Centro |
| Métodos de pago | Efectivo, Nequi, Daviplata, Transferencia Bancolombia, Tarjeta, Crédito a cliente, Saldo a favor |

Los productos se pueden buscar por nombre o por código de barras; los códigos están en la ficha de cada producto
(Productos → abrir el producto).

## 4. Preparar la caja (una sola vez por navegador)

El cajero solo vende en un equipo autorizado:

1. Entra como `admin@lasalud.demo` → **Configuración → Terminales → + Nueva terminal**.
2. Nombre (por ejemplo «Caja 1 · mostrador»), caja «Sede Centro · Caja 1» → **Crear y generar código**.
3. Copia el código, pulsa **Listo**, pégalo en «Código de emparejamiento» y pulsa **Emparejar este equipo**.
4. Pulsa **Salir** y entra como `cajero@lasalud.demo`: cae en la caja. **Abrir turno** → confirma la base.

Para probar en otro navegador o en una tablet, repite el emparejamiento allá (una terminal por equipo).

**En tablet** (o iPad con Safari): al crear la terminal elige el tipo «Tablet». La caja cambia a botones grandes (44 px o más), sin atajos de teclado:

- Toca un producto para ver su detalle y elige la presentación; **−** / **+** y el número de la línea abren el teclado numérico; desliza una línea a la izquierda para quitarla.
- El menú **⋯** tiene Cliente, Consultar precio, Devolución, Abono a crédito, Registrar gasto (con la cámara para la foto del recibo), Reimprimir, Ingreso / retiro, Cerrar turno y Salir.
- El comprobante sale por **QR en pantalla** por defecto: Safari no imprime en silencio.
- Con el teclado en pantalla abierto, el cobro sube y se siguen viendo «Recibido» y «Finalizar venta».

**Con teclado en escritorio**: el primer Tab muestra «Saltar al contenido»; el foco se ve con un borde verde.

### Atajos de la caja

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| F2 | Buscar producto | F8 | Cobrar |
| F3 | Consultar precio | F9 | Efectivo exacto |
| F4 | Identificar cliente | Supr | Quitar línea |
| F6 | Poner en espera | Ctrl+L | Elegir lote |
| Ctrl+R | Reimprimir | Ctrl+D | Devolución |

También se puede escribir una cantidad antes del código: `5u` (5 unidades) o `2b` (2 blísteres).

### Supervisor

El cajero necesita autorización para lo delicado (descuento grande, abrir el cajón, devolución, anulación, diferencia de
arqueo). Aparece un cuadro donde el **regente** escribe su correo y clave (`regente@lasalud.demo` / `farmacia2026`).
Nadie se autoriza a sí mismo.

## 5. Recorridos sugeridos

### Vender (cajero)
1. Busca «Loratadina» (F2) y agrégala; agrega 15 unidades de Ibuprofeno (`15u` + código, o buscándolo).
2. F8 → paga una parte con Nequi y el resto en efectivo → Finalizar. Mira el comprobante y el cambio.
3. F4 → identifica a María Rodríguez: los precios cambian a su lista «Adulto mayor».
4. Agrega Amoxicilina: al cobrar pide la **fórmula médica**. Con Clonazepam pide además los datos del controlado.
5. F6 deja una venta en espera; atiende otra y retoma la primera.
6. Ctrl+D → devolución de una venta (pide supervisor).
7. Cobro con «Crédito a cliente» a María Rodríguez → queda en Créditos.
8. Cierra el turno: cuenta el efectivo; si no cuadra, pide supervisor.

### Tablero (admin o regente)
- Ventas de hoy, utilidad (solo quien ve costos), ventas registradas, efectivo esperado.
- «Pide atención hoy»: lote vencido L1999, lote por vencer L2309, INVIMA por vencer. Cada alerta lleva a su pantalla.
- Vencimientos con semáforo, inventario que pide acción y **Armar pedido sugerido** (Excel o PDF).
- «Para revisar esta semana» se llena con el uso (por ejemplo, después de registrar 5 o más ventas perdidas de un
  producto en la caja). Los umbrales están en Configuración → Empresa.
- Prueba con la ventana angosta o desde el celular: todo queda en una columna.

### Inventario (bodega o regente)
- **Lotes y vencimientos**: filtros por vencer, vencidos, en cuarentena; mover el lote vencido a cuarentena.
- Merma o ajuste (con supervisor para bodega), traslado entre ubicaciones, conteo de una ubicación (Ubicaciones).
- **Kardex** de un producto (Productos → abrir el producto → «Ver kardex»).

### Compras (bodega o regente)
- **+ Nueva compra** a Distribuidora Andina: lote, vencimiento, ubicación, costo → Confirmar. Si es a crédito, nace la
  cuenta por pagar.
- **Importar XML**: necesita una factura electrónica real de un proveedor (no viene ninguna de ejemplo).
- Devolver al proveedor desde la compra (con supervisor para bodega).

### Dinero (admin o regente)
- **Cartera y pagos**: pagar la factura de la compra a crédito en dos abonos desde Bancolombia; ver por cobrar y bancos.
- **Créditos**: abonar el crédito de María (también desde la caja).
- **Gastos**: un gasto desde la caja menor y otro desde la caja del turno; reembolso de la caja menor.
- **Turnos y arqueos**: cierres, diferencias, exportar a Excel.

### Promociones (admin o regente)
- En **Lotes**, panel «Liquidación automática» → **Activar liquidación**: el lote L2309 queda con −30 %; véndelo en la
  caja y verás el precio tachado y «Liquidación por vencimiento».
- En **Promociones**, crea un descuento por laboratorio con su plantilla; pausa o termina una promoción.

### Controlados (regente o admin)
- **Farmacia → Controlados**: vende primero un Clonazepam en la caja (con fórmula, médico y foto). En **Dispensaciones**
  aparece con el paciente enmascarado (`CC ****…`); busca por el documento del paciente, con o sin puntos, y abre la fórmula
  completa (queda en la auditoría como dato sensible). El panel de la derecha muestra el libro del producto.
- **Libro de movimientos**: elige el medicamento y el periodo. Cuando termine un mes, aparece «por cerrar»: al cerrarlo se
  guardan los saldos con su huella y el periodo ya no cambia. **Exportar libro** en PDF o Excel.
- **Saldos por producto** → «Contar Gabinete con llave»: si cuentas distinto al sistema, el cierre del conteo pide el motivo y
  el producto queda con «Diferencia» (y una alerta en el tablero) hasta que otro conteo cuadre.
- **Médicos prescriptores**: agrega, edita o inactiva médicos (el inactivo ya no sale en la caja).
- La periodicidad del cierre, los días entre conteos, si se reciben devoluciones de controlados (apagado) y el formato del
  libro están en Configuración → Empresa (todo por verificar con la norma).

### Temperatura y humedad (regente o bodega)
- El regente entra a **Inicio**: tomas de hoy, controlados, vencimientos, productos sin INVIMA y fórmulas con entrega
  pendiente de su sede. El Tablero sigue justo debajo en el menú.
- **Farmacia → Temperatura**: planilla del mes con 14 días de ejemplo (una toma de la nevera fuera de rango con su novedad),
  gráficos de ambiente y nevera e indicadores. **Registrar toma** (también desde el celular): fuera de rango pide causa y
  acción. Toca un valor para verlo y **anularlo** con motivo; después registra la correcta (la anulada sigue visible).
- Una toma que no se registra 60 minutos después de su hora queda como alerta en el tablero hasta que se registre.
- **Configuración del registro** (panel derecho): áreas, rangos y horarios (los sugeridos están por verificar).
  **Descargar planilla PDF** o Excel por mes y área.
- El módulo se prende o apaga en Configuración → Empresa («Registro de temperatura y humedad»); apagado, desaparece del menú.

### SISMED y precio máximo (regente o admin)
- **Farmacia → SISMED**: elige el periodo (el mes pasado por defecto). Muestra registros de venta y compra, validaciones
  (sin CUM, excluidos, proveedor sin NIT, sobre el máximo, sin presentación) con enlace a donde se corrige, e historial.
- **Vista previa** muestra las filas de cada archivo; **Generar archivos** guarda ventas y compras con su huella y se
  descargan desde el historial. Si hay observaciones pide confirmar; el mes en curso no se puede generar.
- **Excluir una venta/compra** con motivo; se vuelve a incluir desde la misma lista.
- En la ficha del producto: **CUM**, la columna «Del CUM» (presentación del reporte) y «Precio máx. regulado». Un precio o
  una lista por encima del máximo no se guarda y la caja no lo cobra (la Insulina de la demo tiene máximo de $105.000).
- El formato de los archivos se ajusta en Configuración → Empresa («Formato de los archivos SISMED»), por verificar.

### Reportes (regente, admin o contador)
- **Más → Reportes**: buscador, chips por grupo y ★ para marcar favoritos (el chip «★ Favoritos» los junta).
- Cada reporte tiene atajos (Hoy, 7 días, 30 días, Este mes, Mes pasado), sede, usuario, producto y, según el reporte,
  agrupar, orden o días. Muestra indicadores, la tabla con el total y **Exportar a Excel** o **PDF** con las mismas filas.
- La demo no trae historial de ventas: vende algo en la caja y míralo en «Ventas por producto» o «Margen» con el atajo Hoy.
- Sin «Ver costos y márgenes» no aparecen las columnas de costo ni de margen, tampoco en el Excel. Un rol sin
  «Ver en los reportes … todos los usuarios» ve solo sus propias ventas y turnos.
- El contador (`contador@demo.co`, elige La Salud) ve los reportes de su permiso, sin el libro de controlados ni la auditoría.

### Configuración (admin)
- Empresa (parámetros), sedes, terminales, impuestos, usuarios y roles (permisos por rol).
- **Facturación**: cambiar de modo Básico a POS o factura electrónica con el proveedor simulado (pide el código de dos
  pasos). Desde ahí se ven documentos y numeraciones.
- **Auditoría**: quién hizo qué, sesiones activas y cierre remoto.

### Puesta en marcha y migración (admin)

- **Configuración → Puesta en marcha**: qué falta para vender. Con San Jorge o una droguería recién registrada se ve casi vacía.
- **Descargar plantilla**, llena unas filas (deja un precio con letras para ver el error) y **Subir y revisar**: no guarda nada.
  Mira el resumen por hoja, el cuadre y «Qué corregir»; corrige, sube otra vez y **Cargar**.
- Vuelve a subir el mismo archivo: todo sale en «Ya estaban».
- Los saldos traídos aparecen en Créditos y en Cartera como «Saldo inicial»: abona uno y paga otro.
- **Reportes → Ventas → Medición del piloto**: segundos por venta, ventas perdidas recuperadas, liquidación y alertas por semana.
- Guías cortas por rol en `cloudfarma/docs/guias/`.

### Llaves, diagnóstico y soporte

1. Las llaves solo funcionan si `PUBLIC_URL` en `backend/.env` es `http://localhost:5174` y abres esa misma dirección. Con una IP de la red no existen.
2. Mi cuenta → Agregar llave: usa Windows Hello. Sal y entra con «Usar mi llave de acceso». El código sigue sirviendo.
3. Configuración → Diagnóstico: escanea, imprime la prueba y mide la conexión.
4. `/estado` muestra si todo funciona, sin ingresar.
5. Consola: en `backend`, `env\Scripts\python soporte.py crear --correo tu@correo.com --nombre "Tu nombre"`; luego abre `/soporte`.

### Otras pruebas útiles
- Entra como `contador@demo.co`: elige droguería, solo consulta y exporta; no ve la caja.
- Entra como `admin@sanjorge.demo`: no ve nada de La Salud.
- **Sin internet**: en la caja emparejada, desconecta la red y vende; al volver la conexión las ventas se envían solas.
- **Registrar una droguería nueva**: en la pantalla de ingreso, «Registrar mi droguería» (el enlace de confirmación queda en
  `correos_dev.jsonl`).

## 6. Aún no existe

Los reportes programados por correo o WhatsApp llegan en F2. El proveedor real de facturación electrónica tampoco
está conectado.

## 7. Si algo no funciona

| Síntoma | Qué hacer |
|---|---|
| El cajero ve «Este equipo no está autorizado» o no abre la caja | Empareja el navegador como terminal (§4) |
| El administrador pide un código y no tienes la app configurada | `env\Scripts\python reiniciar_demo.py` y vuelve a entrar |
| «Demasiados intentos desde este equipo» | Espera los minutos que indica; el límite es por IP |
| La pantalla no carga datos | Revisa que la ventana «CloudFarma - Backend» siga abierta y sin errores |
| Quieres empezar de cero | `reiniciar_demo.py` (borra la base de desarrollo) |

Las pruebas automáticas no tocan esta base: usan `cloudfarma_test` y `cloudfarma_e2e`.
