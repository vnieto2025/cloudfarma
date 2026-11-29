# Fase 1: núcleo

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Índice: [docs/00-indice.md](../00-indice.md)

## Objetivo

Construir la base sobre la que se monta todo CloudFarma (y que se comparte con RestaurantERP): **plataforma multiempresa segura**, **catálogo con presentaciones** e **inventario por movimientos con lotes, ubicaciones, FEFO y cajas abiertas**.

Esta fase **no depende** de la normativa farmacéutica por verificar ni de la decisión de facturación electrónica, por eso puede empezar ya.

## Qué entra

| Bloque | Documento |
|---|---|
| Esquema de base de datos de la fase (plataforma, catálogo, inventario) con RLS | [F1-01-esquema-base-de-datos.md](F1-01-esquema-base-de-datos.md) |
| Registro de empresa, acceso, 2FA, roles y permisos, autorización del supervisor, terminales, sesiones, auditoría y parámetros | [F1-02-plataforma.md](F1-02-plataforma.md) |
| Productos, presentaciones, códigos de barras, catálogo maestro, equivalencias, fotos, importación | [F1-03-catalogo.md](F1-03-catalogo.md) |
| Movimientos, lotes, ubicaciones, FEFO, cajas abiertas, ajustes, mermas, traslados, conteos, kardex, concurrencia | [F1-04-inventario.md](F1-04-inventario.md) |
| Orden de trabajo, pruebas y criterios de salida | [F1-05-plan-de-trabajo.md](F1-05-plan-de-trabajo.md) |

## Qué NO entra (fases siguientes)

Caja y ventas, facturación electrónica, compras con proveedor, clientes y créditos, turnos y arqueos, módulos farmacéuticos (controlados, temperatura, SISMED), promociones, reportes completos. La fase 1 deja listas las **funciones de inventario** que esos módulos usarán (`asignar_salida`, `registrar_entrada`, `registrar_movimiento`).

## Criterio de salida

La fase termina cuando se puede: crear una empresa con su administrador; crear usuarios con roles; emparejar una terminal; crear productos con presentaciones y códigos (o traerlos del catálogo maestro); cargar el inventario inicial por lote y ubicación; hacer ajustes, mermas, traslados y conteos; consultar el kardex; y las pruebas de FEFO, cajas abiertas, concurrencia y aislamiento entre empresas pasan.

Cierre de la fase, evidencia del criterio de salida, revisión de seguridad y pruebas de carga: [F1-06-cierre-de-fase.md](F1-06-cierre-de-fase.md).
