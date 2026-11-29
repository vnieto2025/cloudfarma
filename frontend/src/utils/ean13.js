// Código de barras EAN-13 en SVG para las etiquetas (RN-COD-03), sin librerías.
const L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011']
const G = ['0100111', '0110011', '0011011', '0100001', '0011101', '0111001', '0000101', '0010001', '0001001', '0010111']
const R = ['1110010', '1100110', '1101100', '1000010', '1011100', '1001110', '1010000', '1000100', '1001000', '1110100']
// El primer dígito decide qué dígitos de la mitad izquierda van con la tabla L o G
const PARIDAD = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL']

export function esEan13(codigo) {
  if (!/^\d{13}$/.test(codigo || '')) return false
  const suma = [...codigo.slice(0, 12)].reverse().reduce((s, d, i) => s + Number(d) * (i % 2 === 0 ? 3 : 1), 0)
  return (10 - (suma % 10)) % 10 === Number(codigo[12])
}

function barras(codigo) {
  const paridad = PARIDAD[Number(codigo[0])]
  let bits = '101'
  for (let i = 1; i <= 6; i++) bits += (paridad[i - 1] === 'L' ? L : G)[Number(codigo[i])]
  bits += '01010'
  for (let i = 7; i <= 12; i++) bits += R[Number(codigo[i])]
  return bits + '101'
}

// Devuelve el SVG como texto; null si el código no es EAN-13 válido
export function svgEan13(codigo, { alto = 50, modulo = 2 } = {}) {
  if (!esEan13(codigo)) return null
  const bits = barras(codigo)
  const margen = 11 * modulo
  const ancho = bits.length * modulo + margen * 2
  let rects = ''
  for (let i = 0; i < bits.length; i++) {
    if (bits[i] === '1') {
      // Las guardas bajan un poco más, como en los empaques
      const guarda = i < 3 || (i >= 45 && i < 50) || i >= 92
      rects += `<rect x="${margen + i * modulo}" y="0" width="${modulo}" height="${guarda ? alto + 6 : alto}"/>`
    }
  }
  const texto = `<text x="${margen / 2}" y="${alto + 16}" font-size="14" text-anchor="middle">${codigo[0]}</text>`
    + `<text x="${margen + 24 * modulo}" y="${alto + 16}" font-size="14" text-anchor="middle" letter-spacing="2">${codigo.slice(1, 7)}</text>`
    + `<text x="${margen + 70 * modulo}" y="${alto + 16}" font-size="14" text-anchor="middle" letter-spacing="2">${codigo.slice(7)}</text>`
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${ancho} ${alto + 20}" font-family="monospace" fill="#000">${rects}${texto}</svg>`
}
