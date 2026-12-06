// Detalles de presentación de un producto en la caja (09-caja §9.3 y §9.4): iniciales, colores, existencia y lotes
import { formatoExistencia, factorMostrar, totalVendible, mesAnio } from '@/utils/existencias'
import { presentacionPorDefecto } from '@/utils/busqueda'

const COLORES = {
  etico: ['var(--azul-fondo)', 'var(--azul)'],
  popular: ['var(--verde-fondo)', 'var(--verde)'],
  cuidado_personal: ['var(--morado-fondo)', 'var(--morado)'],
  bebe: ['var(--celeste-fondo)', 'var(--celeste)'],
  dispositivo: ['var(--neutro-fondo)', 'var(--neutro)'],
  servicio: ['var(--ambar-fondo)', 'var(--ambar)'],
}

export const GRUPOS = [
  { id: 'rapidos', nombre: '★ Rápidos' },
  { id: 'vendidos', nombre: 'Más vendidos' },
  { id: 'etico', nombre: 'Éticos' },
  { id: 'popular', nombre: 'Populares' },
  { id: 'cuidado_personal', nombre: 'Cuidado personal' },
  { id: 'bebe', nombre: 'Bebé' },
  { id: 'dispositivo', nombre: 'Dispositivos' },
  { id: 'servicio', nombre: 'Servicios' },
]

export function filtrarGrupo(productos, grupo) {
  if (!grupo) return productos
  if (grupo === 'rapidos') return productos.filter((p) => p.rapido)
  if (grupo === 'vendidos') return productos.filter((p) => p.vendidos_hoy > 0).sort((a, b) => b.vendidos_hoy - a.vendidos_hoy)
  if (grupo === 'servicio') return productos.filter((p) => p.tipo === 'servicio' || p.grupo === 'servicio')
  return productos.filter((p) => p.grupo === grupo)
}

export function iniciales(nombre) {
  const limpio = (nombre || '?').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Za-z0-9 ]/g, '')
  return limpio.slice(0, 2).toUpperCase()
}

export function colorGrupo(producto) {
  const [fondo, texto] = COLORES[producto.grupo] || COLORES.dispositivo
  return { background: fondo, color: texto }
}

export function principal(producto) {
  return presentacionPorDefecto(producto)
}

export function existenciaTexto(producto) {
  if (producto.tipo === 'servicio') return 'No aplica'
  const total = totalVendible(producto)
  const texto = formatoExistencia(total, factorMostrar(producto))
  if (total && producto.minimo_u != null && total < producto.minimo_u) return `${texto} · bajo mínimo`
  return texto
}

export function agotado(producto) {
  return producto.tipo !== 'servicio' && totalVendible(producto) <= 0
}

// "2 lotes" con el color del lote que sale primero; "Sin lotes"; "No aplica" (servicios)
export function lotesInsignia(producto) {
  if (producto.tipo === 'servicio' || !producto.maneja_lote) return { texto: 'No aplica', clase: 'neutro' }
  const lotes = [...new Set(producto.existencias.map((e) => e.lote_id))]
  if (!lotes.length) return { texto: 'Sin lotes', clase: 'neutro' }
  const estado = producto.existencias[0].estado
  return { texto: `${lotes.length} lote${lotes.length !== 1 ? 's' : ''}`, clase: { verde: 'verde', ambar: 'ambar', rojo: 'rojo' }[estado] || 'neutro' }
}

// Lotes agrupados (un lote puede estar en varias ubicaciones), en el orden en que salen
export function lotesDe(producto) {
  const mapa = new Map()
  for (const e of producto.existencias) {
    const x = mapa.get(e.lote_id) || { lote_id: e.lote_id, lote: e.lote, vence_en: e.vence_en, estado: e.estado, unidades: 0, ubicaciones: [] }
    x.unidades += e.unidades
    x.ubicaciones.push(e.ubicacion)
    mapa.set(e.lote_id, x)
  }
  const f = factorMostrar(producto)
  return [...mapa.values()].map((x) => ({ ...x, cantidad: formatoExistencia(x.unidades, f), vence: mesAnio(x.vence_en) }))
}

export function insignias(producto) {
  const r = []
  if (producto.tipo_venta === 'formula') r.push({ texto: 'Rx', clase: 'azul' })
  if (producto.tipo_venta === 'controlado') r.push({ texto: 'Rx', clase: 'azul' }, { texto: 'Controlado', clase: 'morado' })
  if (producto.refrigerado) r.push({ texto: 'Refrigerado', clase: 'celeste' })
  return r
}

export { mesAnio }
