> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.5 Lotes y vencimientos [MVP]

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
