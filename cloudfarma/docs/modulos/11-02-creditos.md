> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.2 Créditos [MVP]

**Propósito:** ventas a crédito a clientes, planes de pago, abonos y recordatorios.

**Pantalla**
- Encabezado: *Créditos a clientes* · [Exportar] [Registrar abono].
- Filtros: Todos · Al día · Vencen esta semana · En mora · Pagados.
- Indicadores: cartera total · en mora · vence esta semana · recaudado este mes.
- Tabla: Cliente · Venta (número y fecha) · Plan · Pagado (de total) · Saldo · Próxima cuota · Estado.
- Panel: plan de cuotas con estado · abonos (fecha, medio, quién registró) · condiciones (interés, fecha límite en la factura) · [Recordatorio por WhatsApp] [Registrar abono].

**Reglas**
- **RN-CRE-01.** Un crédito nace de una venta; su saldo es la venta menos los abonos.
- **RN-CRE-02.** Planes: cuotas (número y periodicidad) o abonos libres; interés opcional.
- **RN-CRE-03.** Un abono nunca se borra; se anula con motivo.
- **RN-CRE-04.** Cupo de crédito por cliente (configurable); superar el cupo requiere supervisor.
