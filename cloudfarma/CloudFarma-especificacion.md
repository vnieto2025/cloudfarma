# CloudFarma — Documento maestro de producto, interfaz e ingeniería

> **Versión:** 1.0 (borrador) · **Fecha:** 27 de noviembre de 2026 · **Estado:** Propuesto
> **Producto:** CloudFarma, SaaS para droguerías en Colombia
> **Base técnica:** núcleo compartido con RestaurantERP

---

## Índice

0. [Cómo usar este documento](#0-cómo-usar-este-documento)
1. [Visión del producto](#1-visión-del-producto)
2. [Mercado y competencia](#2-mercado-y-competencia)
3. [Alcance por fases](#3-alcance-por-fases)
4. [Glosario](#4-glosario)
5. [Reglas globales del sistema](#5-reglas-globales-del-sistema)
6. [Usuarios, roles, permisos y dispositivos](#6-usuarios-roles-permisos-y-dispositivos)
7. [Sistema de diseño de la interfaz](#7-sistema-de-diseño-de-la-interfaz)
8. [Navegación y estructura de pantallas](#8-navegación-y-estructura-de-pantallas)
9. [Pantalla de Caja (venta)](#9-pantalla-de-caja-venta) ← pieza central
10. [Pantalla de Inicio (tablero)](#10-pantalla-de-inicio-tablero)
11. [Módulos](#11-módulos)
12. [Motor de precios y promociones](#12-motor-de-precios-y-promociones)
13. [Alertas, notificaciones y auditoría](#13-alertas-notificaciones-y-auditoría)
14. [Modelo de datos](#14-modelo-de-datos)
15. [Arquitectura técnica](#15-arquitectura-técnica)
16. [Facturación electrónica](#16-facturación-electrónica)
17. [Normativa: conocida y por verificar](#17-normativa-conocida-y-por-verificar)
18. [Modelo comercial y planes](#18-modelo-comercial-y-planes)
19. [Requisitos no funcionales y metas](#19-requisitos-no-funcionales-y-metas)
20. [Roadmap](#20-roadmap)
21. [Decisiones y pendientes](#21-decisiones-y-pendientes)
22. [Anexo: fuentes revisadas](#22-anexo-fuentes-revisadas)

---

## 0. Cómo usar este documento

Este documento es la **fuente de verdad** para diseñar y construir CloudFarma. Está pensado para dos lectores:

- **Personas** del equipo (producto, desarrollo, soporte).
- **Claude u otros asistentes de código**, que deben leerlo antes de escribir cualquier línea de código.

### 0.1 Convenciones

| Marca | Significado |
|---|---|
| **[MVP]** | Entra en la primera versión vendible |
| **[F2]** | Fase 2, después de validar con pilotos |
| **[F3]** | Fase 3 o posterior |
| **[POR VERIFICAR]** | Supuesto normativo o técnico que debe confirmarse con la fuente oficial antes de construir |
| **[DECISIÓN PENDIENTE]** | Hay opciones evaluadas pero el responsable no ha decidido |
| **RG-xx** | Regla global del sistema (sección 5) |
| **RN-MOD-xx** | Regla de negocio de un módulo |

### 0.2 Reglas para quien desarrolla (incluido Claude)

1. **No inventar normativa.** Todo lo marcado [POR VERIFICAR] se implementa detrás de una configuración o se deja pendiente; nunca se "rellena" con suposiciones.
2. **Respetar las reglas globales (sección 5)** por encima de cualquier conveniencia técnica. En especial: nada se borra, el inventario vive en unidades mínimas y todo dinero es entero en pesos.
3. **La interfaz se construye como en los bocetos** (sección 7 a 11). Colores, tipografía, distribución y textos están especificados; no se rediseña sin una decisión registrada.
4. **Cada decisión técnica relevante se registra** como ADR en la sección 21.
5. **Idioma:** interfaz, mensajes y documentación en **español de Colombia**. Código (nombres de variables, tablas, endpoints) en **español sin tildes** o inglés, pero uno solo y consistente (ver 15.2).

---

## 1. Visión del producto

### 1.1 El problema

Las droguerías colombianas, sobre todo las independientes y las cadenas pequeñas, trabajan con:

- **Sistemas de escritorio viejos** (instalados en un PC, interfaz de hace 10–15 años, sin acceso remoto).
- **Sistemas genéricos en la nube** que facturan bien pero **no entienden de farmacia**: no manejan lotes con ubicación, no avisan bien los vencimientos, no resuelven la venta por unidades, no ayudan con controlados, temperatura ni SISMED.
- **Pérdidas silenciosas**: productos que se vencen en el estante, faltantes de caja, ventas perdidas por productos agotados, descuentos sin control.

### 1.2 La propuesta

**CloudFarma es el sistema de la droguería colombiana: vende rápido, controla cada lote hasta el estante y ayuda a cumplir la norma, desde cualquier dispositivo.**

Tres pilares:

1. **Caja rápida y completa.** Escanear, cobrar y entregar el comprobante en segundos, con la información farmacéutica a la vista (lote, vencimiento, ubicación, fórmula).
2. **Inventario farmacéutico real.** Lotes, vencimientos, ubicaciones en estantes, venta FEFO, unidades mínimas y cajas abiertas, liquidación automática de lo que está por vencer.
3. **Control y cumplimiento.** Alertas inteligentes para el dueño, auditoría completa, controlados, temperatura, SISMED y facturación electrónica.

### 1.3 Público objetivo

| Segmento | Descripción | Prioridad |
|---|---|---|
| Droguería independiente de barrio | 1 sede, 1–2 cajas, dueño presente | Alta (MVP) |
| Droguería establecida | 1–2 sedes, regente, varios empleados | Alta (MVP) |
| Cadena pequeña | 3–15 sedes, dueño que supervisa a distancia | Media (MVP con multisede básico) |
| Droguería con venta institucional | Vende a clínicas, IPS, empresas | Baja ([F3]) |
| Depósitos de drogas / distribuidores | Venta mayorista | Fuera de alcance por ahora |

### 1.4 Modelo

- **SaaS multiempresa**, cobro **por sede**, mínimo 2 usuarios (caja y administrador).
- **100 % navegador y nube en el MVP.** Sin programas instalados en el PC.
- **Núcleo compartido con RestaurantERP**: caja, catálogo con vistas, inventario, impresión, facturación, usuarios, promociones y auditoría son componentes comunes; cada producto agrega su capa sectorial.

### 1.5 Principios de producto

1. **Lo legal va en todos los planes.** Controlados, venta con fórmula, temperatura y SISMED no se venden como "extra" (si la norma los exige a toda droguería). Los planes superiores se venden por eficiencia y control.
2. **La caja nunca se frena.** Un problema con un producto no bloquea el resto de la venta; lo pendiente se resuelve al cobrar.
3. **El sistema sugiere, la persona decide** en todo lo farmacéutico (equivalencias, lotes, cambios). CloudFarma **no recomienda dosis** ni calcula equivalencias de concentración.
4. **El dueño se entera sin buscar.** Alertas que comparan con lo normal y avisan qué revisar.
5. **Nada se borra.** Todo error se corrige con un documento que deja rastro.
6. **Datos sensibles protegidos.** Salud de pacientes, fórmulas y datos personales con acceso restringido y autorización expresa.

---

## 2. Mercado y competencia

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

---

## 3. Alcance por fases

| Módulo / capacidad | MVP | F2 | F3 |
|---|---|---|---|
| Caja (escritorio y tablet) | ✓ | | |
| Facturación electrónica (factura y/o tiquete POS) | ✓ | | |
| Comprobante digital (QR, correo, WhatsApp por enlace) | ✓ | WhatsApp automático (API oficial) | |
| Modo sin internet (PWA) | ✓ | | |
| Catálogo, presentaciones, códigos, fotos | ✓ | | |
| Catálogo maestro compartido | ✓ (semilla básica) | Curaduría y crecimiento | |
| Lotes, vencimientos, FEFO, semáforo | ✓ | | |
| Ubicaciones y etiquetas de estante | ✓ | Conteos cíclicos guiados | |
| Unidad mínima y cajas abiertas | ✓ | | |
| Equivalencias y ventas perdidas | ✓ | | |
| Compras (factura directa) | ✓ | Órdenes de compra | |
| Importación XML de compras | ✓ | | |
| Sugerencia de compra | ✓ (mínimo/máximo) | Pronóstico por temporada | |
| Clientes y autorizaciones de datos | ✓ | | |
| Créditos y cartera | ✓ | | |
| Turnos, arqueos, contador de billetes, arqueo ciego | ✓ | | |
| Gastos y caja menor | ✓ | | |
| Cuentas por pagar y bancos | ✓ (básico) | Conciliación | |
| Controlados (registro obligatorio, libro) | ✓ | Reportes oficiales | |
| Temperatura y humedad (manual) | ✓ | Sensores automáticos | |
| SISMED | ✓ [POR VERIFICAR] | | |
| Promociones básicas y liquidación automática | ✓ | Motor completo (cupones, 2x1, topes, simulador) | |
| Fidelización (monedero / puntos) | | ✓ | |
| Alertas inteligentes | ✓ (básicas) | Ampliadas | |
| Notificaciones en tiempo real al dueño | | ✓ | |
| Reportes | ✓ (esenciales) | Programados, ABC | Pronóstico |
| Multisede y traslados | ✓ | Consolidado avanzado | |
| Fórmulas digitalizadas e historial por paciente | | ✓ | |
| Impresión en la nube (Star/Epson) | | ✓ | |
| Visor de cliente (segunda pantalla) | | ✓ | |
| Encargos | | ✓ | |
| Contabilidad | Rol contador + exportes | Integración con software contable | |
| Ventas institucionales (cotización → pedido → despacho) | | | ✓ |
| Dispensación a EPS (MIPRES, copagos) | | | ✓ |
| Integraciones (Rappi, tienda en línea) | | | ✓ |
| Agente local de Windows | | | Solo si se necesita |

---

## 4. Glosario

| Término | Definición en CloudFarma |
|---|---|
| **Empresa** | El cliente que paga CloudFarma (persona natural o jurídica con NIT). Unidad de aislamiento de datos. |
| **Sede** | Un local físico de la empresa. El cobro es por sede. |
| **Caja** | Punto de cobro dentro de una sede. Tiene turnos y arqueos. |
| **Terminal** | Dispositivo (PC o tablet) **emparejado y autorizado** para operar una caja. |
| **Turno** | Periodo en que un cajero opera una caja: apertura con base, ventas, movimientos de efectivo y cierre con arqueo. |
| **Arqueo** | Conteo del dinero al cerrar un turno, por método de pago. |
| **Arqueo ciego** | El cajero cuenta sin ver el valor esperado. |
| **Producto** | Ítem del catálogo: medicamento, dispositivo médico, cuidado personal, servicio, etc. |
| **Ético** | Medicamento de venta con fórmula médica. |
| **Popular / OTC** | Medicamento de venta libre. |
| **Controlado** | Medicamento de control especial, con registro obligatorio en cada dispensación. |
| **Principio activo** | Sustancia que produce el efecto; base para buscar y para las equivalencias. |
| **Concentración** | Cantidad de principio activo (500 mg, 250 mg/5 mL). Se guarda como número + unidad. |
| **Forma farmacéutica** | Tableta, cápsula, jarabe, crema, solución inyectable, etc. |
| **Unidad mínima** | La menor unidad vendible e inventariable (tableta, cápsula, sobre, frasco). **Todo el inventario vive en esta unidad.** |
| **Presentación** | Forma de venta o compra: caja x100, blíster x10, unidad. Tiene factor de conversión, código de barras y precio propios. |
| **Fraccionable** | Producto que puede venderse en presentaciones menores que la caja. |
| **Caja abierta** | Caja de la que ya se vendieron unidades sueltas. Se lleva por lote. |
| **Lote** | Grupo de unidades con el mismo número de lote y fecha de vencimiento del fabricante. |
| **FEFO** | *First Expired, First Out*: sale primero lo que vence primero. |
| **Ubicación** | Lugar físico identificado: vitrina, nivel, estante, nevera, gabinete, cuarentena. |
| **Existencia** | Cantidad de un lote en una ubicación, en unidades mínimas. |
| **Cuarentena** | Ubicación no vendible para vencidos, averiados o devoluciones. |
| **Merma** | Salida de inventario que no es venta: vencido, averiado, robado, roto. |
| **Equivalente** | Producto con el mismo principio activo, concentración y forma farmacéutica. |
| **Venta perdida** | Búsqueda de un producto sin existencia en la que el cliente no se llevó nada. |
| **Encargo** | Solicitud del cliente para avisarle cuando llegue un producto agotado. |
| **Liquidación** | Descuento automático a lotes próximos a vencer. |
| **Catálogo maestro** | Base compartida entre empresas con datos de productos (código, nombre, principio activo, foto, registro). Cada empresa pone su precio y su inventario. |
| **UVT** | Unidad de Valor Tributario fijada cada año por la DIAN. 2026: **$52.374**. |
| **Tiquete POS electrónico** | Documento equivalente electrónico para ventas que no superan 5 UVT. |
| **Factura electrónica (FE)** | Documento de venta validado por la DIAN o un proveedor autorizado. |
| **CUFE / CUDE** | Códigos únicos de la factura electrónica y de los documentos equivalentes. |
| **Nota crédito** | Documento que anula o corrige total o parcialmente una factura. |
| **Proveedor tecnológico** | Empresa habilitada por la DIAN para generar y transmitir facturas electrónicas por terceros. |
| **INVIMA** | Autoridad sanitaria; el registro sanitario de cada producto tiene número y vencimiento. |
| **CUM** | Código Único de Medicamentos [POR VERIFICAR uso exacto en SISMED]. |
| **SISMED** | Sistema de reporte de precios de medicamentos [POR VERIFICAR alcance y formato]. |
| **Regente / director técnico** | Responsable farmacéutico de la droguería [POR VERIFICAR denominación según tipo de establecimiento]. |

---

## 5. Reglas globales del sistema

### Integridad de datos

- **RG-01. Nada se borra.** Ventas, compras, movimientos de inventario, pagos, documentos electrónicos y registros de controlados **no se eliminan ni se editan** una vez confirmados. Se corrigen con un documento nuevo (anulación, nota crédito, devolución, ajuste) que referencia al original.
- **RG-02. Movimientos inmutables.** Toda variación de existencia genera un `movimiento_inventario` con tipo, documento origen, usuario, fecha, lote, ubicación y cantidad. La existencia es la suma de movimientos (se puede materializar por rendimiento, pero el kardex manda).
- **RG-03. Maestros se inactivan.** Productos, clientes, proveedores, usuarios, ubicaciones y presentaciones se **inactivan**, nunca se borran si tienen historia.
- **RG-04. Motivo obligatorio** en anulaciones, ajustes, mermas, descuentos manuales, cambios de precio en caja y aperturas de cajón sin venta.

### Inventario

- **RG-05. Unidad mínima.** Todo inventario, mínimo, máximo y movimiento se guarda en **unidades mínimas enteras**. Las presentaciones son conversiones.
- **RG-06. FEFO por defecto.** Toda salida asigna el lote vendible que vence primero, salvo elección explícita del usuario (que queda registrada). Excepción: en ventas de unidades sueltas se consume primero la **caja abierta** (RN-INV-06).
- **RG-07. Lotes vencidos bloqueados.** Un lote vencido no se puede vender. Un lote en ubicación de cuarentena no es vendible.
- **RG-08. Devolución al mismo lote.** Una devolución o anulación regresa las unidades **al lote y ubicación de origen**.
- **RG-09. Descuento inmediato.** La venta descuenta la existencia **en la misma transacción**, nunca en segundo plano.

### Dinero

- **RG-10. Pesos enteros.** Todo valor monetario se guarda como **entero en pesos colombianos (COP)**, sin decimales. Formato de pantalla: `$1.850.000`. Los cálculos de impuestos redondean según la regla configurada [POR VERIFICAR regla DIAN de redondeo].
- **RG-11. Precio por presentación.** Cada presentación tiene su precio propio. No se deriva automáticamente de la unidad.

### Plataforma

- **RG-12. Multiempresa.** Toda tabla de negocio tiene `empresa_id` y se protege con seguridad a nivel de fila en la base de datos. Ninguna consulta puede cruzar empresas.
- **RG-13. Zona horaria.** Toda fecha se guarda en UTC y se muestra en `America/Bogota`.
- **RG-14. Auditoría.** Toda acción sensible (sección 13.4) queda en la bitácora con usuario, terminal, IP, fecha, antes y después.
- **RG-15. Parámetros, no constantes.** UVT, topes, rangos de temperatura, ventanas de alerta, impuestos y reglas de redondeo son **parámetros configurables con vigencia**, nunca valores en el código.
- **RG-16. Idioma y formatos.** Español de Colombia; fechas `27 nov 2026` o `27/11/2026`; horas `4:30 p. m.`; cantidades mixtas `2 cajas + 37 u`.

### Datos personales y salud

- **RG-17. Autorizaciones separadas.** El uso de datos para enviar comprobantes y para mensajes comerciales son autorizaciones distintas, con evidencia (quién, cuándo, para qué, desde qué terminal). Ley 1581 de 2012.
- **RG-18. Datos sensibles.** Fórmulas, historial por paciente, datos de controlados y huellas son datos sensibles: acceso por rol, cifrado, y cada consulta queda auditada.

---

## 6. Usuarios, roles, permisos y dispositivos

### 6.1 Roles base

| Rol | Para quién | Acceso típico |
|---|---|---|
| **Administrador** | Dueño o gerente | Todo |
| **Regente** | Responsable farmacéutico | Farmacia, controlados, inventario, lotes, compras, reportes operativos |
| **Cajero** | Personal de mostrador | Caja, clientes, créditos (abonos), sus turnos. **No ve costos ni utilidad.** |
| **Bodega** | Auxiliar de inventario | Compras, recepción, lotes, ubicaciones, conteos |
| **Contador** | Contador externo | Reportes y exportes, **solo lectura**, sin costo en el plan |

Los roles son plantillas; el administrador puede crear roles propios a partir de permisos ([F2] si complica el MVP).

### 6.2 Tipos de permiso

1. **Por módulo:** ver o no ver el módulo.
2. **Por acción:** crear, editar, anular, aprobar, exportar.
3. **De visibilidad:** ver costos, márgenes, utilidad, existencias de otras sedes, datos de pacientes.
4. **Con autorización del supervisor:** la acción se permite si un usuario con permiso la autoriza **en el momento**, con su clave o huella (WebAuthn).

### 6.3 Acciones que exigen autorización del supervisor (configurables)

| Acción | Por defecto |
|---|---|
| Anular una venta o una línea ya agregada | Sí |
| Descuento manual mayor al X % (X configurable, por defecto 10 %) | Sí |
| Cambiar precio en la caja | Sí |
| Abrir el cajón sin venta | Sí |
| Vender bajo el costo fuera de liquidación | Sí |
| Elegir un lote distinto al FEFO | No (solo queda registrado) |
| Devolución | Sí |
| Editar base de caja | Sí |
| Anular cierre de caja | Sí (solo administrador) |

### 6.4 Seguridad de acceso

- **Sin credenciales de fábrica.** El administrador crea su clave al registrarse; las claves temporales exigen cambio en el primer ingreso.
- **Verificación en dos pasos** obligatoria para administradores ([MVP]) y opcional para otros.
- **Sesiones:** vista de sesiones activas, marcado de sesiones sospechosas (IP nueva, múltiples sesiones) y cierre remoto.
- **Bloqueo** tras intentos fallidos con desbloqueo por administrador o correo.
- **Recuperación de clave** por correo; nunca con un PIN compartido.

### 6.5 Terminales autorizadas

**Objetivo:** solo los dispositivos aprobados pueden **abrir caja y facturar**.

1. El administrador crea la terminal en *Configuración → Terminales* y le asigna sede, caja y bodega.
2. Desde el dispositivo se completa el emparejamiento:
   - **PC (Windows/Chrome/Edge):** llave de acceso WebAuthn de plataforma (Windows Hello), no sincronizable.
   - **Tablet o equipos sin llave de plataforma confiable:** código de emparejamiento de un solo uso (10 minutos) que genera un token de dispositivo revocable.
3. En cada apertura de turno, la nube envía un reto que la terminal firma; la sesión queda marcada **"Terminal autorizada · Caja 1"**.
4. Sin terminal autorizada, el usuario puede consultar según su rol, pero **no operar la caja**.
5. El administrador puede **revocar** una terminal al instante.

> **Advertencia técnica:** en iPad las llaves de acceso suelen sincronizarse con la cuenta del usuario; por eso en tablets se usa el código de emparejamiento como factor de dispositivo.

---

## 7. Sistema de diseño de la interfaz

La interfaz debe verse y comportarse **como los bocetos aprobados** (lienzo "CloudFarma – Pantallas"): caja de venta de escritorio, caja en tablet, inicio del administrador y los 14 módulos del menú. Esta sección fija los valores exactos.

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

---

## 8. Navegación y estructura de pantallas

### 8.1 Menú lateral (exacto)

Fondo `#0F2A24`, ancho 248 px. De arriba abajo:

1. Logo: cuadro menta `#2BB596` con "+" y texto **CloudFarma** (Space Grotesk 20 px).
2. Selector de empresa y sede: "Droguería La Salud / Sede Centro ▾".
3. Grupos (título en mayúsculas 11 px `#8FB0A7`):

| Grupo | Ítems |
|---|---|
| **INICIO** | Tablero |
| **VENDER** | Caja · Clientes · Créditos · *(Promociones, recomendado moverla aquí desde Configuración)* |
| **INVENTARIO** | Productos · Compras · Lotes y vencimientos · Ubicaciones |
| **DINERO** | Turnos y arqueos · Gastos · Cartera y pagos |
| **FARMACIA** | Controlados · Temperatura · SISMED |
| **MÁS** | Reportes · Configuración |

4. Al final: botón **"Hablar con soporte"** (fondo menta, ícono de chat).

Ítem activo: fondo `#2BB596`, texto `#0F2A24` 600. El menú respeta los permisos: lo que el rol no puede ver no aparece.

### 8.2 Estructura común de una página de módulo

Todas las pantallas de módulo (sección 11) siguen el mismo esquema de los bocetos:

```
┌─────────┬──────────────────────────────────────────────────────────────┐
│         │ Grupo · contexto (13 px apagado)                [Secund.] [Principal] │
│  MENÚ   │ Título de la página (Space Grotesk 28 px)                         │
│ LATERAL │ Subtítulo con el dato clave (14 px apagado)                       │
│         ├──────────────────────────────────────────────────────────────┤
│         │ [Banner opcional: aviso o "por verificar"]                     │
│         │ [Buscador 340 px] [Chip activo] [Chip] [Chip] …                │
│         │ [KPI] [KPI] [KPI] [KPI]   ← 4 indicadores con comparación      │
│         │ ┌──────────── Tabla principal (2/3) ──────┐ ┌─ Panel (1/3) ─┐ │
│         │ │ Encabezado gris, filas con badges,       │ │ Detalle del   │ │
│         │ │ fila seleccionada resaltada              │ │ registro      │ │
│         │ └──────────────────────────────────────────┘ │ seleccionado, │ │
│         │                                              │ acciones      │ │
│         │                                              └───────────────┘ │
└─────────┴──────────────────────────────────────────────────────────────┘
```

Padding de contenido: 24 px arriba, 28 px a los lados; separación entre bloques de 16 px.

### 8.3 Mapa de pantallas

| Ruta | Pantalla | Sección |
|---|---|---|
| `/` | Tablero | 10 |
| `/caja` | Caja (venta) | 9 |
| `/clientes` | Clientes | 11.1 |
| `/creditos` | Créditos | 11.2 |
| `/productos` | Productos | 11.3 |
| `/compras` | Compras | 11.4 |
| `/lotes` | Lotes y vencimientos | 11.5 |
| `/ubicaciones` | Ubicaciones | 11.6 |
| `/turnos` | Turnos y arqueos | 11.7 |
| `/gastos` | Gastos | 11.8 |
| `/cartera` | Cartera y pagos | 11.9 |
| `/controlados` | Controlados | 11.10 |
| `/temperatura` | Temperatura | 11.11 |
| `/sismed` | SISMED | 11.12 |
| `/reportes` | Reportes | 11.13 |
| `/configuracion/*` | Configuración | 11.14 |
| `/promociones` | Promociones | 12 |
| `/c/{token}` | Comprobante público (cliente) | 9.12 |

---

## 9. Pantalla de Caja (venta)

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
- [DECISIÓN PENDIENTE] Emitir **factura electrónica en todas las ventas** (simplifica a un solo documento) vs. tiquete POS + factura. Depende de costos y de la modalidad de facturación (sección 16).

### 9.11 Ventanas de la venta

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

---

## 10. Pantalla de Inicio (tablero)

Boceto: "Inicio · Administrador (escritorio)". Es la pantalla de llegada del **administrador**. Otros roles tienen su propio inicio (10.3).

### 10.1 Distribución

```
┌─ MENÚ ─┬────────────────────────────────────────────────────────────────────────────┐
│        │ Viernes 27 de noviembre                [Terminal autorizada · Caja 1] [Nueva compra] [+ Nueva venta] │
│        │ Buenos días, así va tu droguería                                              │
│        │ ┌ AVISO DIAN: 3 documentos sin enviar · plazo 20 horas      [Reintentar envío] ┐ │
│        │ [Ventas hoy] [Utilidad bruta] [Ventas registradas] [Efectivo esperado en caja] │
│        │ ┌ Para revisar esta semana ┐ ┌ Vencimientos (semáforo + tabla) ┐              │
│        │ ┌ Inventario que pide acción┐ ┌ Ventas por hora · hoy           ┐              │
│        │ ┌ Próximos 7 días           ┐ ┌ Farmacia y cumplimiento         ┐              │
└────────┴────────────────────────────────────────────────────────────────────────────┘
```

Dos columnas iguales de tarjetas bajo los indicadores.

### 10.2 Bloques

| Bloque | Contenido |
|---|---|
| **Encabezado** | Fecha; saludo "Buenos días, así va tu droguería"; terminal; botones *Nueva compra* y *+ Nueva venta* |
| **Aviso DIAN** | Documentos emitidos sin internet pendientes de transmitir, plazo restante y *Reintentar envío*. Solo aparece si hay pendientes |
| **Indicadores** | **Ventas hoy** ($1.850.000 · ▲ 12 % vs. viernes pasado) · **Utilidad bruta** ($518.000 · margen 28 % · ▼ 1 punto) · **Ventas registradas** (146 · ticket promedio $12.670) · **Efectivo esperado en caja** ($640.000 · 2 de 2 cajas abiertas). Si falta información (por ejemplo costos), la tarjeta explica por qué y cómo resolverlo |
| **Para revisar esta semana** | Alertas inteligentes comparadas con las 4 semanas anteriores: mermas que suben, caja que descuadra seguido, producto que dejó de venderse, descuentos fuera de lo normal; cada una con su enlace de acción |
| **Vencimientos** | Semáforo (menos de 30 días / 30 a 90 / más de 90, con lotes y valor) y tabla de lotes urgentes con ubicación, días y acción (Liquidar 30 %, Pasar a exhibición) |
| **Inventario que pide acción** | Agotados o bajo el mínimo; ventas perdidas de los últimos 7 días; botón *Armar pedido sugerido* |
| **Ventas por hora · hoy** | Barras por hora; horas futuras en tono claro; pico del día |
| **Próximos 7 días** | Agenda: pagos a proveedores (en mora / hoy / pendiente), cobros a clientes, vencimiento de registros INVIMA y del certificado de firma digital |
| **Farmacia y cumplimiento** | Tomas de temperatura y humedad del día (mañana, mediodía, tarde, nevera), controlados dispensados con registro, estado del reporte SISMED, productos sin registro INVIMA |

### 10.3 Inicio por rol

| Rol | Inicio |
|---|---|
| Administrador | Tablero completo (10.2) |
| Regente | Vencimientos, controlados, temperatura, productos sin INVIMA, fórmulas pendientes |
| Cajero | Directo a la **Caja** con su turno; resumen de su turno |
| Bodega | Compras por recibir, lotes por ubicar, conteos pendientes |
| Contador | Reportes y exportes |

Versión celular del tablero: una columna con indicadores y alertas; sin calendario grande.

---

## 11. Módulos

Cada módulo sigue la estructura común de página (8.2). Para cada uno se indica propósito, pantalla, reglas y fase. Los bocetos están en el lienzo "CloudFarma – Pantallas".

### 11.1 Clientes [MVP]

**Propósito:** registrar clientes, sus autorizaciones de datos, crédito y fidelización.

**Pantalla**
- Encabezado: *Clientes* · "1.284 clientes registrados · 642 con autorización de datos" · [Importar] [+ Nuevo cliente].
- Filtros: buscador (nombre, cédula o teléfono) · Todos · Con crédito · Convenio empresas · Autorizaron promociones · Datos incompletos.
- Indicadores: clientes activos del mes · con crédito vigente · saldo en monederos · % que autorizó promociones.
- Tabla: Cliente · Documento (enmascarado) · Teléfono (enmascarado) · Tipo / lista de precios · Última compra · Crédito (badge: al día / vence hoy / en mora) · Datos (badge: comprobante y promos / solo comprobante / sin autorización).
- Panel del cliente: datos · **autorizaciones con fecha** (comprobante por WhatsApp, promociones) · fidelización (monedero, compras del año) · últimas compras · aviso de historial de fórmulas restringido · [Editar] [Nueva venta].

**Reglas**
- **RN-CLI-01.** "Consumidor final" es un cliente genérico del sistema, no editable.
- **RN-CLI-02.** Las autorizaciones se guardan como registros con fecha, canal, terminal y usuario; retirar una autorización no borra la anterior, crea una nueva.
- **RN-CLI-03.** El historial de fórmulas solo lo ven regente y administrador; cada consulta se audita.
- **RN-CLI-04.** Tipos de cliente (público general, adulto mayor, convenio empresa, mayorista) determinan la lista de precios por defecto.

### 11.2 Créditos [MVP]

**Propósito:** ventas a crédito a clientes, planes de pago, abonos y recordatorios.

**Pantalla**
- Encabezado: *Créditos a clientes* · [Exportar] [Registrar abono].
- Filtros: Todos · Al día · Vencen esta semana · En mora · Pagados.
- Indicadores: cartera total · en mora · vence esta semana · recaudado este mes.
- Tabla: Cliente · Venta (número y fecha) · Plan · Pagado (de total) · Saldo · Próxima cuota · Estado.
- Panel: plan de cuotas con estado · abonos (fecha, medio, quién registró) · condiciones (interés, fecha límite en la factura) · [Recordatorio por WhatsApp] [Registrar abono].

**Reglas**
- **RN-CRE-01.** Un crédito nace de una venta; su saldo es la venta menos los abonos.
- **RN-CRE-02.** Planes: cuotas (número y periodicidad) o abonos libres; interés opcional.
- **RN-CRE-03.** Un abono nunca se borra; se anula con motivo.
- **RN-CRE-04.** Cupo de crédito por cliente (configurable); superar el cupo requiere supervisor.

### 11.3 Productos [MVP]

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

### 11.4 Compras [MVP]

**Propósito:** registrar la mercancía que entra, con lote, vencimiento y ubicación.

**Pantalla**
- Encabezado: *Compras* · "Registra la mercancía con lote, vencimiento y ubicación" · [Órdenes de compra] [Importar XML de factura] [+ Nueva compra].
- Banner verde cuando la compra viene del XML: "Factura importada desde el XML del proveedor. Productos, cantidades y costos se llenaron solos. Completa lote, vencimiento y ubicación donde falte."
- Tabla de la compra en registro: Producto · **Llega en** (10 cajas x50) · Unidades (500) · Lote · Vence · Ubicación · Costo (con variación frente a la última compra) · Precio de venta (con margen resultante).
- Panel resumen: proveedor, factura, forma de pago (contado / crédito X días y vencimiento), subtotal, impuestos, total; **avisos** (productos sin lote, alza de costo con opción de actualizar precio, refrigerados: verificar cadena de frío); [Imprimir etiquetas de lo recibido] [Confirmar recepción].

**Flujos**
1. **Factura directa** [MVP]: un paso, registra la compra y alimenta el inventario.
2. **Importar XML** [MVP]: lee la factura electrónica del proveedor (productos, cantidades, costos, impuestos); el usuario completa lote, vencimiento y ubicación. Los productos se relacionan con el catálogo por código; los no reconocidos se relacionan una vez y el sistema lo recuerda para ese proveedor.
3. **Orden de compra → recepción → factura** [F2], con recepción parcial.
4. **Sugerencia de compra** [MVP]: productos bajo el mínimo, cantidad a pedir para llegar al máximo, **redondeada a la presentación de compra**; considera ventas perdidas.

**Reglas**
- **RN-COM-01.** Se registra en la **presentación en que llega** y se convierte a unidades mínimas.
- **RN-COM-02.** Lote y vencimiento son obligatorios para productos que manejan lote; la recepción no se confirma sin ellos.
- **RN-COM-03.** Una compra confirmada no se edita ni se borra; se corrige con **devolución al proveedor** o **ajuste con motivo**.
- **RN-COM-04.** Al confirmar, si el costo cambió más de X %, se sugiere revisar el precio de venta.
- **RN-COM-05.** Compra a crédito → genera cuenta por pagar (11.9). Descuento por pronto pago configurable por proveedor.

### 11.5 Lotes y vencimientos [MVP]

**Propósito:** controlar lo que vence, liquidarlo a tiempo y sacar lo vencido de la venta.

**Pantalla**
- Encabezado: *Lotes y vencimientos* · "657 lotes activos · sale primero el que vence antes" · [Exportar] [Mover a cuarentena].
- Indicadores (semáforo): **Vencidos** (bloqueados) · **Menos de 30 días** · **30 a 90 días** · **Más de 90 días**, con número de lotes y valor.
- Filtros: Todos · Por vencer · Vencidos · En cuarentena · Con liquidación activa.
- Tabla: Producto · lote · Ubicación · Cantidad · Vence (badge: "Vencido hace 2 días", "12 días", "47 días") · Valor a costo · Estado (bloqueado, liquidación −30 %, sin acción, en cuarentena) · Acción (mover a cuarentena, ver promoción, pasar a exhibición, devolver o dar de baja).
- Panel **Liquidación automática**: reglas activas (90 días −10 %, 60 días −20 %, 30 días −30 %; controlados excluidos), resultados del mes (recuperado con liquidación, mermas por vencimiento, devuelto a proveedores), [Editar reglas].

**Reglas**
- **RN-LOT-01.** Los rangos del semáforo y la ventana de alerta son configurables por empresa (ej.: amarillo a 6 meses, rojo a 4 meses).
- **RN-LOT-02.** Un lote vencido se bloquea automáticamente para la venta al iniciar el día (y en tiempo real).
- **RN-LOT-03.** Mover a cuarentena es un traslado a una ubicación no vendible; dar de baja es una **merma** con motivo y costo.
- **RN-LOT-04.** La liquidación aplica **solo al lote** que cumple la regla, no al producto entero.

### 11.6 Ubicaciones [MVP]

**Propósito:** organizar físicamente el inventario y encontrarlo rápido.

**Pantalla**
- Encabezado: *Ubicaciones* · [Imprimir etiquetas] [+ Nueva ubicación].
- Tabla jerárquica: Ubicación (Exhibición → Vitrina A · nivel 1, nivel 2…; Bodega → estantes; Nevera 1; Gabinete con llave; Cuarentena) · Código (CEN-EXH-A-02) · Condición (ambiente / refrigerado 2–8 °C / control especial / no vendible) · Productos · Último conteo.
- Panel de la ubicación seleccionada: contenido (producto, lote, cantidad) · conteo cíclico (último, resultado, próximo) · **etiqueta del estante** (código de barras + código legible + nombre) · [Contar ahora] [Imprimir etiqueta].

**Reglas**
- **RN-UBI-01.** Árbol configurable por sede: sede → zona → mueble → nivel/posición.
- **RN-UBI-02.** Cada ubicación tiene **condición**; el sistema impide ubicar un refrigerado fuera de una ubicación refrigerada o vender desde cuarentena.
- **RN-UBI-03.** Ubicaciones **opcionales**: una droguería pequeña puede trabajar con una ubicación única por defecto.
- **RN-UBI-04.** Flujos por escaneo: recepción y ubicación (escanear estante + producto), traslados internos (bodega → exhibición), conteos cíclicos por ubicación, retiro de vencidos.

### 11.7 Turnos y arqueos [MVP]

**Propósito:** controlar el dinero de cada turno.

**Pantalla**
- Encabezado: *Turnos y arqueos* · [Exportar] [Cerrar mi turno].
- Indicadores: cajas abiertas (y quién) · efectivo esperado ahora · descuadre del mes (cierres con diferencia) · alerta de descuadres repetidos.
- Tabla de cierres: Fecha · turno · Caja · Cajero · Base · Ventas · Efectivo esperado · Contado · Diferencia (badge).
- Panel del cierre: **cuadre por método de pago** (efectivo, Nequi, tarjeta…) · **contador de billetes** ($100.000 × 2, $50.000 × 4…) · nota del arqueo ciego y del cajero · [Imprimir] [Ver ventas del turno].

**Reglas**
- **RN-TUR-01.** Apertura con **base inicial**; sin turno abierto no se factura.
- **RN-TUR-02.** Durante el turno: total en caja en tiempo real, desglose por método, "debe tener" en efectivo, ingresos y retiros.
- **RN-TUR-03.** Cierre con arqueo **por método de pago**; el sistema calcula sobrante o faltante.
- **RN-TUR-04.** **Arqueo ciego** configurable por método.
- **RN-TUR-05.** Denominaciones de billetes y monedas configurables.
- **RN-TUR-06.** Un cierre no se edita; se anula solo por el administrador con motivo.

### 11.8 Gastos [MVP]

**Propósito:** registrar gastos, caja menor e ingresos o retiros de efectivo.

**Pantalla**
- Encabezado: *Gastos* · [Categorías] [+ Registrar gasto].
- Filtros: Todos · Caja menor · Pagados desde caja · Pagados por banco · Retiros e ingresos de caja · Sin soporte.
- Indicadores: gastos del mes · saldo caja menor · retiros de caja hoy · gastos sin soporte.
- Tabla: Fecha · Concepto · Categoría · Pagado desde (caja, caja menor, banco) · Método · Valor · Soporte (foto, PDF, sin soporte).
- Panel: gastos por categoría (barras) · caja menor (fondo, gastado, saldo) · [Reembolsar caja menor].

**Reglas**
- **RN-GAS-01.** Un gasto pagado desde una caja se descuenta en el cierre de ese turno.
- **RN-GAS-02.** Soporte (foto o PDF) recomendado; configurable como obligatorio sobre cierto valor.

### 11.9 Cartera y pagos [MVP básico]

**Propósito:** cuentas por pagar a proveedores, por cobrar a clientes y bancos.

**Pantalla**
- Pestañas: **Por pagar a proveedores** · Por cobrar a clientes · Bancos.
- Indicadores: por pagar · vencido · próximos 7 días · saldo en bancos.
- Tabla por pagar: Proveedor · Factura · Recibida · Vence · Total · Saldo · Estado (en mora, vence en X días, abono parcial, pendiente, pagada).
- Panel de pago: factura, saldo, días en mora · pago (desde qué cuenta, valor, soporte) · saldos de bancos · [Abono parcial] [Registrar pago].

**Reglas**
- **RN-CAR-01.** Las compras a crédito generan cuentas por pagar automáticamente.
- **RN-CAR-02.** Pagos parciales permitidos; cada pago con soporte y cuenta de origen.
- **RN-CAR-03.** Conciliación bancaria [F2].

### 11.10 Controlados [MVP]

**Propósito:** registrar cada dispensación de medicamentos de control especial y llevar su libro de movimientos.

**Pantalla**
- Banner azul: los datos obligatorios, el formato del libro y los reportes se ajustan a la norma vigente **[POR VERIFICAR]**.
- Pestañas: **Dispensaciones** · Libro de movimientos · Saldos por producto · Médicos prescriptores.
- Indicadores: productos controlados · dispensaciones del mes · fórmulas con foto · diferencias en conteo.
- Tabla: Fecha · Medicamento · lote · Cantidad · Paciente (enmascarado) · Médico prescriptor (y registro) · Fórmula (número, foto adjunta) · Dispensó.
- Panel: libro del producto (saldo inicial, entradas, dispensaciones, saldo en sistema, conteo físico) · directorio de médicos · aviso de dato sensible · [Agregar médico] [Ver libro completo].

**Reglas**
- **RN-CTR-01.** La venta de un controlado **no se puede cobrar** sin el registro completo.
- **RN-CTR-02.** Los controlados se ubican en una ubicación de **control especial** y quedan **excluidos de promociones** por defecto.
- **RN-CTR-03.** El **libro de movimientos** es activable para cualquier grupo de productos (por ejemplo, antibióticos).
- **RN-CTR-04.** **Directorio de médicos** reutilizable (nombre, registro profesional, especialidad).
- **RN-CTR-05.** Conteo físico periódico con comparación contra el libro.

### 11.11 Temperatura y humedad [MVP manual · F2 sensores]

**Propósito:** planilla digital de condiciones de almacenamiento.

**Pantalla**
- Encabezado: *Temperatura y humedad* · "tres tomas al día por área" · [Descargar planilla PDF] [Excel] [Registrar toma].
- Indicadores: tomas de hoy (2 de 3, pendiente 4 p. m.) · fuera de rango este mes · nevera ahora · cumplimiento del mes.
- Gráficas de 14 días: ambiente (máxima del día) y nevera (con el valor fuera de rango en rojo).
- Tabla planilla: Fecha · Área · Mañana · Mediodía · Tarde · Responsable · Novedad.
- Panel: rangos por área (configurables) · alertas (toma faltante avisa a responsables; valor fuera de rango exige novedad) · nota de sensores automáticos.

**Reglas**
- **RN-TEM-01.** Tres tomas diarias por área (horarios configurables); si falta una, avisa a los responsables.
- **RN-TEM-02.** Valor fuera de rango obliga a registrar una **novedad** (causa y acción).
- **RN-TEM-03.** Rangos configurables por área; los exigidos por la norma [POR VERIFICAR].
- **RN-TEM-04.** Se activa por empresa; no viene encendido por defecto.

### 11.12 SISMED [MVP · POR VERIFICAR]

**Propósito:** generar los archivos de ventas y compras de medicamentos para el reporte de precios.

**Pantalla**
- Banner azul: estructura de archivos, periodicidad y quién debe reportar **[POR VERIFICAR]**.
- Indicadores: periodo seleccionado · registros de venta · registros de compra · con observaciones.
- Tabla de validaciones: productos sin código CUM · ventas excluidas manualmente · compras sin proveedor válido · precios sobre el máximo regulado · unidades sin presentación comercial; con estado y acción.
- Panel: historial de reportes generados · estado de los archivos del periodo · [Vista previa] [Generar archivos].

**Reglas**
- **RN-SIS-01.** Los archivos se arman con ventas y compras ya registradas; nadie digita de nuevo.
- **RN-SIS-02.** Las ventas fraccionadas se convierten a la presentación que exija el reporte.
- **RN-SIS-03.** Exclusión manual de documentos con motivo.

### 11.13 Reportes [MVP esenciales · F2 programados]

**Pantalla:** buscador y chips (Todos, ★ Favoritos, Ventas, Rentabilidad, Inventario, Compras, Caja y dinero, Cumplimiento); tarjetas por grupo con la lista de reportes; panel de **reportes programados** y acceso del contador.

**Catálogo de reportes**

| Grupo | Reportes |
|---|---|
| Ventas | Por día/semana/mes con comparativo · por hora · por producto, categoría, laboratorio y marca · más vendidos · por vendedor y cajero · por sede y caja · por forma de pago · por tipo de documento · mejores clientes · devoluciones y anulaciones · descuentos otorgados |
| Rentabilidad | Margen por producto, laboratorio, marca y categoría · mejor y peor margen · utilidad bruta · estado de resultados simple |
| Inventario | Existencias por sede/bodega/ubicación · valor a costo · kardex · movimientos por usuario · rotación · productos quietos · próximos a vencer y vencidos · mermas · diferencias de conteo |
| Compras | Por proveedor · sugerencia de compra · **ventas perdidas** · evolución de costos · cuentas por pagar |
| Caja y dinero | Cierres y descuadres por cajero · ingresos y retiros de efectivo · gastos por categoría · cartera |
| Promociones | Efectividad por promoción · recuperado por liquidación |
| Cumplimiento | Planilla de temperatura · libro de controlados · archivos SISMED · auditoría |

**Reglas:** todo reporte con filtros (fechas, sede, usuario, producto) y exportación a Excel y PDF. Reportes programados por correo o WhatsApp [F2]. Análisis ABC y pronóstico [F2/F3].

### 11.14 Configuración [MVP]

Pestañas: **Empresa** · **Sedes y cajas** · **Terminales** · **Usuarios y roles** · **Impuestos** · **Métodos de pago** · **Numeraciones DIAN** · **Promociones** (o en su propio menú) · **Alertas** · **Comprobantes** · **Integraciones**.

| Pestaña | Contenido |
|---|---|
| Empresa | Datos fiscales (NIT, razón social, dirección, municipio), logo (marca propia en pantalla y comprobantes), formato de moneda (sin decimales), zona horaria |
| Sedes y cajas | Sedes, cajas por sede, bodega y ubicación por defecto, base de caja, denominaciones de billetes |
| Terminales | Emparejar, ver estado, revocar (6.5) |
| Usuarios y roles | Tabla: Usuario · Rol · Sedes · **Ve costos y utilidad** · Último acceso (y dispositivo) · Estado. Panel: roles, acciones que requieren supervisor, terminales |
| Impuestos | Tabla de impuestos (IVA, INC, impuesto a bolsas, impuestos saludables, retenciones) con valor, vigencia y si el precio los incluye; asignación por producto o categoría [POR VERIFICAR clasificación tributaria] |
| Métodos de pago | Efectivo, Nequi, Daviplata, Bancolombia, tarjeta, Sistecrédito, Addi…; ícono, estado y "conteo manual" para arqueo ciego |
| Numeraciones DIAN | Tipo de documento, prefijo, rango autorizado, resolución, vigencia, numeración preferida; alertas de rango y vigencia por agotarse |
| Alertas | Ventanas de vencimiento, semáforo, mínimos, temperatura, notificaciones al dueño |
| Comprobantes | Opción por defecto (impreso/QR/WhatsApp/correo), plantilla del tiquete (80/58 mm), textos legales |
| Integraciones | Proveedor de facturación electrónica, impresora en la nube, WhatsApp, correo, (futuras: Rappi, contabilidad) |

---

## 12. Motor de precios y promociones

### 12.1 Concepto

No es un conjunto de pantallas separadas, sino **un motor de reglas**. Cada regla tiene la misma estructura:

| Parte | Opciones |
|---|---|
| **A qué productos** | Producto, presentación, laboratorio, marca, categoría, principio activo, población objetivo (pediátrico/adulto/geriátrico), **lotes que vencen en menos de X días** |
| **A quién** | Todos, tipo de cliente, lista de precios, clientes con cupón |
| **Cuándo** | Rango de fechas, días de la semana, franja horaria, recurrencia |
| **Dónde** | Todas las sedes o algunas |
| **Qué hace** | % de descuento, valor fijo de descuento, precio especial, 2x1 / lleva N paga M, segunda unidad al X % |
| **Límites** | Usos totales, usos por cliente, unidades de la promoción, presupuesto |
| **Combinación** | Acumulable o no; prioridad |

### 12.2 Interfaz

- **Plantillas** para crear rápido: *Liquidar próximos a vencer* · *Descuento por laboratorio* · *Promo de temporada* · *Día o franja horaria* · *Cupón*. Cada una abre un formulario corto; modo **Avanzado** para combinaciones.
- Lista de promociones con estado (activa, programada, terminada), vigencia, alcance y resultados.
- **Simulador** [F2]: "¿cómo queda?" muestra el precio final de productos de ejemplo antes de activar.

### 12.3 Reglas del motor

- **RN-PRM-01.** Si aplican varias reglas, **gana la mejor para el cliente y no se acumulan**, salvo las marcadas como acumulables.
- **RN-PRM-02.** **Piso de precio:** ninguna regla baja del costo ni de un margen mínimo configurable sin autorización, **excepto la liquidación por vencimiento** configurada a propósito.
- **RN-PRM-03.** **Exclusiones por defecto:** medicamentos controlados.
- **RN-PRM-04.** **Trazabilidad:** cada línea de venta guarda qué regla se aplicó; el descuento aparece correctamente en el documento electrónico.
- **RN-PRM-05.** La liquidación por vencimiento aplica **por lote** y es escalonada (ej.: 90 días −10 %, 60 días −20 %, 30 días −30 %).
- **RN-PRM-06.** Advertencia (no bloqueo) al vender con descuento un lote que vence antes de un tratamiento típico de uso crónico.
- **RN-PRM-07.** Cupones de un solo uso requieren conexión (evitar uso doble en cajas sin internet).
- **RN-PRM-08.** [POR VERIFICAR] Publicidad de medicamentos: el sistema permite promociones en todo el catálogo, pero **solo permite anunciar** (comunicaciones, carteleras, WhatsApp) las de productos de venta libre si la norma lo exige.
- **RN-PRM-09.** [POR VERIFICAR] Precios regulados: el precio base nunca supera el máximo regulado.

### 12.4 Fidelización [F2]

- **Monedero electrónico:** porcentaje de cada compra que el cliente acumula como saldo para compras futuras.
- **Puntos** como alternativa configurable.
- Requiere cliente identificado y autorización de datos.

### 12.5 Fases

- [MVP] Listas por tipo de cliente; descuentos % por producto, laboratorio, categoría o población; vigencia por fechas, días y horas; liquidación automática; piso de precio; trazabilidad.
- [F2] Cupones, 2x1 y combos, topes, simulador, efectividad, monedero.

---

## 13. Alertas, notificaciones y auditoría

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

---

## 14. Modelo de datos

### 14.1 Convenciones

- Identificadores `uuid` (v7 para orden temporal).
- Toda tabla de negocio con `empresa_id` (RG-12) y, cuando aplica, `sede_id`.
- Columnas comunes: `creado_en`, `creado_por`, `actualizado_en`, `actualizado_por`, `activo` (maestros).
- Dinero: `bigint` en pesos (RG-10). Cantidades: `integer` en unidades mínimas (RG-05).
- Documentos confirmados: sin `UPDATE` de campos de negocio ni `DELETE` (RG-01); se controla en la capa de aplicación y con permisos/triggers en la base.
- Nombres de tablas en español sin tildes, en singular, `snake_case`.

### 14.2 Plataforma y seguridad

| Entidad | Campos clave |
|---|---|
| `empresa` | nit, razon_social, nombre_comercial, logo_url, plan, estado, parametros (json) |
| `sede` | empresa_id, nombre, direccion, municipio, ubicacion_vendible_defecto |
| `caja` | sede_id, nombre, base_defecto, bodega_id |
| `terminal` | caja_id, nombre, tipo (pc/tablet), metodo (webauthn/token), clave_publica / token_hash, estado, ultimo_uso, revocada_en |
| `usuario` | nombre, correo, telefono, hash_clave, mfa, estado, ve_costos |
| `rol`, `permiso`, `rol_permiso`, `usuario_rol` | Permisos por módulo, acción y visibilidad |
| `sesion` | usuario_id, terminal_id, ip, agente, inicio, fin, sospechosa |
| `autorizacion_supervisor` | accion, solicitante_id, supervisor_id, motivo, entidad, entidad_id, fecha |
| `auditoria` | usuario_id, terminal_id, ip, accion, entidad, entidad_id, antes (json), despues (json), motivo, fecha |
| `parametro` | clave (uvt, tope_pos_uvt, rangos_semaforo…), valor, vigente_desde, vigente_hasta |

### 14.3 Catálogo

| Entidad | Campos clave |
|---|---|
| `producto_maestro` (compartido, sin empresa_id) | gtin, nombre, principios, forma, concentracion, laboratorio, registro_invima, cum, foto_url, verificado |
| `producto` | producto_maestro_id (opcional), nombre, categoria_id, laboratorio_id, marca, forma_farmaceutica, via, liberacion, tipo_venta (libre/formula/controlado), refrigerado, rango_temp, fraccionable, unidad_minima, maneja_lote, minimo_u, maximo_u, ubicacion_defecto_id, poblacion_objetivo, impuesto_id, precio_incluye_impuesto, info_cliente, tipo (producto/servicio/combo), libro_movimientos_grupo |
| `principio_activo` | nombre |
| `producto_principio` | producto_id, principio_activo_id, concentracion_valor, concentracion_unidad |
| `presentacion` | producto_id, nombre, factor_unidades, es_venta, es_compra, precio_base |
| `codigo_barras` | presentacion_id, codigo, tipo (ean13/interno/gs1), principal |
| `precio_lista` | presentacion_id, lista_precios_id, precio |
| `lista_precios` | nombre, defecto |
| `equivalencia` | producto_id, equivalente_id, origen (automatica/manual) |
| `documento_producto` | producto_id, tipo (registro_invima/ficha/certificado), archivo_url, vence_en |
| `foto_producto` | producto_id, url, miniatura_url, principal, orden |
| `categoria`, `laboratorio`, `impuesto` | Maestros |

### 14.4 Inventario

| Entidad | Campos clave |
|---|---|
| `ubicacion` | sede_id, padre_id, nombre, codigo, condicion (ambiente/refrigerado/control_especial/cuarentena/devoluciones), vendible |
| `lote` | producto_id, numero, vence_en, registro_invima |
| `existencia` | lote_id, ubicacion_id, unidades, cajas_cerradas, unidades_caja_abierta (materializado desde movimientos) |
| `movimiento_inventario` | tipo (compra/venta/devolucion_venta/devolucion_proveedor/traslado/ajuste/merma/apertura_caja), documento_tipo, documento_id, lote_id, ubicacion_id, unidades (+/−), costo_unitario, usuario_id, motivo, fecha |
| `conteo` | ubicacion_id, fecha, usuario_id, estado; `conteo_linea` (lote_id, sistema_u, contado_u, diferencia) |
| `traslado` | origen_id, destino_id, estado; `traslado_linea` |
| `venta_perdida` | producto_id, presentacion_id, cantidad, sede_id, resultado (equivalente/encargo/nada), equivalente_vendido_id, fecha |
| `encargo` | cliente_id, producto_id, cantidad, estado, avisado_en |

### 14.5 Ventas y caja

| Entidad | Campos clave |
|---|---|
| `turno` | caja_id, terminal_id, usuario_id, base, abierto_en, cerrado_en, estado |
| `arqueo` | turno_id, metodo_pago_id, esperado, contado, diferencia, ciego; `arqueo_billete` (denominacion, cantidad) |
| `movimiento_efectivo` | turno_id, tipo (ingreso/retiro/apertura_cajon), valor, motivo, autorizacion_id |
| `venta` | turno_id, cliente_id, vendedor_id, lista_precios_id, subtotal, descuentos, impuestos, total, estado (en_espera/pagada/anulada), id_local (idempotencia), creada_sin_conexion |
| `venta_linea` | venta_id, presentacion_id, cantidad, unidades, precio_unitario, descuento, promocion_id, lote_id, ubicacion_id, impuesto_valor, total |
| `pago` | venta_id, metodo_pago_id, valor, referencia |
| `metodo_pago` | nombre, tipo, conteo_manual, activo |
| `documento_electronico` | venta_id / nota_id, tipo (fe/pos/nc/nd/ds), prefijo, numero, cufe_cude, estado (pendiente/enviado/validado/rechazado), contingencia, plazo_transmision, xml_url, pdf_url, respuesta (json) |
| `nota_credito` | venta_id, motivo, total; `nota_credito_linea` (venta_linea_id, cantidad, lote_id, ubicacion_id) |
| `comprobante_envio` | venta_id, canal, destino, token_publico, estado, enviado_en |
| `formula` | venta_id, paciente_doc, paciente_nombre, medico_id, numero, fecha, foto_url |
| `dispensacion_controlada` | venta_linea_id, formula_id, producto_id, lote_id, unidades, dispenso_id |
| `medico` | nombre, registro_profesional, especialidad |

### 14.6 Clientes, créditos y dinero

| Entidad | Campos clave |
|---|---|
| `cliente` | tipo_doc, documento, nombre, telefono, correo, tipo_cliente, lista_precios_id, cupo_credito, monedero_saldo |
| `autorizacion_datos` | cliente_id, finalidad (comprobante/promociones), otorgada (bool), canal, terminal_id, usuario_id, fecha |
| `credito` | venta_id, cliente_id, total, saldo, plan (cuotas/abonos), periodicidad, interes |
| `cuota` | credito_id, numero, vence_en, valor, estado |
| `abono` | credito_id, valor, metodo_pago_id, usuario_id, fecha, anulado |
| `proveedor` | nit, nombre, contacto, plazo_dias, descuento_pronto_pago |
| `compra` | proveedor_id, factura_numero, fecha, origen (manual/xml), forma_pago, vence_en, total, estado |
| `compra_linea` | compra_id, presentacion_id, cantidad_presentacion, unidades, costo, lote_numero, vence_en, ubicacion_id |
| `cuenta_por_pagar` | compra_id, saldo, vence_en, estado; `pago_proveedor` (valor, cuenta_bancaria_id, soporte_url) |
| `gasto` | categoria, concepto, valor, origen (turno/caja_menor/banco), metodo, soporte_url |
| `cuenta_bancaria` | nombre, tipo, saldo |

### 14.7 Farmacia y promociones

| Entidad | Campos clave |
|---|---|
| `registro_temperatura` | sede_id, area (ubicacion_id), fecha, toma (manana/mediodia/tarde), temperatura, humedad, usuario_id, novedad |
| `reporte_sismed` | periodo, estado, archivos (json), generado_por, generado_en; `sismed_exclusion` |
| `promocion` | nombre, tipo, alcance (json), condiciones (json), efecto (json), limites (json), acumulable, prioridad, vigencia, estado |
| `cupon` | promocion_id, codigo, usos_max, usos |
| `alerta` | tipo, entidad, entidad_id, severidad, mensaje, estado, creada_en |

### 14.8 Diagrama de relaciones principales

```
empresa ─┬─ sede ─┬─ caja ─── terminal
         │        ├─ ubicacion (árbol)
         │        └─ registro_temperatura
         ├─ producto ─┬─ presentacion ─── codigo_barras
         │            ├─ producto_principio ── principio_activo
         │            ├─ lote ─── existencia ── ubicacion
         │            └─ equivalencia
         ├─ venta ─┬─ venta_linea ── (presentacion, lote, ubicacion, promocion)
         │         ├─ pago
         │         ├─ documento_electronico
         │         └─ formula ── medico
         ├─ compra ── compra_linea ── (crea lote / movimiento)
         └─ movimiento_inventario  ← fuente de verdad de existencias
```

---

## 15. Arquitectura técnica

### 15.1 Visión general

**Monolito modular** (un solo backend desplegable, organizado por módulos con límites claros), **SaaS multiempresa** con base de datos compartida y seguridad a nivel de fila, **frontend PWA** con capacidad sin conexión, y **conectores** para lo que depende de terceros (facturación, impresión, mensajería).

```
┌────────────────────── Navegador (PC / tablet) ──────────────────────┐
│  CloudFarma PWA (Vue 3)                                              │
│  ├─ Caché local (IndexedDB): catálogo de la sede, lotes, precios,    │
│  │   promociones, cola de ventas sin conexión                        │
│  ├─ Service Worker (aplicación disponible sin internet)              │
│  └─ Impresión: tiquete HTML (kiosk-printing)                         │
└───────────────┬──────────────────────────────────────────────────────┘
                │ HTTPS (REST + WebSocket para eventos)
┌───────────────▼──────────────────── Nube ───────────────────────────┐
│  API (FastAPI) — módulos: plataforma, catálogo, inventario, ventas,  │
│  caja, compras, clientes, dinero, farmacia, promociones, reportes,   │
│  alertas, auditoría                                                  │
│  Trabajadores en segundo plano: documentos DIAN, alertas, reportes,  │
│  sincronización, envíos (correo/WhatsApp), miniaturas                │
│  PostgreSQL (RLS por empresa) · Redis (colas, caché) · S3 (archivos) │
│  Conectores: Facturación ─ Impresión en la nube ─ Mensajería         │
└──────────────────────────────────────────────────────────────────────┘
```

### 15.2 Stack recomendado

| Capa | Elección | Por qué |
|---|---|---|
| Frontend | **Vue 3 + TypeScript + Vite + Pinia + Vue Router** | Stack actual del equipo; TypeScript evita errores en un sistema con mucho cálculo |
| UI | Componentes propios con los tokens de la sección 7 (CSS variables) | Fidelidad a los bocetos; nada de plantillas genéricas |
| PWA | Workbox (service worker) + **Dexie** (IndexedDB) | Caché del catálogo y cola sin conexión |
| Búsqueda local | **MiniSearch** o índice propio en IndexedDB | Búsqueda < 100 ms por nombre, principio activo y código |
| Lista virtual | `vue-virtual-scroller` o equivalente | Miles de productos sin lentitud |
| Backend | **Python 3.12 + FastAPI + Pydantic v2** | Stack actual del equipo |
| ORM y migraciones | **SQLAlchemy 2 + Alembic** | Maduro, compatible con RLS |
| Base de datos | **PostgreSQL 16** con Row-Level Security, `pg_trgm` para búsqueda difusa | Multiempresa seguro |
| Colas | **Redis** + Arq/RQ/Celery | Envío a DIAN, alertas, reportes |
| Archivos | Almacenamiento tipo S3 | Fotos, PDF, XML, soportes |
| Tiempo real | WebSocket (o SSE) | Estado de documentos, alertas, sincronización |
| Autenticación | JWT de corta vida + refresh, **WebAuthn** (llaves de acceso), TOTP para 2FA | Terminales y supervisores |
| Observabilidad | Registros estructurados, métricas, trazas (OpenTelemetry), monitoreo de errores | Soporte |
| Pruebas | Pytest (backend), Vitest + Playwright (frontend) | Calidad de la caja |

[DECISIÓN PENDIENTE] Idioma del código (español sin tildes vs. inglés). Recomendación: **inglés para el código y español para el dominio en la documentación**, o español consistente si el equipo lo prefiere; lo importante es no mezclar.

### 15.3 Módulos del backend (núcleo vs. sector)

| Núcleo compartido con RestaurantERP | Capa CloudFarma |
|---|---|
| Plataforma (empresas, sedes, usuarios, roles, terminales, auditoría, parámetros) | Datos farmacéuticos del producto (principio activo, INVIMA, tipo de venta) |
| Catálogo base, presentaciones, códigos, fotos, selector de catálogo con 3 vistas | Lotes, vencimientos, FEFO, cajas abiertas, ubicaciones con condición |
| Inventario por movimientos | Equivalencias y ventas perdidas |
| Caja, turnos, arqueos, pagos, ventas en espera | Fórmulas, controlados, directorio de médicos |
| Facturación electrónica (conector) | Temperatura y humedad, SISMED |
| Impresión (conector), comprobante digital | Liquidación por vencimiento |
| Motor de promociones | Alertas farmacéuticas |
| Clientes, créditos, gastos, cartera | |
| Reportes base, alertas inteligentes | |

### 15.4 Multiempresa y seguridad de datos

- `empresa_id` en todas las tablas de negocio; **RLS** activo: cada conexión fija `app.empresa_id` y las políticas filtran todo.
- Roles de base de datos separados para la aplicación y para migraciones.
- Datos sensibles (fórmulas, pacientes, controlados) en tablas con permisos adicionales y cifrado de campos donde aplique.
- Respaldos automáticos diarios con retención y prueba periódica de restauración.

### 15.5 Sincronización sin conexión

- **Descarga:** al abrir la caja, se sincroniza el catálogo de la sede de forma incremental (cambios desde la última versión).
- **Ventas sin conexión:** se guardan con un `id_local` único (idempotencia) en una cola. Al reconectar se envían en orden; el servidor nunca duplica una venta con el mismo `id_local`.
- **Conflictos de inventario:** el servidor es la autoridad. Una venta hecha sin conexión **se acepta siempre** (ya ocurrió físicamente); si deja existencia negativa, se genera una **alerta de inconsistencia** para revisión (conteo o ajuste).
- **Numeración:** los documentos emitidos sin conexión usan un rango/prefijo de contingencia asignado a la terminal [POR VERIFICAR reglas de contingencia DIAN].
- **Límites sin conexión:** sin cupones de un solo uso, sin existencias de otras sedes, sin envío automático de WhatsApp.

### 15.6 Conectores

**Facturación electrónica** (interfaz `FacturacionConector`):

| Implementación | Estado |
|---|---|
| Proveedor tecnológico por API (firma por mandato) | [MVP] — opción A |
| Transmisión directa a la DIAN como software adquirido | [F2+] — opción B [POR VERIFICAR] |

**Impresión** (interfaz `ImpresionConector`): navegador (kiosk-printing) [MVP] · impresora en la nube Star/Epson [F2] · agente local [F3].

**Mensajería** (interfaz `MensajeriaConector`): correo [MVP] · enlace de WhatsApp [MVP] · API de WhatsApp Business [F2].

**Sensores** [F2]: integración nube a nube con sensores de temperatura.

Regla: el resto del sistema **nunca** llama a un proveedor directamente; siempre a través del conector.

### 15.7 API

- REST con versión (`/api/v1/...`), recursos en plural, paginación por cursor, filtros explícitos.
- Escrituras críticas con **clave de idempotencia** (ventas, pagos, compras).
- Eventos en tiempo real: `venta.creada`, `documento.validado`, `existencia.cambiada`, `alerta.nueva`, `turno.cerrado`.
- Documentación OpenAPI generada.

### 15.8 Despliegue

- Contenedores; entornos **desarrollo, pruebas y producción**.
- Migraciones automáticas en el despliegue.
- Despliegues sin interrupción para no afectar cajas abiertas.
- Página de estado del servicio para clientes.

---

## 16. Facturación electrónica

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

---

## 17. Normativa: conocida y por verificar

> Nada de esta tabla se implementa como regla fija hasta confirmarse con la fuente oficial vigente. Mientras tanto se deja **configurable** o **pendiente**.

| Tema | Lo que se necesita confirmar | Impacto en el sistema | Estado |
|---|---|---|---|
| Servicio farmacéutico | Requisitos para droguerías (Resolución 1403 de 2007, Decreto 780 de 2016) | Roles (regente/director técnico), registros obligatorios | [POR VERIFICAR] |
| Medicamentos de control especial | Datos obligatorios de cada dispensación, formato del libro, reportes, entidad (Fondo Nacional de Estupefacientes / entidad territorial) | Módulo Controlados | [POR VERIFICAR] |
| Venta con fórmula | Qué productos la exigen, qué se registra, antibióticos | Validación en caja, libro por grupo | [POR VERIFICAR] |
| Intercambiabilidad | Reglas para cambiar un medicamento recetado por otro | Equivalencias en productos con fórmula | [POR VERIFICAR] |
| Venta fraccionada | Información que debe acompañar unidades sueltas | Etiqueta o comprobante con lote y vencimiento | [POR VERIFICAR] |
| Almacenamiento | Rangos de temperatura y humedad, frecuencia de registro | Módulo Temperatura | [POR VERIFICAR] |
| Áreas | Cuarentena, devoluciones, vencidos | Ubicaciones no vendibles | [POR VERIFICAR] |
| SISMED | Quién reporta, periodicidad, estructura, uso del CUM | Módulo SISMED | [POR VERIFICAR] |
| Precios regulados | Medicamentos con precio máximo | Validación del precio base | [POR VERIFICAR] |
| Publicidad de medicamentos | Restricciones para anunciar productos con fórmula | Motor de promociones (RN-PRM-08) | [POR VERIFICAR] |
| Facturación electrónica | Ver sección 16; contingencia, numeración sin conexión, redondeo | Caja, documentos | Parcialmente confirmado |
| Tributario | IVA de medicamentos (excluidos/exentos), cosméticos, impuesto a bolsas, impuestos saludables, retenciones | Tabla de impuestos | [POR VERIFICAR] |
| Protección de datos | Ley 1581 de 2012: autorizaciones, datos sensibles, política de tratamiento | Clientes, fórmulas, huellas | Ley conocida; detalle [POR VERIFICAR] |
| Contacto comercial | Reglas sobre canales y horarios de mensajes comerciales | Promociones por WhatsApp | [POR VERIFICAR] |
| Conservación de documentos | Plazos de conservación de facturas y registros | Retención de datos | [POR VERIFICAR] |
| Clasificación AWaRe | Si aplica algún control en Colombia | Campo opcional en antibióticos | [POR VERIFICAR] |
| Dispensación a EPS | MIPRES, copagos, validación ADRES (Resolución 506 de 2021, Resolución 1092 de 2022) | Módulo institucional [F3] | [POR VERIFICAR] |

---

## 18. Modelo comercial y planes

> Precios **hipotéticos**, a validar con droguerías piloto. Falta incorporar el costo de la facturación electrónica (16.3).

### 18.1 Planes por sede

| | **Esencial** | **Profesional** | **Avanzado** | **Cadena** |
|---|---|---|---|---|
| Para quién | Droguería de barrio, 1 caja | Droguería establecida | Droguería grande o 2–3 sedes | 4+ sedes |
| Precio mensual por sede | $49.900 | $79.900 | $119.900 | A convenir |
| Pago anual (~20 % menos) | $39.900 | $63.900 | $95.900 | A convenir |
| Usuarios incluidos | 2 | 5 | Ilimitados | Ilimitados |
| Cajas incluidas | 1 | 2 | 3 | Según sede |

### 18.2 Funciones por plan

| Función | Esencial | Profesional | Avanzado | Cadena |
|---|:-:|:-:|:-:|:-:|
| Caja completa, facturación electrónica (cupo), sin internet, pago mixto, arqueo con contador de billetes | ✓ | ✓ | ✓ | ✓ |
| Comprobante digital (QR, correo, WhatsApp por enlace) | ✓ | ✓ | ✓ | ✓ |
| Catálogo maestro, presentaciones con unidad mínima, lotes, FEFO, alertas de vencimiento y mínimos | ✓ | ✓ | ✓ | ✓ |
| Compras con factura directa, mermas, kardex | ✓ | ✓ | ✓ | ✓ |
| **Cumplimiento:** controlados, venta con fórmula, temperatura, SISMED | ✓ | ✓ | ✓ | ✓ |
| Tablero y reportes básicos | ✓ | ✓ | ✓ | ✓ |
| Arqueo ciego, autorización del supervisor, terminales autorizadas | | ✓ | ✓ | ✓ |
| Crédito y cartera, vendedores y comisiones | | ✓ | ✓ | ✓ |
| Equivalencias, ventas perdidas, ubicaciones y etiquetas, conteos cíclicos | | ✓ | ✓ | ✓ |
| Importación XML de compras, sugerencia de compra | | ✓ | ✓ | ✓ |
| Listas por tipo de cliente, promociones básicas, liquidación automática | | ✓ | ✓ | ✓ |
| Reportes completos, rol contador | | ✓ | ✓ | ✓ |
| Motor de promociones completo, fidelización | | | ✓ | ✓ |
| Alertas inteligentes, reportes programados, notificaciones al dueño | | | ✓ | ✓ |
| Fórmulas digitalizadas, sensores de temperatura, documentos por producto | | | ✓ | ✓ |
| WhatsApp automático, impresión en la nube, visor de cliente | | | ✓ | ✓ |
| Multisede consolidado, traslados, encargos | | | ✓ | ✓ |
| Ventas institucionales, pronóstico, ABC, integraciones | | | | ✓ |
| Auditoría en pantalla | 90 días | 1 año | Completa | Completa |
| Soporte | Chat hábil | + teléfono | + fines de semana | Prioritario 7 días |

### 18.3 Complementos

Usuario adicional ($9.900/mes) · caja adicional ($14.900/mes) · usuarios de **solo consulta gratis** (contador, dueño) · paquetes de documentos electrónicos · paquetes de mensajes de WhatsApp · migración de datos (pago único) · capacitación presencial · **kits de hardware** configurados (lector 2D, impresora, cajón) · descuento por sedes (5 % de 3 a 5, 10 % desde 6).

### 18.4 Principios comerciales

- **Lo legal va en todos los planes.**
- **Cobrar por sede, no castigar usuarios:** cobrar mucho por usuario lleva a compartir claves y destruye la auditoría.
- **Prueba de 14–30 días del plan Profesional**, sin tarjeta.
- **Migración asistida** desde sistemas viejos como argumento de venta.

---

## 19. Requisitos no funcionales y metas

| Área | Meta |
|---|---|
| Rendimiento de caja | Escaneo → línea < 100 ms; venta típica < 15 s; 0 escaneos perdidos |
| Disponibilidad | ≥ 99,5 % mensual de la nube; la caja sigue vendiendo sin internet |
| Respuesta de la API | p95 < 300 ms en operaciones de caja |
| Capacidad | 6.000+ productos por sede sin degradación en la caja |
| Sincronización | Ventas sin conexión sincronizadas en < 1 min al reconectar |
| Seguridad | 2FA para administradores, RLS, cifrado en tránsito y en reposo, auditoría |
| Respaldos | Diarios, con restauración probada mensualmente |
| Accesibilidad | Contraste AA, navegación por teclado en escritorio, áreas táctiles de 44 px en tablet |
| Compatibilidad | Chrome y Edge recientes en Windows 10+; Chrome en Android; Safari en iPad (sin impresión silenciosa) |
| Soporte | Diagnóstico de lector e impresora en Configuración; página de estado |

---

## 20. Roadmap

| Fase | Contenido | Resultado esperado |
|---|---|---|
| **0. Fundamentos** | Verificación normativa (sección 17), decisión de facturación (16), elección de proveedor, validación de precios con 3–5 droguerías | Supuestos críticos confirmados |
| **1. Núcleo** | Plataforma multiempresa, usuarios, roles, terminales, auditoría; catálogo con presentaciones y catálogo maestro; inventario por movimientos con lotes, ubicaciones y cajas abiertas | Base técnica sólida |
| **2. Caja MVP** | Caja de escritorio completa (sección 9), cobro, comprobante digital, facturación por conector, sin internet, impresión por navegador | Se puede vender |
| **3. Operación MVP** | Compras (directa + XML), lotes y vencimientos, liquidación, turnos y arqueos, gastos, clientes y créditos, cartera básica, tablero | Se puede operar una droguería completa |
| **4. Farmacia MVP** | Controlados, temperatura, SISMED, equivalencias y ventas perdidas, reportes esenciales, caja en tablet | **Piloto con 1–3 droguerías** |
| **5. Fase 2** | Promociones completas, fidelización, alertas inteligentes ampliadas, notificaciones, reportes programados, impresión en la nube, visor de cliente, WhatsApp automático, fórmulas digitalizadas, sensores, órdenes de compra | Plan Avanzado |
| **6. Fase 3** | Ventas institucionales, dispensación a EPS, integraciones (Rappi, contabilidad), pronóstico de demanda | Plan Cadena y nuevos mercados |

**Piloto:** cada droguería piloto valida los cinco diferenciadores principales (equivalencias con ventas perdidas, liquidación automática, presentaciones con cajas abiertas, alertas inteligentes, SISMED) y la velocidad de la caja.

---

## 21. Decisiones y pendientes

### 21.1 Decisiones tomadas

| ID | Decisión |
|---|---|
| ADR-001 | CloudFarma es **SaaS multiempresa**, cobro **por sede**, mínimo 2 usuarios |
| ADR-002 | **Núcleo compartido con RestaurantERP** |
| ADR-003 | **100 % navegador y nube en el MVP**; sin agente local |
| ADR-004 | Inventario en **unidades mínimas** con presentaciones como conversiones y control de **cajas abiertas** |
| ADR-005 | **Lotes con ubicación** y venta **FEFO**; ubicaciones opcionales por empresa |
| ADR-006 | **Nada se borra**; corrección por documentos |
| ADR-007 | Las equivalencias **solo** sugieren mismo principio activo, concentración y forma; **no** se calculan combinaciones de concentración ni dosis |
| ADR-008 | Comprobante digital con **enlace seguro** en QR; WhatsApp por enlace en el MVP |
| ADR-009 | Impresión, facturación y mensajería detrás de **conectores** |
| ADR-010 | Interfaz según los bocetos aprobados (sección 7–11); caja de escritorio en 3 columnas, tablet en 2 |
| ADR-011 | Alertas de interacciones medicamentosas **fuera de alcance** (requiere base clínica licenciada y conlleva responsabilidad) |

### 21.2 Pendientes

| ID | Pendiente | Responsable |
|---|---|---|
| P-01 | Estrategia de costos de facturación electrónica (opción A/B, cupos por plan) | Dueño del producto |
| P-02 | Factura electrónica en todas las ventas vs. tiquete POS + factura | Dueño del producto + contador |
| P-03 | Verificación de toda la tabla de normativa (sección 17) | Dueño del producto + asesor farmacéutico/legal |
| P-04 | Precios definitivos de planes | Tras pilotos |
| P-05 | Idioma del código | Equipo de desarrollo |
| P-06 | Fuente de datos para sembrar el catálogo maestro (datos públicos oficiales de medicamentos) | Desarrollo [POR VERIFICAR licencia y disponibilidad] |
| P-07 | Ubicación de Promociones en el menú (recomendado: grupo Vender) | Diseño |
| P-08 | Proveedor de impresión en la nube a soportar primero (Star o Epson) | Desarrollo, tras pruebas con equipos |
| P-09 | Plazos de retención de auditoría y documentos | Legal |

---

## 22. Anexo: fuentes revisadas

**Competencia y mercado**

- MasControl / +Control: sitio web (inicio, droguerías, precios, facturación POS, multidispositivo, sucursales) y dos videos de demostración.
- SISMEDSOFT: video de demostración.
- UNOFARM (Oxerva, Perú): video de demostración.
- Alegra: POS para farmacias y facturación en salud.
- Aspel SAE (Siigo México): software para farmacias.
- GridPOS: página de farmacias y centro de ayuda (POS, cajas, lotes y kardex, productos, configuración, auditoría, huellero).
- MERLÍN: software para droguerías.
- Dynamia ERP: droguerías, impresión directa y planes.
- BusinessPro (Funcional Soft): software para droguerías.
- SureSell POS: droguería.
- SIFO Punto de Venta (México): video para farmacias.
- Sistema de farmacia gratuito en Python/Tkinter: video y comentarios de usuarios.

**Normativa y facturación (consultadas)**

- DIAN: Resolución 165 de 2023 (sistema de facturación, tiquete POS ≤ 5 UVT); Resolución 238 de 2025 (UVT 2026: $52.374); Decreto 358 de 2020 (validación previa y contingencia de 48 horas); Resolución 042 de 2020 y micrositio de proveedores tecnológicos (modalidades y requisitos).
- Precios publicados de proveedores con API: Dataico, Plemsi, Nextpyme, MATIAS API.
- Ley 1581 de 2012 (protección de datos personales).

**Bocetos de interfaz**

- Lienzo "CloudFarma – Pantallas": Caja · venta (escritorio), Caja · venta (tablet horizontal), Inicio · Administrador (escritorio), componente de menú lateral y 14 pantallas de módulos.

---

*Fin del documento. Cualquier cambio de alcance, regla global o interfaz se registra como ADR en la sección 21 antes de implementarse.*
