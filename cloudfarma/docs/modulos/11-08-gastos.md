> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.8 Gastos [MVP]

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
