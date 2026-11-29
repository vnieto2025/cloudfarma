> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 10. Pantalla de Inicio (tablero)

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
