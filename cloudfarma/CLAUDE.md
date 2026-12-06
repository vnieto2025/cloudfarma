# CLAUDE.md — CloudFarma

CloudFarma es un **SaaS para droguerías en Colombia**: caja rápida, inventario farmacéutico por lote y ubicación, y cumplimiento (controlados, temperatura, SISMED, facturación electrónica). Comparte su **núcleo** con RestaurantERP.

Este archivo dice **cómo trabajar**. El **qué** está en `docs/`.

## Antes de cualquier tarea

1. Lee `docs/00-indice.md` y ubica los documentos de la tarea.
2. Lee **siempre** `docs/05-reglas-globales.md`. Esas reglas mandan sobre cualquier conveniencia técnica.
3. Si la tarea toca interfaz, lee `docs/07-sistema-de-diseno.md` y la pantalla correspondiente.
4. Si la tarea es de la fase 1, lee `docs/fase-1/` completo. Si es de la fase 2, lee `docs/fase-2/` completo.
5. Si la tarea toca una pantalla, **mira su imagen** en `docs/bocetos/` (el README dice cuál es) y constrúyela igual.
6. Si algo no está especificado o está marcado **[POR VERIFICAR]** o **[DECISIÓN PENDIENTE]**, **no lo inventes**: déjalo configurable o pregunta, y anótalo en la respuesta.

## Reglas que nunca se rompen (resumen de `docs/05-reglas-globales.md`)

- **Nada se borra.** Ventas, compras, movimientos, pagos y documentos confirmados no se editan ni se eliminan. Se corrigen con un documento nuevo que referencia al original. Los maestros se **inactivan**.
- **Inventario en unidades mínimas enteras.** Las presentaciones (caja, blíster, unidad) son conversiones con código y precio propios.
- **La existencia sale de los movimientos.** Todo cambio de existencia es un `movimiento_inventario`.
- **FEFO** por defecto; en ventas sueltas primero la **caja abierta**; lotes vencidos o en cuarentena no se venden; las devoluciones vuelven **al mismo lote y ubicación**.
- **Dinero en pesos enteros** (`bigint`), sin decimales. Formato `$1.850.000`.
- **Multiempresa con RLS:** toda tabla de negocio tiene `empresa_id` y política de seguridad por fila. Ninguna consulta cruza empresas.
- **Parámetros, no constantes:** UVT, topes, rangos, impuestos y ventanas de alerta viven en `parametro` con vigencia.
- **Auditoría** de toda acción sensible; **motivo obligatorio** en anulaciones, ajustes, mermas, descuentos y aperturas de cajón.
- **Datos sensibles** (fórmulas, pacientes, controlados): acceso por rol, cada consulta auditada.
- **No recomendar dosis** ni calcular equivalencias entre concentraciones distintas.
- Facturación, impresión y mensajería solo a través de **conectores**.

## Stack

- **Frontend:** Vue 3 + TypeScript + Vite + Pinia + Vue Router; PWA (Workbox + Dexie/IndexedDB); componentes propios con los tokens de `docs/07-sistema-de-diseno.md`.
- **Backend:** Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic.
- **Datos:** PostgreSQL 16 (RLS, `pg_trgm`), Redis (colas y caché), almacenamiento tipo S3.
- **Pruebas:** Pytest; Vitest + Playwright.

## Convenciones

- Interfaz, mensajes y documentación en **español de Colombia**.
- Código: **[DECISIÓN PENDIENTE P-05]** español sin tildes o inglés. Mientras se decide, usar los nombres de tablas y campos de `docs/fase-1/F1-01-esquema-base-de-datos.md` (español sin tildes, `snake_case`) y no mezclar.
- Identificadores `uuid` v7. Fechas en UTC; se muestran en `America/Bogota`.
- Escrituras críticas (ventas, pagos, compras, movimientos) con **clave de idempotencia**.
- API REST versionada en `/api/v1`, paginación por cursor, errores con código y mensaje en español.

## Definición de terminado

Una tarea está terminada cuando:

1. Cumple los **criterios de aceptación** de su documento.
2. Tiene **pruebas automáticas** (unitarias para reglas de negocio; de integración para endpoints; de interfaz para flujos de caja).
3. Respeta las reglas globales: ningún `DELETE` ni `UPDATE` de negocio en documentos confirmados, `empresa_id` y RLS en tablas nuevas, auditoría donde aplique.
4. Las migraciones de base de datos son reversibles o se documenta por qué no.
5. La interfaz coincide con el sistema de diseño (colores, tipografía, textos).
6. Si tomó una decisión técnica relevante, la registró en `docs/21-decisiones.md`.

## Lo que no se hace

- Credenciales de fábrica, PIN compartidos o claves en el código.
- Borrar registros con historia.
- Calcular la existencia en segundo plano o con retraso (el descuento es en la misma transacción).
- Llamar a un proveedor (DIAN, impresora, WhatsApp) directamente desde la lógica de negocio.
- Guardar dinero con decimales o en `float`.
- Rellenar normativa con suposiciones.

## Mapa rápido

| Necesito… | Leer |
|---|---|
| Entender el producto | `docs/01-vision.md`, `docs/03-alcance-por-fases.md` |
| Términos del dominio | `docs/04-glosario.md` |
| Reglas que mandan | `docs/05-reglas-globales.md` |
| Roles, permisos, terminales | `docs/06-usuarios-roles-terminales.md`, `docs/fase-1/F1-02-plataforma.md` |
| Colores, tipografía, componentes | `docs/07-sistema-de-diseno.md` |
| La caja | `docs/09-caja.md` |
| Un módulo | `docs/modulos/` |
| Tablas | `docs/14-modelo-de-datos.md`, `docs/fase-1/F1-01-esquema-base-de-datos.md` |
| Arquitectura | `docs/15-arquitectura.md` |
| Inventario (FEFO, cajas abiertas) | `docs/fase-1/F1-04-inventario.md` |
| Qué está pendiente | `docs/21-decisiones.md`, `docs/17-normativa.md` |
