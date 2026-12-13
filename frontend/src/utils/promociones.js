// Motor de promociones: copia exacta de backend/Utils/promociones.py (F3-01 bloque 6). La caja calcula con esta función y el
// servidor con la de Python; las pruebas (backend/tests/test_promociones.py) comparan ambas con casos generados (Hypothesis).
// RN-PRM-01: gana la mejor para el cliente entre las no acumulables; las acumulables se suman encima. Nunca más que el bruto.
// RN-PRM-03: los controlados no reciben promociones salvo que la promoción lo diga.
import { redondear } from './precios.js'

export function vigente(p, sedeId, momento) {
  if (p.sedes?.length && !p.sedes.map(String).includes(String(sedeId))) return false
  if (p.desde && momento.fecha < p.desde) return false
  if (p.hasta && momento.fecha > p.hasta) return false
  if (p.dias?.length && !p.dias.includes(momento.dia)) return false
  if (p.hora_desde && momento.hora < p.hora_desde) return false
  if (p.hora_hasta && momento.hora >= p.hora_hasta) return false
  return true
}

export function alcanza(p, linea) {
  if (linea.controlado && !p.incluye_controlados) return false
  for (const [campo, clave] of [['productos', 'producto_id'], ['laboratorios', 'laboratorio_id'], ['categorias', 'categoria_id'], ['poblaciones', 'poblacion']]) {
    const valores = p[campo] || []
    if (valores.length && !valores.map(String).includes(String(linea[clave] ?? 'None'))) return false
  }
  return true
}

// El escalón más estrecho que cumple: con 12 días y escalones 90/60/30 aplica el de 30
export function porcentajeLiquidacion(escalones, dias) {
  if (dias === null || dias === undefined || dias < 0) return 0
  const cumplen = (escalones || []).filter((e) => dias <= Number(e.dias))
  if (!cumplen.length) return 0
  let menor = cumplen[0]
  for (const e of cumplen) if (Number(e.dias) < Number(menor.dias)) menor = e
  return Math.trunc(Number(menor.porcentaje))
}

export function descuentoDe(p, linea) {
  const bruto = linea.bruto
  if (p.tipo === 'descuento') return Math.min(bruto, redondear((bruto * Math.trunc(Number(p.porcentaje) || 0)) / 100))
  if (p.tipo === 'precio') {
    if (String(p.presentacion_id) !== String(linea.presentacion_id) || p.precio === null || p.precio === undefined) return 0
    return Math.max(0, bruto - Math.trunc(Number(p.precio)) * linea.cantidad)
  }
  if (p.tipo === 'liquidacion') {
    if (!linea.unidades) return 0
    let total = 0
    for (const lote of linea.lotes || []) {
      const pct = porcentajeLiquidacion(p.escalones, lote.dias)
      if (pct) total += redondear((redondear((bruto * lote.unidades) / linea.unidades) * pct) / 100)
    }
    return Math.min(bruto, total)
  }
  return 0
}

const comparar = (a, b) => (a < b ? -1 : a > b ? 1 : 0)

// { descuento, promocion_id, nombre, liquidacion, aplicadas: [{ id, nombre, tipo, descuento }] }
export function aplicar(linea, promociones, momento) {
  const candidatas = []
  for (const p of promociones || []) {
    if (!vigente(p, linea.sede_id, momento) || !alcanza(p, linea)) continue
    const valor = descuentoDe(p, linea)
    if (valor > 0) candidatas.push([p, valor])
  }
  const unicas = candidatas.filter(([p]) => !p.acumulable)
  const elegidas = []
  if (unicas.length) {
    unicas.sort((a, b) => b[1] - a[1] || (Number(b[0].prioridad) || 0) - (Number(a[0].prioridad) || 0) || comparar(String(a[0].id), String(b[0].id)))
    elegidas.push(unicas[0])
  }
  elegidas.push(...candidatas.filter(([p]) => p.acumulable).sort((a, b) => comparar(String(a[0].id), String(b[0].id))))
  let restante = linea.bruto
  const aplicadas = []
  for (const [p, v] of elegidas) {
    const valor = Math.min(v, restante)
    if (valor <= 0) continue
    restante -= valor
    aplicadas.push({ id: String(p.id), nombre: p.nombre, tipo: p.tipo, descuento: valor })
  }
  let principal = null
  for (const a of aplicadas) if (!principal || a.descuento > principal.descuento) principal = a
  return {
    descuento: aplicadas.reduce((s, a) => s + a.descuento, 0),
    promocion_id: principal ? principal.id : null,
    nombre: principal ? principal.nombre : null,
    liquidacion: aplicadas.filter((a) => a.tipo === 'liquidacion').reduce((s, a) => s + a.descuento, 0),
    aplicadas,
  }
}

// Momento local de la caja (fecha AAAA-MM-DD, día 1 = lunes … 7 = domingo, hora HH:MM)
export function momentoActual(fecha = new Date()) {
  const dos = (n) => String(n).padStart(2, '0')
  return {
    fecha: `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`,
    dia: fecha.getDay() || 7,
    hora: `${dos(fecha.getHours())}:${dos(fecha.getMinutes())}`,
  }
}

// Días que le faltan a un lote para vencer, contados desde la fecha del momento
export function diasParaVencer(venceEn, fechaHoy) {
  if (!venceEn) return null
  const a = Date.UTC(...String(venceEn).slice(0, 10).split('-').map((x, i) => Number(x) - (i === 1 ? 1 : 0)))
  const b = Date.UTC(...String(fechaHoy).slice(0, 10).split('-').map((x, i) => Number(x) - (i === 1 ? 1 : 0)))
  return Math.round((a - b) / 86400000)
}
