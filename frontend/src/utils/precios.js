// Precios de la venta: copia exacta de backend/Utils/precios.py (F2-01 §0.3: el servidor y la caja calculan con la misma
// función). Las pruebas corren los mismos casos (backend/tests/casos_precios.json) en Python y aquí. Todo en pesos enteros.

// Python redondea al par en los empates (round(2.5) = 2): se replica para que nunca difieran en un peso
export function redondear(x) {
  const piso = Math.floor(x)
  const resto = x - piso
  if (resto > 0.5) return piso + 1
  if (resto < 0.5) return piso
  return piso % 2 === 0 ? piso : piso + 1
}

// opciones: [[factor, precio]] de las presentaciones de venta con precio
export function brutoDe(unidades, factor, precio, opciones, modo) {
  const directo = Math.floor(unidades / factor) * precio
  if (modo !== 'optimizar') return directo
  let resto = unidades
  let total = 0
  for (const [f, p] of [...opciones].sort((a, b) => b[0] - a[0])) {
    if (f <= resto) {
      const k = Math.floor(resto / f)
      total += k * p
      resto -= k * f
    }
  }
  if (resto) return directo
  return Math.min(directo, total)
}

export function impuestoDe(valor, porcentajeBp, incluido, valorFijo = null, cantidad = 0) {
  if (valorFijo) {
    const impuesto = valorFijo * cantidad
    return [impuesto, valor + impuesto]
  }
  if (!porcentajeBp) return [0, valor]
  if (incluido) {
    const base = redondear((valor * 10000) / (10000 + porcentajeBp))
    return [valor - base, valor]
  }
  const impuesto = redondear((valor * porcentajeBp) / 10000)
  return [impuesto, valor + impuesto]
}

export function descuentoDe(bruto, descuento) {
  if (!descuento || !descuento.valor) return 0
  const valor = Math.trunc(Number(descuento.valor))
  if (descuento.tipo === 'porcentaje') {
    if (valor < 0 || valor > 100) throw new Error('El descuento en porcentaje va de 0 a 100.')
    return redondear((bruto * valor) / 100)
  }
  if (valor > bruto) throw new Error('El descuento no puede ser mayor que el valor de la línea.')
  return valor
}

// adicional: la parte del descuento al total que le tocó a la línea (repartir).
// promocion: lo que descuentan las promociones (utils/promociones.js aplicar); el descuento manual va sobre lo que queda
export function calcularLinea(cantidad, factor, precio, opciones, modo, descuento = null, porcentajeBp = 0, incluido = true, valorFijo = null, adicional = 0, promocion = 0) {
  const unidades = cantidad * factor
  const bruto = brutoDe(unidades, factor, precio, opciones, modo)
  promocion = Math.max(0, Math.min(Math.trunc(Number(promocion) || 0), bruto))
  const desc = promocion + descuentoDe(bruto - promocion, descuento) + adicional
  const [impuesto, total] = impuestoDe(bruto - desc, porcentajeBp, incluido, valorFijo, cantidad)
  return { unidades, precio_unitario: precio, bruto, descuento: desc, impuesto_valor: impuesto, total }
}

// Descuento al total de la venta (F3-01 tarea 5.7) sobre lo que queda tras los descuentos por línea
export function descuentoTotalDe(neto, descuento) {
  if (!descuento || !descuento.valor) return 0
  const valor = Math.trunc(Number(descuento.valor))
  if (descuento.tipo === 'porcentaje') {
    if (valor < 0 || valor > 100) throw new Error('El descuento en porcentaje va de 0 a 100.')
    return redondear((neto * valor) / 100)
  }
  if (valor > neto) throw new Error('El descuento no puede ser mayor que el total de la venta.')
  return valor
}

// Reparte valor en proporción a pesos sin perder pesos (residuo mayor): las partes suman exactamente valor
export function repartir(valor, pesos) {
  const total = pesos.reduce((s, p) => s + p, 0)
  if (!valor || !total) return pesos.map(() => 0)
  const partes = []
  const restos = []
  pesos.forEach((p, i) => {
    partes.push(Math.floor((valor * p) / total))
    restos.push([(valor * p) % total, i])
  })
  restos.sort((a, b) => b[0] - a[0] || a[1] - b[1])
  let falta = valor - partes.reduce((s, p) => s + p, 0)
  for (const [, i] of restos) {
    if (falta <= 0) break
    partes[i] += 1
    falta -= 1
  }
  return partes
}

export function totales(lineas) {
  const suma = (k) => lineas.reduce((s, l) => s + l[k], 0)
  return { subtotal: suma('bruto'), descuentos: suma('descuento'), impuestos: suma('impuesto_valor'), total: suma('total'), productos: suma('cantidad') }
}

// Copia de elegir_tipo_documento (Utils/facturacion.py): único punto de decisión del documento (F2-00 §4)
export function elegirTipoDocumento(modo, total, uvt, topePosUvt, pideFactura) {
  if (modo === 'basico') return 'comprobante_interno'
  if (modo === 'factura_electronica') return 'factura'
  if (pideFactura || total > uvt * topePosUvt) return 'factura'
  return 'tiquete_pos'
}

export const NOMBRES_DOCUMENTO = {
  comprobante_interno: 'Comprobante de venta',
  tiquete_pos: 'Tiquete POS electrónico',
  factura: 'Factura electrónica de venta',
}
