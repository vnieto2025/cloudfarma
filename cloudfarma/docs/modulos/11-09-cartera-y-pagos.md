> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.9 Cartera y pagos [MVP básico]

**Propósito:** cuentas por pagar a proveedores, por cobrar a clientes y bancos.

**Pantalla**
- Pestañas: **Por pagar a proveedores** · Por cobrar a clientes · Bancos.
- Indicadores: por pagar · vencido · próximos 7 días · saldo en bancos.
- Tabla por pagar: Proveedor · Factura · Recibida · Vence · Total · Saldo · Estado (en mora, vence en X días, abono parcial, pendiente, pagada).
- Panel de pago: factura, saldo, días en mora · pago (desde qué cuenta, valor, soporte) · saldos de bancos · [Abono parcial] [Registrar pago].

**Reglas**
- **RN-CAR-01.** Las compras a crédito generan cuentas por pagar automáticamente.
- **RN-CAR-02.** Pagos parciales permitidos; cada pago con soporte y cuenta de origen.
- **RN-CAR-03.** Conciliación bancaria [F2].
