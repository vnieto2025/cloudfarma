# F1-05 · Plan de trabajo de la fase 1

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Alcance: [README.md](README.md)

Orden recomendado en **6 bloques** de unas dos semanas cada uno (ajustar a la capacidad del equipo). Cada tarea termina cuando cumple la **definición de terminado** de CLAUDE.md.

## Bloque 1 · Base del proyecto

| # | Tarea | Resultado |
|---|---|---|
| 1.1 | Repositorio con `backend/` (FastAPI) y `frontend/` (Vue 3 + TS + Vite), linters, formateadores, CI con pruebas | El proyecto compila y prueba en cada cambio |
| 1.2 | Docker Compose para desarrollo: PostgreSQL 16, Redis, almacenamiento S3 local (MinIO) | Entorno reproducible |
| 1.3 | Alembic con roles `cf_migraciones` y `cf_app`; funciones base, plantilla RLS y triggers de inmutabilidad (F1-01 §2) | Migración inicial |
| 1.4 | Dependencia de sesión con `SET LOCAL app.empresa_id / app.usuario_id`; manejo de errores en español con código | Contexto de empresa en cada petición |
| 1.5 | Idempotencia (`Idempotency-Key` + tabla) como dependencia reutilizable | Escrituras seguras ante reintentos |
| 1.6 | Frontend: tokens del sistema de diseño como variables CSS, tipografías, componentes base (botón, chip, badge, tarjeta, tabla, KPI, banner, segmentado, `kbd`) y el **menú lateral** del boceto | Biblioteca de componentes |
| 1.7 | **Prueba automática de aislamiento** entre empresas que recorre todos los endpoints (crece con cada endpoint nuevo) | Red de seguridad permanente |

## Bloque 2 · Plataforma (F1-02)

| # | Tarea |
|---|---|
| 2.1 | Tablas de plataforma y datos iniciales por empresa (F1-01 §3 y §6) |
| 2.2 | Alta de empresa con verificación de correo, creación de clave y 2FA obligatorio del administrador |
| 2.3 | Ingreso, refresh rotativo, salida, bloqueo, recuperación |
| 2.4 | Usuarios (crear, editar, inactivar, sedes), roles con plantillas, permisos efectivos (`GET /yo`), dependencia `requiere(permiso)` y filtrado de visibilidad en serializadores |
| 2.5 | Autorización del supervisor (clave + TOTP y WebAuthn) y componente de ventana reutilizable |
| 2.6 | Terminales: alta, código de emparejamiento, emparejamiento WebAuthn y por token, verificación, revocación |
| 2.7 | Auditoría (servicio + pantalla) y sesiones activas con cierre remoto |
| 2.8 | Parámetros con vigencia y caché |
| 2.9 | Pantallas: ingreso, asistente de primeros pasos, Configuración (empresa, usuarios y roles, terminales), auditoría |

## Bloque 3 · Catálogo (F1-03)

| # | Tarea |
|---|---|
| 3.1 | Tablas de catálogo y catálogo maestro (con carga semilla curada mientras se decide P-06) |
| 3.2 | Productos con principios activos, presentaciones, códigos (validación EAN, internos, GS1) y precios con historial |
| 3.3 | Creación desde el catálogo maestro al escanear un código |
| 3.4 | Firma de equivalencia y equivalencias manuales |
| 3.5 | Fotos con URL firmada y miniaturas en segundo plano |
| 3.6 | Cambio masivo de precios con vista previa |
| 3.7 | Pantalla de Productos según el boceto (tabla, filtros de datos incompletos, ficha con pestañas) |

## Bloque 4 · Inventario base (F1-04 §1–4, §6–8)

| # | Tarea |
|---|---|
| 4.1 | Tablas de inventario y servicio único (`registrar_entrada`, `asignar_salida`, `registrar_salida`, `trasladar`) |
| 4.2 | FEFO con prioridad de ubicación y lote preferido |
| 4.3 | Bloqueo de filas, `lock_timeout`, reintentos y prueba de concurrencia |
| 4.4 | Costo promedio ponderado |
| 4.5 | Ubicaciones (árbol, condiciones, compatibilidad, etiqueta imprimible) y pantalla del boceto |
| 4.6 | Pantalla de Lotes y vencimientos (semáforo, filtros, mover a cuarentena) |

## Bloque 5 · Cajas abiertas y operaciones (F1-04 §5, §9)

| # | Tarea |
|---|---|
| 5.1 | Asignación por caja completa y por sueltas (cajas abiertas) con los ejemplos de §5.5 como pruebas |
| 5.2 | Prueba de propiedades del invariante (Hypothesis) |
| 5.3 | Carga inicial (pantalla e importación con "cajas + u") |
| 5.4 | Ajustes y mermas con motivos y supervisor |
| 5.5 | Traslados dentro de la sede y entre sedes |
| 5.6 | Conteos ciegos por ubicación con cierre y ajustes |
| 5.7 | Kardex con exportación |
| 5.8 | Proceso nocturno: verificación de consistencia movimientos ↔ existencia y alerta de lotes vencidos |

## Bloque 6 · Importación y cierre de fase

| # | Tarea |
|---|---|
| 6.1 | Asistente de importación (subir, relacionar columnas, vista previa, validación en segundo plano, archivo de errores, aplicar por lotes) para productos, precios e inventario inicial |
| 6.2 | Endpoint de sincronización del catálogo para la futura caché de la caja |
| 6.3 | Pruebas de carga: catálogo de 6.000 productos y 20.000 lotes; búsqueda por nombre < 200 ms en el servidor |
| 6.4 | Revisión de seguridad (OWASP básico, RLS, permisos, auditoría) |
| 6.5 | Demostración del criterio de salida con datos realistas de una droguería |

## Pruebas: resumen

| Tipo | Qué cubre | Herramienta |
|---|---|---|
| Unitarias | EAN-13, GS1, firma de equivalencia, FEFO, cajas abiertas, costo promedio | Pytest |
| Propiedades | Invariante de caja abierta, consistencia de existencias | Hypothesis |
| Integración | Endpoints con base real, RLS, permisos, supervisor, idempotencia | Pytest + PostgreSQL de prueba |
| Concurrencia | Salidas simultáneas | Pytest con hilos/procesos |
| Interfaz | Ingreso, asistente, productos, ajustes, traslados, conteos | Playwright |
| Aislamiento | Ningún endpoint filtra datos de otra empresa | Prueba que recorre la API |

## Criterio de salida de la fase 1

1. Una empresa nueva se registra, su administrador entra con 2FA y empareja una terminal.
2. Se crean usuarios con roles; un cajero recibe `REQUIERE_SUPERVISOR` donde corresponde y la autorización funciona.
3. Se crean productos (manuales y desde el catálogo maestro) con presentaciones, códigos internos impresos y fotos.
4. Se importa un catálogo de 1.000 productos con errores controlados y su reporte.
5. Se carga el inventario inicial por lote y ubicación en formato "cajas + u".
6. Ajustes, mermas, traslados (incluido entre sedes) y conteos funcionan y quedan en kardex y auditoría.
7. Todas las pruebas obligatorias de F1-01 §7, F1-02 §10, F1-03 §10 y F1-04 §12 pasan.
8. La interfaz de estas pantallas coincide con el sistema de diseño y los bocetos.

## Después de la fase 1

Antes de empezar la **fase 2 (caja)** deben estar listos: decisión de facturación electrónica (P-01, P-02), documentación técnica del proveedor elegido, flujos detallados de la caja con criterios de aceptación, contrato de API de ventas y bocetos de las ventanas de cobro, fórmula, cliente, supervisor y devolución.
