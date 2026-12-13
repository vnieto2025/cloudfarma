// Formatos de datos en pantalla (docs/07-sistema-de-diseno.md §7.7). Hora de Colombia.
const ZONA = 'America/Bogota'

// $1.850.000 (pesos enteros, sin decimales)
export function formatMoney(valor) {
  const numero = Math.round(Number(valor) || 0)
  return `${numero < 0 ? '−' : ''}$${Math.abs(numero).toLocaleString('es-CO', { maximumFractionDigits: 0 })}`
}

// 28 % (con espacio)
export function formatPct(valor, decimales = 0) {
  return `${Number(valor || 0).toLocaleString('es-CO', { maximumFractionDigits: decimales })} %`
}

// 27 nov
export function fechaCorta(fecha) {
  return new Date(fecha).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', timeZone: ZONA }).replace('.', '')
}

// Viernes 27 de noviembre
export function fechaLarga(fecha = new Date()) {
  const texto = new Date(fecha).toLocaleDateString('es-CO', { weekday: 'long', day: 'numeric', month: 'long', timeZone: ZONA })
  return texto.charAt(0).toUpperCase() + texto.slice(1).replace(',', '')
}

export function formatFechaHora(fecha) {
  if (!fecha) return '—'
  return new Date(fecha).toLocaleString('es-CO', {
    day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: ZONA,
  }).replace('.', '')
}

export function saludo(fecha = new Date()) {
  const hora = Number(new Date(fecha).toLocaleString('en-US', { hour: 'numeric', hour12: false, timeZone: ZONA }))
  if (hora < 12) return 'Buenos días'
  if (hora < 19) return 'Buenas tardes'
  return 'Buenas noches'
}

// Clave única para operaciones que no se deben duplicar si se reintentan (idempotencia). crypto.randomUUID solo existe en
// contextos seguros (HTTPS o localhost): abriendo la app por la IP de la red (http://192.168.x.x) no está, y se arma
// el mismo UUID v4 con crypto.getRandomValues, que sí está en todos los navegadores
export function nuevaClave() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}
