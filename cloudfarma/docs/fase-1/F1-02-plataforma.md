# F1-02 · Plataforma: empresas, acceso, roles, supervisor, terminales, auditoría y parámetros

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Contexto: [06-usuarios-roles-terminales.md](../06-usuarios-roles-terminales.md) · Tablas: [F1-01](F1-01-esquema-base-de-datos.md) §3

Esta parte es del **núcleo compartido** con RestaurantERP: no lleva nada específico de farmacia.

## 1. Contexto de empresa en cada petición

**RN-PLA-01.** Toda petición autenticada fija, al abrir la transacción:

```sql
SET LOCAL app.empresa_id = :empresa_id;
SET LOCAL app.usuario_id = :usuario_id;
```

- Se implementa como **dependencia de FastAPI** que abre la sesión de base de datos, ejecuta los `SET LOCAL` y entrega la sesión al endpoint.
- La API **nunca** recibe `empresa_id` del cliente: sale del token.
- Un endpoint que no fije el contexto **no ve datos** (RLS devuelve vacío). Esto es intencional: el error es visible en pruebas.

## 2. Registro de una empresa (alta)

**Flujo**

1. Formulario público: NIT, razón social, nombre comercial, nombre y correo del administrador, teléfono, nombre de la primera sede, aceptación de términos y política de datos.
2. Se envía un **correo de verificación** con enlace de un solo uso (24 h).
3. Al verificar, el administrador **crea su clave** (no hay clave de fábrica) y **configura 2FA** (TOTP o llave de acceso). Sin 2FA no entra.
4. El sistema crea en una sola transacción: empresa (estado `prueba`, `prueba_hasta` = hoy + días de prueba), sede, caja "Caja 1", roles plantilla, ubicaciones iniciales, lista de precios, categorías, impuestos plantilla y parámetros (F1-01 §6).
5. Se muestra el **asistente de primeros pasos**: datos de la empresa y logo → emparejar la primera terminal → crear usuarios → cargar productos (catálogo maestro o Excel) → cargar inventario inicial.

**Criterios de aceptación**
- No existe ningún usuario creado sin que su dueño haya definido la clave.
- Si cualquier paso de la creación falla, no queda nada creado (transacción única).
- El NIT no se repite entre empresas; el dígito de verificación se valida.

## 3. Acceso

| Tema | Regla |
|---|---|
| Claves | Argon2id; mínimo 10 caracteres; se rechazan claves comunes; nunca se envían por correo |
| Usuarios nuevos | El administrador los crea; el usuario recibe un enlace para **definir** su clave (`debe_cambiar_clave = true` hasta entonces) |
| Tokens | Acceso JWT de 10 minutos (claims: usuario, empresa, sesión, terminal verificada); refresh rotativo en cookie `httpOnly`, `Secure`, `SameSite=Strict`, 12 horas; reutilizar un refresh ya usado **cierra la sesión** (posible robo) |
| 2FA | **Obligatorio para administradores**; opcional para los demás (configurable por empresa). TOTP o llave de acceso (WebAuthn) |
| Bloqueo | 5 intentos fallidos → bloqueo 15 minutos; 10 → bloqueo hasta que un administrador lo libere |
| Recuperación | Por correo con enlace de un solo uso (30 min); nunca con PIN |
| Sesiones | Registro de IP y agente; marca **sospechosa** si: IP de país distinto, más de N sesiones simultáneas, o cambio brusco de ubicación; el administrador puede **cerrar sesiones** remotamente |

**Endpoints**

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/v1/auth/ingresar` | Correo + clave → reto 2FA o tokens |
| POST | `/api/v1/auth/2fa` | Verifica TOTP o llave de acceso |
| POST | `/api/v1/auth/refrescar` | Rota el refresh |
| POST | `/api/v1/auth/salir` | Cierra la sesión actual |
| POST | `/api/v1/auth/recuperar` | Envía enlace de recuperación |
| POST | `/api/v1/auth/definir-clave` | Con token de enlace |
| GET | `/api/v1/sesiones` | Sesiones activas (permiso `config.usuarios`) |
| POST | `/api/v1/sesiones/{id}/cerrar` | Cierre remoto |

## 4. Permisos y roles

### 4.1 Catálogo de permisos (fase 1 y los que necesitan las fases siguientes)

| Código | Tipo | Supervisable | Descripción |
|---|---|---|---|
| `tablero.ver` | módulo | | Ver el tablero |
| `caja.vender` | acción | | Vender en caja |
| `caja.anular_linea` | acción | ✓ | Quitar una línea ya agregada |
| `caja.anular_venta` | acción | ✓ | Anular una venta |
| `caja.descuento_manual` | acción | ✓ | Descuento manual (sobre el umbral) |
| `caja.cambiar_precio` | acción | ✓ | Cambiar precio en caja |
| `caja.abrir_cajon` | acción | ✓ | Abrir cajón sin venta |
| `caja.devolucion` | acción | ✓ | Devoluciones |
| `caja.editar_base` | acción | ✓ | Editar base del turno |
| `catalogo.ver` | módulo | | Ver productos |
| `catalogo.editar` | acción | | Crear y editar productos, presentaciones, códigos |
| `catalogo.precios` | acción | | Cambiar precios |
| `catalogo.importar` | acción | | Importaciones |
| `inventario.ver` | módulo | | Ver existencias, lotes, kardex |
| `inventario.ajustar` | acción | ✓ | Ajustes positivos y negativos |
| `inventario.merma` | acción | ✓ | Registrar mermas |
| `inventario.trasladar` | acción | | Traslados |
| `inventario.contar` | acción | | Conteos |
| `inventario.cerrar_conteo` | acción | ✓ | Cerrar conteo y aplicar diferencias |
| `inventario.carga_inicial` | acción | | Carga inicial de inventario |
| `ubicaciones.editar` | acción | | Crear y editar ubicaciones |
| `ver.costos` | visibilidad | | Ver costos y márgenes |
| `ver.utilidad` | visibilidad | | Ver utilidad en tablero y reportes |
| `ver.otras_sedes` | visibilidad | | Ver existencias de otras sedes |
| `ver.datos_sensibles` | visibilidad | | Ver fórmulas y datos de pacientes |
| `config.empresa` | acción | | Datos de la empresa, parámetros |
| `config.usuarios` | acción | | Usuarios, roles, sesiones |
| `config.terminales` | acción | | Emparejar y revocar terminales |
| `auditoria.ver` | módulo | | Ver auditoría |
| `reportes.ver` | módulo | | Ver reportes |
| `reportes.exportar` | acción | | Exportar |

### 4.2 Plantillas de roles

| Permiso | Administrador | Regente | Cajero | Bodega | Contador |
|---|:-:|:-:|:-:|:-:|:-:|
| tablero.ver | ✓ | ✓ | | | |
| caja.vender | ✓ | ✓ | ✓ | | |
| caja.anular_linea / anular_venta / devolucion | ✓ | ✓ | con supervisor | | |
| caja.descuento_manual / cambiar_precio / abrir_cajon / editar_base | ✓ | ✓ | con supervisor | | |
| catalogo.ver | ✓ | ✓ | ✓ | ✓ | ✓ |
| catalogo.editar / precios / importar | ✓ | ✓ | | editar | |
| inventario.ver | ✓ | ✓ | ✓ | ✓ | ✓ |
| inventario.ajustar / merma / cerrar_conteo | ✓ | ✓ | | con supervisor | |
| inventario.trasladar / contar / carga_inicial | ✓ | ✓ | | ✓ | |
| ubicaciones.editar | ✓ | ✓ | | ✓ | |
| ver.costos / ver.utilidad | ✓ | ✓ | | | ✓ |
| ver.otras_sedes | ✓ | ✓ | ✓ | ✓ | ✓ |
| ver.datos_sensibles | ✓ | ✓ | | | |
| config.* | ✓ | | | | |
| auditoria.ver | ✓ | | | | |
| reportes.ver / exportar | ✓ | ✓ | | | ✓ |

El contador se crea con `es_solo_lectura = true` (no cuenta en el cupo del plan).

### 4.3 Verificación en el backend

- Dependencia `requiere(permiso)` en cada endpoint. Resultado posible: **permitido**, **denegado** o **requiere supervisor**.
- Si el rol tiene el permiso en modo `con_supervisor`, el endpoint exige el encabezado `X-Autorizacion: <token>` emitido por el flujo de §5; si no viene, responde `403` con código `REQUIERE_SUPERVISOR` y el permiso, para que la interfaz abra la ventana.
- **Visibilidad:** los serializadores eliminan `costo`, `margen` y `utilidad` si el usuario no tiene `ver.costos` / `ver.utilidad` (no basta con ocultarlos en la interfaz).
- El menú y los botones se construyen con la lista de permisos efectivos que devuelve `GET /api/v1/yo`.

## 5. Autorización del supervisor

**Flujo**

1. El usuario intenta una acción protegida → la API responde `REQUIERE_SUPERVISOR`.
2. La interfaz abre la ventana **"Autorización del supervisor"**: acción, detalle, campo **motivo** (obligatorio), y la identificación del supervisor:
   - **Huella / llave de acceso** (WebAuthn del supervisor en ese dispositivo), o
   - **Correo y clave** del supervisor (+ TOTP si lo tiene activo).
3. `POST /api/v1/autorizaciones` con `{permiso, entidad, entidad_id, motivo, credencial}`.
4. La API verifica: el supervisor está activo, tiene el permiso en modo **directo**, pertenece a la sede, no es el mismo solicitante. Crea `autorizacion_supervisor` con un **token de un solo uso** (vence en 2 minutos) ligado al permiso y a la entidad.
5. La interfaz repite la acción con `X-Autorizacion`. La API marca la autorización como usada **en la misma transacción** de la acción y la referencia en la auditoría.

**Criterios de aceptación**
- Un token no sirve para otra acción, otra entidad, después de 2 minutos ni una segunda vez.
- La auditoría muestra quién pidió, quién autorizó, el motivo y qué se hizo.
- Cinco intentos fallidos de autorización en 10 minutos generan alerta al administrador.

## 6. Terminales

### 6.1 Emparejamiento con llave de acceso (PC)

1. Administrador: *Configuración → Terminales → Nueva terminal* (nombre, tipo, caja) → estado `pendiente`; se genera un **código de emparejamiento** de 8 caracteres (vence en 10 min, se guarda solo su hash).
2. En el PC: *Emparejar este equipo* → ingresa el código → `POST /api/v1/terminales/emparejar/iniciar` devuelve opciones de registro WebAuthn con `authenticatorAttachment: "platform"`, `residentKey: "discouraged"`, `userVerification: "preferred"`.
3. El navegador crea la credencial (Windows Hello) → `POST /api/v1/terminales/emparejar/completar` guarda `credencial_id`, `clave_publica`, `contador_firma` y deja la terminal `activa`.

### 6.2 Emparejamiento con token (tablet o equipo sin llave de plataforma confiable)

1. Mismo código de emparejamiento.
2. La API genera un **token de dispositivo** aleatorio de 256 bits, guarda su hash y lo entrega una vez; el navegador lo guarda en IndexedDB.
3. Advertencia en pantalla: este método es menos fuerte; si el dispositivo se pierde, revocar de inmediato.

### 6.3 Verificación de la terminal

- Al iniciar sesión en una terminal y al **abrir turno** (fase 2), la API emite un reto; la terminal lo firma (WebAuthn `get` con `allowCredentials` de esa terminal) o presenta su token.
- La sesión queda con `terminal_id` y `terminal_verificada_en`.
- **RN-PLA-02.** Las operaciones de caja (abrir turno, vender, cobrar) exigen sesión con terminal verificada en las últimas 12 horas.
- Revocar una terminal invalida sus sesiones al instante.

**Endpoints:** `GET/POST /api/v1/terminales`, `POST /api/v1/terminales/{id}/codigo`, `POST /api/v1/terminales/emparejar/iniciar`, `POST /api/v1/terminales/emparejar/completar`, `POST /api/v1/terminales/verificar`, `POST /api/v1/terminales/{id}/revocar`.

## 7. Auditoría

- Servicio `auditar(accion, entidad, entidad_id, antes, despues, motivo, autorizacion_id, sensible)` que inserta en `auditoria` **dentro de la misma transacción** de la acción (si la acción se revierte, la auditoría también).
- Nombres de acción con formato `modulo.entidad.verbo`: `catalogo.producto.crear`, `inventario.ajuste.crear`, `plataforma.terminal.revocar`, `plataforma.sesion.cerrar`.
- `antes` y `despues` guardan solo los campos cambiados.
- Consultas a datos sensibles generan un registro con `sensible = true`.
- Pantalla *Auditoría*: filtros por fecha, usuario, acción, entidad y sede; pestaña **Sesiones activas**.

**Acciones auditadas en la fase 1:** ingreso y salida, 2FA activado/desactivado, bloqueos, usuarios (crear, editar, inactivar, cambiar rol), roles y permisos, terminales (crear, emparejar, revocar), sesiones cerradas remotamente, autorizaciones del supervisor, parámetros, productos y presentaciones (crear, editar, inactivar), precios, códigos de barras, ubicaciones, ajustes, mermas, traslados, conteos, importaciones, exportaciones.

## 8. Parámetros

**Lectura:** `parametro(clave, fecha)` devuelve el valor vigente de la empresa o, si no hay, el global. Se cachea por empresa (invalida al cambiar).

| Clave | Valor por defecto | Nivel |
|---|---|---|
| `uvt` | `{"valor": 52374}` vigente 2026-01-01 | Global |
| `tope_pos_uvt` | `{"valor": 5}` | Global |
| `semaforo_vencimiento` | `{"rojo_dias": 30, "ambar_dias": 90}` | Empresa |
| `alerta_vencimiento_dias` | `{"valor": 90}` | Empresa |
| `descuento_manual_umbral_pct` | `{"valor": 10}` | Empresa |
| `precio_cantidades_mixtas` | `{"modo": "optimizar"}` (`optimizar` / `unidad`) | Empresa |
| `denominaciones` | `[100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50]` | Empresa |
| `ubicaciones_activas` | `{"valor": true}` | Empresa |
| `dias_prueba` | `{"valor": 30}` | Global |
| `2fa_obligatorio_roles` | `["administrador"]` | Empresa |

**RN-PLA-03.** Un parámetro no se modifica: se crea una **nueva vigencia** (historial completo).

## 9. Interfaz de la fase 1

Construir con el sistema de diseño ([07-sistema-de-diseno.md](../07-sistema-de-diseno.md)) y la estructura común de página ([08-navegacion.md](../08-navegacion.md)):

| Pantalla | Contenido |
|---|---|
| Ingreso | Logo, correo, clave, "¿Olvidaste tu clave?"; paso 2FA |
| Alta de empresa y primeros pasos | Formulario + asistente de 5 pasos con progreso |
| Configuración → Usuarios y roles | Tabla del boceto (Usuario · Rol · Sedes · Ve costos y utilidad · Último acceso · Estado) + panel de roles |
| Configuración → Terminales | Lista con estado y último uso; *Nueva terminal*, *Generar código*, *Revocar* |
| Configuración → Empresa | Datos fiscales, logo, parámetros principales |
| Ventana de autorización del supervisor | Componente reutilizable (se usará en caja e inventario) |
| Auditoría | Tabla con filtros + sesiones activas |

## 10. Pruebas clave

1. Aislamiento: un usuario de la empresa A nunca obtiene datos de B por ningún endpoint (prueba automática que recorre todos los endpoints de lectura).
2. Refresh reutilizado → sesión cerrada.
3. Cajero con permiso `con_supervisor` recibe `REQUIERE_SUPERVISOR`; con token válido la acción pasa; con token vencido, usado o de otra acción, falla.
4. El supervisor no puede autorizarse a sí mismo.
5. Terminal revocada → sus sesiones dejan de operar caja.
6. Un usuario sin `ver.costos` no recibe el campo `costo` en ninguna respuesta.
7. Cada acción de la lista §7 deja exactamente un registro de auditoría con usuario, terminal e IP.
