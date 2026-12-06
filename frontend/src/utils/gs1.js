// GS1 DataMatrix en la caja (RN-COD-05, 09-caja §9.7): copia de analizar_gs1 de backend/Utils/codigos.py.
// Devuelve { gtin, ean13, lote, serie, vence: 'AAAA-MM-DD' } o null si el texto no es GS1.
const FNC1 = '\x1d'
const FIJOS = { '01': 14, '02': 14, 11: 6, 13: 6, 15: 6, 17: 6 }
const VARIABLES = { 10: 20, 21: 20, 240: 30 }

export function digitoControl(cuerpo) {
  let suma = 0
  ;[...cuerpo].reverse().forEach((d, i) => { suma += Number(d) * (i % 2 === 0 ? 3 : 1) })
  return (10 - (suma % 10)) % 10
}

export function validoGs1(codigo) {
  return /^\d+$/.test(codigo) && [8, 12, 13, 14].includes(codigo.length) && digitoControl(codigo.slice(0, -1)) === Number(codigo.at(-1))
}

// Un lector 2D por teclado entrega lo mismo que el escáner normal pero más largo: así se distingue de un EAN
export function pareceGs1(texto) {
  return texto.length > 16 || (/^(\]d2|\(01\)|01)/.test(texto) && texto.length > 14)
}

export function analizarGs1(cadena) {
  let texto = (cadena || '').replaceAll('<GS>', FNC1).replaceAll('\\x1d', FNC1).replace(/^\]d2|^\]C1|^\]Q3/, '')
  if (texto.startsWith('(')) {
    texto = [...texto.matchAll(/\((\d{2,4})\)([^(]*)/g)].map((m) => m[1] + m[2]).join(FNC1)
  }
  const r = {}
  let i = 0
  while (i < texto.length) {
    if (texto[i] === FNC1) { i += 1; continue }
    const ai = [texto.slice(i, i + 3), texto.slice(i, i + 2)].find((a) => a in FIJOS || a in VARIABLES)
    if (!ai) return null
    i += ai.length
    if (ai in FIJOS) {
      r[ai] = texto.slice(i, i + FIJOS[ai])
      i += FIJOS[ai]
    } else {
      let fin = texto.indexOf(FNC1, i)
      if (fin === -1) fin = texto.length
      r[ai] = texto.slice(i, fin).slice(0, VARIABLES[ai])
      i = fin
    }
  }
  const gtin = r['01']
  if (!gtin || !validoGs1(gtin)) return null
  let vence = null
  if (r['17']) {
    const aa = 2000 + Number(r['17'].slice(0, 2))
    const mm = Number(r['17'].slice(2, 4))
    let dd = Number(r['17'].slice(4, 6))
    if (dd === 0) dd = new Date(Date.UTC(aa, mm, 0)).getUTCDate() // día 00 = último del mes
    vence = `${aa}-${String(mm).padStart(2, '0')}-${String(dd).padStart(2, '0')}`
  }
  return { gtin, ean13: gtin.startsWith('0') ? gtin.slice(1) : gtin, lote: r['10'] || null, serie: r['21'] || null, vence }
}
