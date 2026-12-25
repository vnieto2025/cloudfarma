// Impresión por el navegador (09-caja §9.13): tiquete HTML de 80 mm en un iframe oculto. Con Chrome/Edge abierto con
// --kiosk-printing sale directo por la impresora predeterminada; el cajón se abre con la opción del driver al imprimir.
import { formatMoney } from '@/utils/format'

function esc(texto) {
  return String(texto ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}

function fecha(valor) {
  if (!valor) return ''
  return new Date(valor).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Bogota' })
}

function mesAnio(valor) {
  if (!valor) return ''
  const [a, m] = String(valor).split('-')
  return `${m}/${a}`
}

const ESTILO = `
  @page { size: 80mm auto; margin: 0; }
  * { box-sizing: border-box; }
  body { width: 72mm; margin: 0 auto; padding: 3mm 0; font: 12px/1.35 'Consolas', 'Courier New', monospace; color: #000; }
  .c { text-align: center; } .b { font-weight: 700; } .g { font-size: 15px; }
  .fila { display: flex; justify-content: space-between; gap: 6px; }
  .sep { border-top: 1px dashed #000; margin: 4px 0; }
  .sub { padding-left: 8px; }
  .qr { display: flex; justify-content: center; margin-top: 4px; } .qr svg { width: 34mm; height: 34mm; }
  .enlace { word-break: break-all; font-size: 10px; }
`

export function htmlTiquete(d) {
  const doc = d.documento || {}
  const lineas = d.lineas.map((l) => `
    <div>${esc(l.descripcion)}</div>
    <div class="fila sub"><span>${l.cantidad} x ${formatMoney(l.precio_unitario)}</span><span>${formatMoney(l.bruto)}</span></div>
    ${l.descuento ? `<div class="fila sub"><span>Descuento</span><span>-${formatMoney(l.descuento)}</span></div>` : ''}
    ${(l.lotes || []).map((x) => `<div class="sub">Lote ${esc(x.numero)} vence ${mesAnio(x.vence_en)}</div>`).join('')}`).join('')
  const pagos = d.pagos.map((p) => `<div class="fila"><span>${esc(p.metodo)}</span><span>${formatMoney(p.valor)}</span></div>`).join('')
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${esc(doc.nombre || 'Comprobante')}</title><style>${ESTILO}</style></head><body>
    <div class="c b g">${esc(d.empresa.nombre)}</div>
    <div class="c">${esc(d.empresa.razon_social)}</div>
    <div class="c">NIT ${esc(d.empresa.nit)}</div>
    <div class="c">${esc([d.sede.nombre, d.sede.direccion].filter(Boolean).join(' · '))}</div>
    <div class="sep"></div>
    <div class="c b">${esc(doc.nombre || '')}</div>
    ${doc.numero ? `<div class="c">No. ${esc(doc.numero)}</div>` : ''}
    ${doc.estado_texto ? `<div class="c">${esc(doc.estado_texto)}</div>` : ''}
    <div class="c">${fecha(d.fecha)}</div>
    <div class="fila"><span>Caja: ${esc(d.caja || '')}</span><span>Atendió: ${esc((d.cajero || '').split(' ')[0])}</span></div>
    ${d.cliente ? `<div>Cliente: ${esc(d.cliente.nombre)} · ${esc(d.cliente.tipo_documento)} ${esc(d.cliente.documento)}</div>` : ''}
    <div class="sep"></div>
    ${lineas}
    <div class="sep"></div>
    <div class="fila"><span>Subtotal</span><span>${formatMoney(d.subtotal)}</span></div>
    ${d.descuentos ? `<div class="fila"><span>Descuentos</span><span>-${formatMoney(d.descuentos)}</span></div>` : ''}
    ${d.impuestos ? `<div class="fila"><span>Impuestos incluidos</span><span>${formatMoney(d.impuestos)}</span></div>` : ''}
    <div class="fila b g"><span>TOTAL</span><span>${formatMoney(d.total)}</span></div>
    ${pagos}
    ${d.recibido_efectivo ? `<div class="fila"><span>Recibido en efectivo</span><span>${formatMoney(d.recibido_efectivo)}</span></div>
      <div class="fila"><span>Cambio</span><span>${formatMoney(d.cambio)}</span></div>` : ''}
    <div class="sep"></div>
    ${(d.leyendas || []).map((x) => `<div class="c b">${esc(x)}</div>`).join('')}
    ${doc.cufe ? `<div class="enlace">CUFE/CUDE: ${esc(doc.cufe)}</div>` : ''}
    ${d.qr ? `<div class="qr">${d.qr}</div>` : ''}
    ${d.enlace ? `<div class="c">Comprobante digital:</div><div class="c enlace">${esc(d.enlace)}</div>` : ''}
  </body></html>`
}

// Imprime en un iframe que queda en la página (id "tiquete-impresion") para poder revisarlo en las pruebas
export function imprimirHtml(html, alTerminar = null) {
  let marco = document.getElementById('tiquete-impresion')
  if (!marco) {
    marco = document.createElement('iframe')
    marco.id = 'tiquete-impresion'
    marco.title = 'Tiquete para imprimir'
    marco.setAttribute('aria-hidden', 'true')
    marco.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden'
    document.body.appendChild(marco)
  }
  marco.onload = () => {
    try {
      marco.contentWindow.print()
    } catch {
      // Si el navegador bloquea la impresión, el comprobante digital sigue disponible
    }
    // La caja sigue lista para escanear: el foco vuelve a la página
    window.focus()
    alTerminar?.()
  }
  marco.srcdoc = html
}

export function imprimirTiquete(datos, alTerminar = null) {
  imprimirHtml(htmlTiquete(datos), alTerminar)
}

// "Abrir cajón" con el conector navegador: el driver abre el cajón al imprimir (09-caja §9.13)
export function imprimirAperturaCajon(caja, motivo) {
  imprimirHtml(`<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Apertura de cajón</title><style>${ESTILO}</style></head><body>
    <div class="c b">Apertura de cajón</div><div class="c">${esc(caja)}</div><div class="c">${fecha(new Date())}</div>
    <div class="sep"></div><div>${esc(motivo)}</div></body></html>`)
}

// Tiquete de prueba (Configuración → Diagnóstico): ancho del papel, tildes y tamaños
export function imprimirPrueba({ empresa, terminal }, alTerminar = null) {
  imprimirHtml(`<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Prueba de impresión</title><style>${ESTILO}</style></head><body>
    <div class="c b g">PRUEBA DE IMPRESIÓN</div><div class="c">${esc(empresa)}</div><div class="c">${esc(terminal)} · ${fecha(new Date())}</div>
    <div style="height:3mm;margin:4px 0;border:1px solid #000;border-top:0;background:repeating-linear-gradient(to right,#000 0 1px,transparent 1px 6mm)"></div>
    <div>áéíóú ÁÉÍÓÚ ñ Ñ ü ¿? ¡! $ % °</div>
    <div class="fila"><span>Texto a la izquierda</span><span>$1.850.000</span></div>
    <div class="b">Letra en negrilla</div><div class="g">Letra grande</div><div class="enlace">Letra pequeña 0123456789</div>
    <div class="sep"></div><div class="c">No es un comprobante de venta</div></body></html>`, alTerminar)
}

// Resumen del cierre de turno (Turnos y arqueos: "Imprimir")
export function htmlCierre(r) {
  const metodos = (r.metodos || []).filter((m) => m.contado != null || m.esperado)
  const filas = metodos.map((m) => `
    <div class="b">${esc(m.nombre)}</div>
    ${m.esperado != null ? `<div class="fila sub"><span>Esperado</span><span>${formatMoney(m.esperado)}</span></div>` : ''}
    ${m.contado != null ? `<div class="fila sub"><span>Contado</span><span>${formatMoney(m.contado)}</span></div>` : ''}
    ${m.diferencia != null ? `<div class="fila sub b"><span>Diferencia</span><span>${formatMoney(m.diferencia)}</span></div>` : ''}
    ${m.billetes ? Object.entries(m.billetes).sort((a, b) => Number(b[0]) - Number(a[0])).map(([d, n]) => Number(d) === 1
    ? `<div class="fila sub"><span>Monedas y menores</span><span>${formatMoney(n)}</span></div>`
    : `<div class="fila sub"><span>${formatMoney(Number(d))} × ${n}</span><span>${formatMoney(Number(d) * n)}</span></div>`).join('') : ''}`).join('')
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Cierre de turno</title><style>${ESTILO}</style></head><body>
    <div class="c b g">Cierre de turno</div>
    <div class="c">${esc(r.sede)} · ${esc(r.caja)}</div>
    <div class="c">${esc(r.cajero || '')}</div>
    <div class="sep"></div>
    <div class="fila"><span>Abrió</span><span>${fecha(r.abierto_en)}</span></div>
    <div class="fila"><span>Cerró</span><span>${fecha(r.cerrado_en)}</span></div>
    <div class="fila"><span>Base</span><span>${formatMoney(r.base)}</span></div>
    <div class="fila"><span>Ventas (${r.numero_ventas})</span><span>${formatMoney(r.total_ventas)}</span></div>
    <div class="sep"></div>
    ${filas}
    ${r.nota ? `<div class="sep"></div><div>Nota: ${esc(r.nota)}</div>` : ''}
    <div class="sep"></div><div class="c">Firma del cajero</div><br><br><div class="sep"></div>
  </body></html>`
}

export function imprimirCierre(resumen, alTerminar = null) {
  imprimirHtml(htmlCierre(resumen), alTerminar)
}

// Comprobante de la devolución o anulación (F2-01 §7.4)
export function htmlDevolucion(d) {
  const lineas = d.lineas.map((l) => `
    <div>${esc(l.descripcion)}</div>
    <div class="fila sub"><span>${l.unidades} u · ${l.apto ? 'al lote' : 'merma'}</span><span>${formatMoney(l.valor)}</span></div>`).join('')
  const reembolsos = d.reembolsos.map((r) => `<div class="fila"><span>${esc(r.nombre)}</span><span>${formatMoney(r.valor)}</span></div>`).join('')
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${esc(d.documento.nombre || 'Devolución')}</title><style>${ESTILO}</style></head><body>
    <div class="c b g">${esc(d.empresa.nombre)}</div>
    <div class="c">${esc(d.empresa.razon_social)}</div>
    <div class="c">NIT ${esc(d.empresa.nit)}</div>
    <div class="sep"></div>
    <div class="c b">${esc(d.documento.nombre || '')}${d.tipo === 'anulacion' ? ' · Anulación' : ''}</div>
    ${d.documento.numero ? `<div class="c">No. ${esc(d.documento.numero)}</div>` : ''}
    <div class="c">${fecha(d.fecha)}</div>
    <div>Venta: ${esc(d.original.nombre || '')} ${esc(d.original.numero || '')}</div>
    <div>Motivo: ${esc(d.motivo)}${d.observacion ? ` · ${esc(d.observacion)}` : ''}</div>
    <div class="fila"><span>Caja: ${esc(d.caja || '')}</span><span>Atendió: ${esc((d.cajero || '').split(' ')[0])}</span></div>
    <div class="sep"></div>
    ${lineas}
    <div class="sep"></div>
    <div class="fila b g"><span>DEVUELTO</span><span>${formatMoney(d.total)}</span></div>
    ${reembolsos}
    <div class="sep"></div>
    ${(d.leyendas || []).map((x) => `<div class="c b">${esc(x)}</div>`).join('')}
  </body></html>`
}

export function imprimirDevolucion(datos, alTerminar = null) {
  imprimirHtml(htmlDevolucion(datos), alTerminar)
}

// Comprobante de abono a un crédito (F3 bloque 3): lo que se le entrega al cliente al abonar
export function htmlAbono(d) {
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Comprobante de abono</title><style>${ESTILO}</style></head><body>
    <div class="c b g">${esc(d.empresa)}</div>
    <div class="c">NIT ${esc(d.nit)}</div>
    ${d.sede ? `<div class="c">${esc(d.sede)}</div>` : ''}
    <div class="sep"></div>
    <div class="c b">COMPROBANTE DE ABONO${d.anulado ? ' · ANULADO' : ''}</div>
    <div class="c">${fecha(d.fecha)}</div>
    <div>Cliente: ${esc(d.cliente)}</div>
    ${d.venta ? `<div>Venta: ${esc(d.venta)}</div>` : ''}
    <div class="sep"></div>
    <div class="fila b g"><span>ABONO</span><span>${formatMoney(d.valor)}</span></div>
    <div class="fila"><span>${esc(d.metodo || '')}</span><span></span></div>
    <div class="fila"><span>Total del crédito</span><span>${formatMoney(d.total_credito)}</span></div>
    <div class="fila b"><span>Saldo pendiente</span><span>${formatMoney(d.saldo)}</span></div>
    <div class="sep"></div>
    ${d.enlace ? `<div class="c">Consúltalo en ${esc(d.enlace)}</div>` : ''}
  </body></html>`
}

export function imprimirAbono(datos, alTerminar = null) {
  imprimirHtml(htmlAbono(datos), alTerminar)
}
