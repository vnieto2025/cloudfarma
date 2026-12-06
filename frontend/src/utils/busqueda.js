// Búsqueda local del catálogo de la caja (09-caja §9.7, F2-01 §2.2): sin ir al servidor en cada tecla.
// Con 6.000 productos un recorrido lineal tarda pocos milisegundos; no hace falta librería.

export function normalizar(texto) {
  return (texto || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
}

// Índice: código de barras → presentación exacta, y texto de búsqueda por producto
export function crearIndice(productos) {
  const porCodigo = new Map()
  const entradas = []
  for (const producto of productos) {
    const codigos = []
    for (const presentacion of producto.presentaciones) {
      for (const codigo of presentacion.codigos) {
        porCodigo.set(codigo, { producto, presentacion })
        codigos.push(codigo)
      }
    }
    entradas.push({
      producto,
      nombre: normalizar(producto.nombre),
      texto: normalizar([producto.nombre, ...producto.principios, producto.laboratorio, producto.categoria, producto.forma, ...codigos].join(' ')),
    })
  }
  return { porCodigo, entradas }
}

// Todas las palabras de la consulta deben estar al comienzo de alguna palabra del producto (o dentro de un código)
export function buscar(indice, consulta, limite = 300) {
  const palabras = normalizar(consulta).split(/\s+/).filter(Boolean)
  if (!palabras.length) return []
  const frase = palabras.join(' ')
  const resultado = []
  for (const e of indice.entradas) {
    if (!palabras.every((p) => e.texto.startsWith(p) || e.texto.includes(` ${p}`) || (/^\d{4,}$/.test(p) && e.texto.includes(p)))) continue
    const puntaje = e.nombre.startsWith(frase) ? 0 : e.nombre.includes(frase) ? 1 : 2
    resultado.push([puntaje, e.producto])
  }
  resultado.sort((a, b) => a[0] - b[0] || a[1].nombre.localeCompare(b[1].nombre, 'es'))
  return resultado.slice(0, limite).map((r) => r[1])
}

/*
  Prefijos de cantidad (09-caja §9.3): "5u" 5 unidades sueltas · "2b" 2 blísteres · "1c" 1 caja · "6*" 6 de la presentación
  escaneada. Van antes del código o del texto: "5u acet", "2b7709…", "6*7709…". Devuelve { cantidad, tipo, resto }.
*/
export function leerPrefijo(texto) {
  const m = /^\s*(\d{1,3})\s*([ubcUBC*])(?=\s|\d|$)\s*(.*)$/.exec(texto || '')
  if (!m || Number(m[1]) <= 0) return { cantidad: null, tipo: null, resto: (texto || '').trim() }
  return { cantidad: Number(m[1]), tipo: m[2] === '*' ? '*' : m[2].toLowerCase(), resto: m[3].trim() }
}

// Presentación que corresponde a cada prefijo; null si el producto no la tiene
export function presentacionDePrefijo(producto, tipo) {
  const lista = [...producto.presentaciones].sort((a, b) => a.factor - b.factor)
  if (tipo === 'u') return lista[0]
  if (tipo === 'c') return lista.find((p) => p.id === producto.presentacion_cerrada_id) || (lista.length > 1 ? lista.at(-1) : null)
  if (tipo === 'b') {
    const porNombre = lista.find((p) => normalizar(p.nombre).startsWith('blister'))
    if (porNombre) return porNombre
    const medias = lista.filter((p, i) => i > 0 && i < lista.length - 1)
    return medias[0] || null
  }
  return null
}

// Presentación por defecto al agregar sin prefijo (F2-01 §2.2.4): la caja cerrada o, si no hay, la mayor de venta
export function presentacionPorDefecto(producto) {
  return producto.presentaciones.find((p) => p.id === producto.presentacion_cerrada_id)
    || [...producto.presentaciones].sort((a, b) => b.factor - a.factor)[0]
}
