> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 15. Arquitectura técnica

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
