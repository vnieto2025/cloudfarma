// Corre los casos compartidos con el servidor (backend/tests/casos_precios.json) sobre src/utils/precios.js.
// Lo ejecuta backend/tests/test_caja_pantalla.py; también se puede correr solo: node tests/precios.mjs
import { readFileSync } from 'node:fs'
import { calcularLinea, elegirTipoDocumento, repartir, descuentoTotalDe } from '../src/utils/precios.js'

const ruta = new URL('../../backend/tests/casos_precios.json', import.meta.url)
const { lineas, documentos, repartos, descuentos_total: descuentosTotal } = JSON.parse(readFileSync(ruta, 'utf-8'))
const fallas = []
for (const { entrada: e, esperado } of lineas) {
  const r = calcularLinea(e.cantidad, e.factor, e.precio, e.opciones, e.modo, e.descuento ?? null, e.porcentaje_bp ?? 0, e.incluido ?? true, e.valor_fijo ?? null, e.adicional ?? 0, e.promocion ?? 0)
  if (JSON.stringify(r) !== JSON.stringify(esperado)) fallas.push({ entrada: e, esperado, obtenido: r })
}
for (const { entrada: e, esperado } of documentos) {
  const r = elegirTipoDocumento(e.modo, e.total, e.uvt, e.tope_pos_uvt, e.pide_factura)
  if (r !== esperado) fallas.push({ entrada: e, esperado, obtenido: r })
}
for (const { entrada: e, esperado } of repartos) {
  const r = repartir(e.valor, e.pesos)
  if (JSON.stringify(r) !== JSON.stringify(esperado)) fallas.push({ entrada: e, esperado, obtenido: r })
}
for (const { entrada: e, esperado } of descuentosTotal) {
  const r = descuentoTotalDe(e.neto, e.descuento)
  if (r !== esperado) fallas.push({ entrada: e, esperado, obtenido: r })
}
console.log(JSON.stringify({ casos: lineas.length + documentos.length + repartos.length + descuentosTotal.length, fallas }))
process.exit(fallas.length ? 1 : 0)
