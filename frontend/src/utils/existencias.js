// Lote sugerido y existencia que queda, calculados en la caja con el catálogo de la sede (F2-01 §2.3).
// Es la misma regla de asignar_salida (backend/Utils/inventario.py) en modo simulación: la asignación definitiva y con
// bloqueo la hace el servidor al finalizar, y si otra caja vendió el lote, reasigna.
//   - Cajas completas solo de cajas cerradas (RN-INV-07).
//   - Sueltas: primero lo de cajas ya abiertas (FEFO); después se abre la caja del lote que vence primero (RN-INV-05/06).
//   - Invariante del inventario: unidades en caja abierta = unidades mod factor de la caja.

export function formatoExistencia(unidades, factor) {
  if (!unidades) return 'Agotado'
  if (!factor || factor <= 1) return `${unidades} u`
  const cajas = Math.floor(unidades / factor)
  const sueltas = unidades % factor
  const partes = []
  if (cajas) partes.push(`${cajas} caja${cajas !== 1 ? 's' : ''}`)
  if (sueltas) partes.push(`${sueltas} u`)
  return partes.join(' + ')
}

// Factor para mostrar "cajas + u": la caja cerrada o, si no es fraccionable, la mayor presentación de venta
export function factorMostrar(producto) {
  return producto.factor_caja || Math.max(1, ...producto.presentaciones.map((p) => p.factor))
}

export function totalVendible(producto) {
  return producto.existencias.reduce((s, e) => s + e.unidades, 0)
}

// Copia de trabajo de las existencias de un producto (cada línea del carrito descuenta de ella, en orden)
function copia(producto) {
  return producto.existencias.map((e) => ({ ...e }))
}

function asignar(producto, filas, unidades, porCaja, lotePreferido) {
  const f = producto.factor_caja
  const candidatos = filas.filter((c) => c.unidades > 0)
    .map((c, i) => [c, i])
    .sort((a, b) => (a[0].lote_id !== lotePreferido) - (b[0].lote_id !== lotePreferido) || a[1] - b[1])
    .map(([c]) => c)
  const tomado = new Map()
  const tomar = (c, cantidad) => {
    if (cantidad <= 0) return
    tomado.set(c, (tomado.get(c) || 0) + cantidad)
  }
  let pendiente
  if (f && porCaja && unidades % f === 0) {
    let cajas = unidades / f
    for (const c of candidatos) {
      const usar = Math.min(Math.floor((c.unidades - c.caja_abierta) / f), cajas)
      tomar(c, usar * f)
      cajas -= usar
      if (!cajas) break
    }
    pendiente = cajas * f
  } else if (f) {
    pendiente = unidades
    for (const c of candidatos) {
      const usar = Math.min(c.caja_abierta, pendiente)
      tomar(c, usar)
      pendiente -= usar
      if (!pendiente) break
    }
    for (const c of candidatos) {
      if (!pendiente) break
      const usar = Math.min(Math.floor((c.unidades - c.caja_abierta) / f) * f, pendiente)
      tomar(c, usar)
      pendiente -= usar
    }
  } else {
    pendiente = unidades
    for (const c of candidatos) {
      const usar = Math.min(c.unidades, pendiente)
      tomar(c, usar)
      pendiente -= usar
      if (!pendiente) break
    }
  }
  const asignaciones = [...tomado.entries()].map(([c, u]) => ({ ...c, tomar: u }))
  // Se descuenta de la copia: la línea siguiente del mismo producto ve lo que queda
  for (const [c, u] of tomado.entries()) {
    c.unidades -= u
    c.caja_abierta = f ? c.unidades % f : 0
  }
  return { asignaciones, faltan: pendiente }
}

/*
  Simula todo el carrito en orden. lineas: [{ producto, presentacion, cantidad, lote_id }].
  Devuelve por línea { asignaciones, faltan, quedan (unidades del producto tras la venta), disponible (antes de la línea) }
*/
export function simularCarrito(lineas) {
  const trabajo = new Map()
  return lineas.map((l) => {
    const p = l.producto
    if (p.tipo === 'servicio') return { asignaciones: [], faltan: 0, quedan: null, disponible: null }
    if (!trabajo.has(p.id)) trabajo.set(p.id, copia(p))
    const filas = trabajo.get(p.id)
    const disponible = filas.reduce((s, c) => s + c.unidades, 0)
    const unidades = l.cantidad * l.presentacion.factor
    const r = asignar(p, filas, unidades, p.presentacion_cerrada_id === l.presentacion.id, l.lote_id)
    return { ...r, disponible, quedan: filas.reduce((s, c) => s + c.unidades, 0) }
  })
}

// Cuántas unidades de la presentación se pueden vender con lo que hay (para avisar "Solo hay N")
export function maximoVendible(producto, presentacion, yaUsadas = 0) {
  const total = totalVendible(producto) - yaUsadas
  return Math.max(0, Math.floor(total / presentacion.factor))
}

export function mesAnio(fecha) {
  if (!fecha) return 'sin vencimiento'
  const [a, m] = String(fecha).split('-')
  return `${m}/${a}`
}
