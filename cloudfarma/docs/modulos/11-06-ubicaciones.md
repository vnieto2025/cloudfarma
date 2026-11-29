> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.6 Ubicaciones [MVP]

**Propósito:** organizar físicamente el inventario y encontrarlo rápido.

**Pantalla**
- Encabezado: *Ubicaciones* · [Imprimir etiquetas] [+ Nueva ubicación].
- Tabla jerárquica: Ubicación (Exhibición → Vitrina A · nivel 1, nivel 2…; Bodega → estantes; Nevera 1; Gabinete con llave; Cuarentena) · Código (CEN-EXH-A-02) · Condición (ambiente / refrigerado 2–8 °C / control especial / no vendible) · Productos · Último conteo.
- Panel de la ubicación seleccionada: contenido (producto, lote, cantidad) · conteo cíclico (último, resultado, próximo) · **etiqueta del estante** (código de barras + código legible + nombre) · [Contar ahora] [Imprimir etiqueta].

**Reglas**
- **RN-UBI-01.** Árbol configurable por sede: sede → zona → mueble → nivel/posición.
- **RN-UBI-02.** Cada ubicación tiene **condición**; el sistema impide ubicar un refrigerado fuera de una ubicación refrigerada o vender desde cuarentena.
- **RN-UBI-03.** Ubicaciones **opcionales**: una droguería pequeña puede trabajar con una ubicación única por defecto.
- **RN-UBI-04.** Flujos por escaneo: recepción y ubicación (escanear estante + producto), traslados internos (bodega → exhibición), conteos cíclicos por ubicación, retiro de vencidos.
