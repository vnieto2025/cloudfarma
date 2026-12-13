// Corre casos del motor de promociones sobre src/utils/promociones.js. Lee de stdin [{linea, promociones, momento}] y escribe los
// resultados; lo usa backend/tests/test_promociones.py (casos generados con Hypothesis) para comparar con Utils/promociones.py
import { readFileSync } from 'node:fs'
import { aplicar } from '../src/utils/promociones.js'
import { calcularLinea } from '../src/utils/precios.js'

const casos = JSON.parse(readFileSync(0, 'utf-8'))
const salida = casos.map((c) => {
  const promo = aplicar(c.linea, c.promociones, c.momento)
  const a = c.argumentos
  const linea = a ? calcularLinea(a[0], a[1], a[2], a[3], a[4], a[5] ?? null, a[6] ?? 0, a[7] ?? true, a[8] ?? null, 0, promo.descuento) : null
  return { promo, linea }
})
console.log(JSON.stringify(salida))
