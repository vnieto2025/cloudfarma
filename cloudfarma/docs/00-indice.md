# Índice de la documentación de CloudFarma

> Reglas de trabajo para desarrollar: [CLAUDE.md](../CLAUDE.md). Documento original completo: `CloudFarma-especificacion.md` (versión 1.0, 27 nov 2026), dividido aquí por tema.

## Producto

| Archivo | Contenido | Sección original |
|---|---|---|
| [00-como-usar.md](00-como-usar.md) | Convenciones y marcas ([MVP], [F2], [POR VERIFICAR]…) | 0 |
| [01-vision.md](01-vision.md) | Problema, propuesta, público, principios | 1 |
| [02-mercado-y-competencia.md](02-mercado-y-competencia.md) | Competidores, precios, diferenciadores, anti-patrones | 2 |
| [03-alcance-por-fases.md](03-alcance-por-fases.md) | Qué entra en MVP, F2 y F3 | 3 |
| [04-glosario.md](04-glosario.md) | Términos del dominio | 4 |
| [05-reglas-globales.md](05-reglas-globales.md) | **RG-01 a RG-18** | 5 |
| [06-usuarios-roles-terminales.md](06-usuarios-roles-terminales.md) | Roles, permisos, supervisor, terminales | 6 |

## Interfaz

| Archivo | Contenido | Sección original |
|---|---|---|
| [07-sistema-de-diseno.md](07-sistema-de-diseno.md) | Paleta, tipografía, componentes, formatos, adaptación | 7 |
| [08-navegacion.md](08-navegacion.md) | Menú lateral, estructura de página, rutas | 8 |
| [09-caja.md](09-caja.md) | **Pantalla de caja (venta)** completa | 9 |
| [10-tablero.md](10-tablero.md) | Inicio del administrador e inicio por rol | 10 |
| [modulos/](modulos/README.md) | Los 14 módulos (11.1 a 11.14) | 11 |
| [12-promociones.md](12-promociones.md) | Motor de precios y promociones | 12 |
| [13-alertas-y-auditoria.md](13-alertas-y-auditoria.md) | Alertas, notificaciones, auditoría | 13 |

## Técnica

| Archivo | Contenido | Sección original |
|---|---|---|
| [14-modelo-de-datos.md](14-modelo-de-datos.md) | Entidades y campos clave | 14 |
| [15-arquitectura.md](15-arquitectura.md) | Monolito modular, stack, RLS, sin conexión, conectores, API | 15 |
| [16-facturacion-electronica.md](16-facturacion-electronica.md) | Reglas DIAN, opciones, costos | 16 |
| [17-normativa.md](17-normativa.md) | Normativa conocida y por verificar | 17 |
| [19-requisitos-no-funcionales.md](19-requisitos-no-funcionales.md) | Metas de rendimiento, seguridad, compatibilidad | 19 |

## Negocio y gestión

| Archivo | Contenido | Sección original |
|---|---|---|
| [18-modelo-comercial.md](18-modelo-comercial.md) | Planes, funciones por plan, complementos | 18 |
| [20-roadmap.md](20-roadmap.md) | Fases 0 a 6 | 20 |
| [21-decisiones.md](21-decisiones.md) | ADR y pendientes | 21 |
| [22-fuentes.md](22-fuentes.md) | Fuentes revisadas | 22 |

## Fase 1: núcleo (detalle para construir)

| Archivo | Contenido |
|---|---|
| [fase-1/README.md](fase-1/README.md) | Alcance de la fase 1 y orden de trabajo |
| [fase-1/F1-01-esquema-base-de-datos.md](fase-1/F1-01-esquema-base-de-datos.md) | SQL de las tablas, restricciones, índices y políticas RLS |
| [fase-1/F1-02-plataforma.md](fase-1/F1-02-plataforma.md) | Registro de empresa, acceso, 2FA, roles y permisos, supervisor, terminales, sesiones, auditoría, parámetros |
| [fase-1/F1-03-catalogo.md](fase-1/F1-03-catalogo.md) | Productos, presentaciones, códigos, catálogo maestro, equivalencias, fotos, importación |
| [fase-1/F1-04-inventario.md](fase-1/F1-04-inventario.md) | Movimientos, lotes, ubicaciones, FEFO, cajas abiertas, ajustes, traslados, conteos, concurrencia |
| [fase-1/F1-05-plan-de-trabajo.md](fase-1/F1-05-plan-de-trabajo.md) | Tareas en orden, pruebas, criterios de salida |
| [bocetos/README.md](bocetos/README.md) | **Imágenes de todas las pantallas aprobadas** (caja, tablet, ventanas, inicio, menú y 14 módulos) con el documento de cada una |
| [fase-2/README.md](fase-2/README.md) | Alcance de la fase 2 y estado de sus documentos |
| [fase-2/F2-01-flujos-caja.md](fase-2/F2-01-flujos-caja.md) | Flujos de la caja paso a paso, validaciones y pruebas E2E (bocetos 05 a 08 en bocetos/) |
| [fase-2/F2-00-facturacion.md](fase-2/F2-00-facturacion.md) | 3 modos de operación, conector de proveedores, contingencia, devoluciones, numeraciones, cambio de modo |
| [fase-2/F2-02-plan-de-trabajo.md](fase-2/F2-02-plan-de-trabajo.md) | Plan por bloques de la fase 2 |
| [fase-2/F2-03-cierre-de-fase.md](fase-2/F2-03-cierre-de-fase.md) | Cierre de la fase 2: evidencia, seguridad, rendimiento y pendientes |
| [fase-3/README.md](fase-3/README.md) | Alcance de la fase 3 (operación) |
| [fase-3/F3-01-plan-de-trabajo.md](fase-3/F3-01-plan-de-trabajo.md) | Plan por bloques de la fase 3: compras, XML, clientes y créditos, cartera, gastos, promociones, tablero |
| [fase-3/F3-02-cierre-de-fase.md](fase-3/F3-02-cierre-de-fase.md) | Cierre de la fase 3: evidencia, seguridad, carga y pendientes |
| [fase-4/README.md](fase-4/README.md) | Alcance de la fase 4 (farmacia y piloto) |
| [fase-4/F4-01-plan-de-trabajo.md](fase-4/F4-01-plan-de-trabajo.md) | Plan por bloques de la fase 4: controlados, temperatura, SISMED, reportes, tablet, producción y piloto |
| [fase-4/F4-02-despliegue-y-respaldos.md](fase-4/F4-02-despliegue-y-respaldos.md) | Hosting, instalación, respaldos y consola de soporte |
| [fase-4/F4-03-revision-de-seguridad.md](fase-4/F4-03-revision-de-seguridad.md) | Revisión de seguridad antes del piloto |
| [fase-4/F4-04-plan-del-piloto.md](fase-4/F4-04-plan-del-piloto.md) | Plan del piloto: requisitos, medición y decisión |
| [fase-4/F4-05-cierre-de-fase.md](fase-4/F4-05-cierre-de-fase.md) | Cierre de la fase 4 |
| [guias/README.md](guias/README.md) | Guías de usuario por rol |

## Nota sobre referencias

Los documentos citan las secciones del documento original ("ver 15.6", "sección 9"). Usa la columna **Sección original** de este índice para ubicarlas.
