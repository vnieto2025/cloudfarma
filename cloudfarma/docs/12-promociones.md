> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 12. Motor de precios y promociones

### 12.1 Concepto

No es un conjunto de pantallas separadas, sino **un motor de reglas**. Cada regla tiene la misma estructura:

| Parte | Opciones |
|---|---|
| **A qué productos** | Producto, presentación, laboratorio, marca, categoría, principio activo, población objetivo (pediátrico/adulto/geriátrico), **lotes que vencen en menos de X días** |
| **A quién** | Todos, tipo de cliente, lista de precios, clientes con cupón |
| **Cuándo** | Rango de fechas, días de la semana, franja horaria, recurrencia |
| **Dónde** | Todas las sedes o algunas |
| **Qué hace** | % de descuento, valor fijo de descuento, precio especial, 2x1 / lleva N paga M, segunda unidad al X % |
| **Límites** | Usos totales, usos por cliente, unidades de la promoción, presupuesto |
| **Combinación** | Acumulable o no; prioridad |

### 12.2 Interfaz

- **Plantillas** para crear rápido: *Liquidar próximos a vencer* · *Descuento por laboratorio* · *Promo de temporada* · *Día o franja horaria* · *Cupón*. Cada una abre un formulario corto; modo **Avanzado** para combinaciones.
- Lista de promociones con estado (activa, programada, terminada), vigencia, alcance y resultados.
- **Simulador** [F2]: "¿cómo queda?" muestra el precio final de productos de ejemplo antes de activar.

### 12.3 Reglas del motor

- **RN-PRM-01.** Si aplican varias reglas, **gana la mejor para el cliente y no se acumulan**, salvo las marcadas como acumulables.
- **RN-PRM-02.** **Piso de precio:** ninguna regla baja del costo ni de un margen mínimo configurable sin autorización, **excepto la liquidación por vencimiento** configurada a propósito.
- **RN-PRM-03.** **Exclusiones por defecto:** medicamentos controlados.
- **RN-PRM-04.** **Trazabilidad:** cada línea de venta guarda qué regla se aplicó; el descuento aparece correctamente en el documento electrónico.
- **RN-PRM-05.** La liquidación por vencimiento aplica **por lote** y es escalonada (ej.: 90 días −10 %, 60 días −20 %, 30 días −30 %).
- **RN-PRM-06.** Advertencia (no bloqueo) al vender con descuento un lote que vence antes de un tratamiento típico de uso crónico.
- **RN-PRM-07.** Cupones de un solo uso requieren conexión (evitar uso doble en cajas sin internet).
- **RN-PRM-08.** [POR VERIFICAR] Publicidad de medicamentos: el sistema permite promociones en todo el catálogo, pero **solo permite anunciar** (comunicaciones, carteleras, WhatsApp) las de productos de venta libre si la norma lo exige.
- **RN-PRM-09.** [POR VERIFICAR] Precios regulados: el precio base nunca supera el máximo regulado.

### 12.4 Fidelización [F2]

- **Monedero electrónico:** porcentaje de cada compra que el cliente acumula como saldo para compras futuras.
- **Puntos** como alternativa configurable.
- Requiere cliente identificado y autorización de datos.

### 12.5 Fases

- [MVP] Listas por tipo de cliente; descuentos % por producto, laboratorio, categoría o población; vigencia por fechas, días y horas; liquidación automática; piso de precio; trazabilidad.
- [F2] Cupones, 2x1 y combos, topes, simulador, efectividad, monedero.
