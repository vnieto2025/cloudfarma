> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.7 Turnos y arqueos [MVP]

**Propósito:** controlar el dinero de cada turno.

**Pantalla**
- Encabezado: *Turnos y arqueos* · [Exportar] [Cerrar mi turno].
- Indicadores: cajas abiertas (y quién) · efectivo esperado ahora · descuadre del mes (cierres con diferencia) · alerta de descuadres repetidos.
- Tabla de cierres: Fecha · turno · Caja · Cajero · Base · Ventas · Efectivo esperado · Contado · Diferencia (badge).
- Panel del cierre: **cuadre por método de pago** (efectivo, Nequi, tarjeta…) · **contador de billetes** ($100.000 × 2, $50.000 × 4…) · nota del arqueo ciego y del cajero · [Imprimir] [Ver ventas del turno].

**Reglas**
- **RN-TUR-01.** Apertura con **base inicial**; sin turno abierto no se factura.
- **RN-TUR-02.** Durante el turno: total en caja en tiempo real, desglose por método, "debe tener" en efectivo, ingresos y retiros.
- **RN-TUR-03.** Cierre con arqueo **por método de pago**; el sistema calcula sobrante o faltante.
- **RN-TUR-04.** **Arqueo ciego** configurable por método.
- **RN-TUR-05.** Denominaciones de billetes y monedas configurables.
- **RN-TUR-06.** Un cierre no se edita; se anula solo por el administrador con motivo.
