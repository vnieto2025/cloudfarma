> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.1 Clientes [MVP]

**Propósito:** registrar clientes, sus autorizaciones de datos, crédito y fidelización.

**Pantalla**
- Encabezado: *Clientes* · "1.284 clientes registrados · 642 con autorización de datos" · [Importar] [+ Nuevo cliente].
- Filtros: buscador (nombre, cédula o teléfono) · Todos · Con crédito · Convenio empresas · Autorizaron promociones · Datos incompletos.
- Indicadores: clientes activos del mes · con crédito vigente · saldo en monederos · % que autorizó promociones.
- Tabla: Cliente · Documento (enmascarado) · Teléfono (enmascarado) · Tipo / lista de precios · Última compra · Crédito (badge: al día / vence hoy / en mora) · Datos (badge: comprobante y promos / solo comprobante / sin autorización).
- Panel del cliente: datos · **autorizaciones con fecha** (comprobante por WhatsApp, promociones) · fidelización (monedero, compras del año) · últimas compras · aviso de historial de fórmulas restringido · [Editar] [Nueva venta].

**Reglas**
- **RN-CLI-01.** "Consumidor final" es un cliente genérico del sistema, no editable.
- **RN-CLI-02.** Las autorizaciones se guardan como registros con fecha, canal, terminal y usuario; retirar una autorización no borra la anterior, crea una nueva.
- **RN-CLI-03.** El historial de fórmulas solo lo ven regente y administrador; cada consulta se audita.
- **RN-CLI-04.** Tipos de cliente (público general, adulto mayor, convenio empresa, mayorista) determinan la lista de precios por defecto.
