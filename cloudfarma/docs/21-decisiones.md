> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 21. Decisiones y pendientes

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
| ADR-012 | **Mismo stack y estructura que RestaurantERP** (decisión del dueño del producto, 2026-11-28): frontend Vue 3 en **JavaScript** (no TypeScript) con Pinia y sin librerías de interfaz; backend FastAPI con capas **Router → Class → Querys → Rules** y modelos SQLAlchemy + Alembic. Los endpoints son **POST `/modulo/accion`** con cuerpo JSON y header `accept: application/json`, y responden `{code, message, data}`; reemplazan las rutas REST `/api/v1/...` de los documentos de fase (misma función, otro estilo). Se conserva el modelo de datos de F1-01: UUID v7 generados por la aplicación, RLS con `app_empresa_id()`, triggers de inmutabilidad y nombres en español |
| ADR-013 | Roles de base de datos: `cf_app` (la API) sin `BYPASSRLS` y sin ser dueño; todas las tablas con `FORCE ROW LEVEL SECURITY`. El dueño de las tablas (`cf_migraciones`, en desarrollo `postgres`) necesita `BYPASSRLS` para sembrar los parámetros globales. `cf_app` no puede modificar `permiso` ni hacer `UPDATE`/`DELETE` en `auditoria` y `parametro` |
| ADR-014 | **Ingreso sin empresa conocida:** la función `ingreso_empresas(correo)` (`SECURITY DEFINER`) devuelve solo en qué empresas existe un correo activo; la clave se verifica después, ya dentro de cada empresa y con RLS. Si la misma clave sirve en varias droguerías, el usuario elige a cuál entra. La respuesta de error es igual exista o no el correo |
| ADR-015 | **Refresh en cookie** `cf_refresh` (`httpOnly`, `SameSite=Strict`, `Secure` en producción) con el formato `empresa.sesión.secreto`; en la base solo queda el SHA-256 del secreto. La interfaz y la API van en el **mismo origen** (en desarrollo, proxy `/api` de Vite). La renovación se serializa entre pestañas (`navigator.locks`) para no disparar la detección de refresh reutilizado |
| ADR-016 | **Se difieren hasta que un módulo los necesite:** Redis (la caché de parámetros va en memoria del proceso), almacenamiento S3/MinIO (las fotos se guardan en disco como en RestaurantERP, detrás de una función que se podrá cambiar), WebAuthn (bloque 2 de la fase 1, con TOTP primero) y el modo sin conexión (fase 2). Las peticiones no se registran en una tabla de log: la auditoría cubre las acciones |
| ADR-018 | **Bloque 2 de plataforma**, ajustes al esquema de F1-01: (a) tabla `enlace_acceso` para los enlaces de un solo uso de definir clave (24 h) y recuperarla (30 min), con RLS; (b) tabla global `registro_pendiente` para el alta de una empresa mientras se verifica el correo (la empresa se crea completa al completar el registro); (c) función `nit_registrado(nit)` `SECURITY DEFINER`; (d) columnas `usuario.cargo` (texto bajo el nombre en el boceto de Configuración) y `usuario.mfa_ultimo_paso` (un código TOTP ya usado no vuelve a servir). Los enlaces de correo llevan `empresa.registro.secreto`, igual que la cookie del refresh |
| ADR-019 | **Correo detrás de un conector** (ADR-009): con `SMTP_HOST` se envía por SMTP; sin él (desarrollo y pruebas) cada correo queda en `backend/correos_dev.jsonl` y, al crear un usuario, la interfaz muestra el enlace para compartirlo. El token de la terminal se guarda en `localStorage` del navegador (la especificación decía IndexedDB; mismo efecto para un valor). Las 5 autorizaciones fallidas en 10 minutos quedan como registro `plataforma.alerta.autorizaciones_fallidas` en la auditoría hasta que exista el módulo de alertas (doc 13). Revocar una terminal cierra también la sesión de quien la emparejó desde ese equipo |
| ADR-020 | **Bloque 3, catálogo**, ajustes: (a) tabla `secuencia` (consecutivos por empresa con bloqueo de fila) para los EAN-13 internos `29…`; (b) columnas `documento_producto.nombre_archivo` e `importacion.nombre_archivo`; (c) la FK `producto.ubicacion_defecto_id` → `ubicacion` llega con el inventario (bloque 4). Fotos, logos y documentos se guardan en disco con nombre aleatorio y se sirven en `/media` (sin URL firmada ni S3, ADR-016); las miniaturas de 96 y 320 px se generan al subir, no en un trabajador. El formulario exige INVIMA a los medicamentos (RN-PRO-05), pero la **importación** los deja entrar con advertencia y quedan en el filtro «Sin INVIMA», para no bloquear la carga de miles de productos. Quien tiene `catalogo.editar` sin `catalogo.precios` (Bodega) crea productos sin precio. La importación corre dentro de la petición (≈13 s por 1.000 filas): pasar a segundo plano con progreso queda pendiente. El catálogo maestro arranca vacío en producción (P-06 sigue pendiente); `seed --demo` agrega dos fichas de demostración sin verificar |
| ADR-021 | **Bloque 4, inventario**, ajustes: (a) columnas `ubicacion.descripcion` (texto bajo el nombre en el boceto) y `traslado.motivo`; (b) el lote único usa `NULLS NOT DISTINCT` para que `SIN-LOTE` sin vencimiento no se duplique; (c) las ubicaciones de **cuarentena y devoluciones reciben cualquier producto**, también refrigerados y controlados, porque ahí van los vencidos y averiados (RN-UBI-02 aplica a las vendibles); (d) la caja abierta se calcula siempre como `unidades mod F` (la consecuencia del invariante de F1-04 §5.1) y el algoritmo de §5.2–5.3 decide de qué lote y ubicación sale; las salidas de un mismo lote y ubicación en una operación se escriben en un solo movimiento; (e) el `lock_timeout` de 3 s responde «otra caja está moviendo este producto» sin reintentos automáticos (la interfaz reintenta con la misma Idempotency-Key); (f) Idempotency-Key se reserva con un INSERT dentro de la misma transacción de la acción; (g) la carga inicial y «mover entre ubicaciones de la sede» ya existen en la API; sus pantallas completas, los ajustes, mermas, traslados entre sedes, conteos y kardex son el bloque 5 |
| ADR-017 | Resuelve **P-05**: el código de dominio va en **español** (tablas, columnas, clases, rutas y mensajes), igual que RestaurantERP; los nombres técnicos del framework quedan en inglés |

### 21.2 Pendientes

| ID | Pendiente | Responsable |
|---|---|---|
| P-01 | Estrategia de costos de facturación electrónica (opción A/B, cupos por plan) | Dueño del producto |
| P-02 | Factura electrónica en todas las ventas vs. tiquete POS + factura | Dueño del producto + contador |
| P-03 | Verificación de toda la tabla de normativa (sección 17) | Dueño del producto + asesor farmacéutico/legal |
| P-04 | Precios definitivos de planes | Tras pilotos |
| ~~P-05~~ | ~~Idioma del código~~ → resuelto en ADR-017 | Equipo de desarrollo |
| P-06 | Fuente de datos para sembrar el catálogo maestro (datos públicos oficiales de medicamentos) | Desarrollo [POR VERIFICAR licencia y disponibilidad] |
| P-07 | Ubicación de Promociones en el menú (recomendado: grupo Vender) | Diseño |
| P-08 | Proveedor de impresión en la nube a soportar primero (Star o Epson) | Desarrollo, tras pruebas con equipos |
| P-09 | Plazos de retención de auditoría y documentos | Legal |
