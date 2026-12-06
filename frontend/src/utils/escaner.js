/*
  Lector de códigos de barras por teclado (09-caja §9.7, F2-01 §2.1).

  Los lectores USB y Bluetooth "teclean" el código muy rápido y terminan con Enter. Se distingue el escaneo (≥ 4 caracteres
  con menos de UMBRAL ms entre teclas, terminado en Enter) de la escritura de una persona.

  Cero escaneos perdidos aunque el foco esté en otro lado:
  - Foco en un botón o en ningún campo (sin ventana abierta): la tecla se lleva al buscador, que recibe el código entero.
  - Foco en otro campo de texto (cantidad, recibido…): los caracteres entran ahí; si resultan ser un escaneo, el campo vuelve
    a su valor anterior y el código va a la venta.
  - Foco en un botón dentro de una ventana: las teclas se guardan aparte y, si fue escaneo, el código va a la venta.
  El escuchador va en fase de captura en window: corre antes que cualquier otro manejador de teclado.
*/
const UMBRAL = 30
const MINIMO = 4

function editable(el) {
  if (!el) return false
  if (el.isContentEditable) return true
  if (el.tagName === 'TEXTAREA') return true
  return el.tagName === 'INPUT' && !['checkbox', 'radio', 'button', 'submit', 'range', 'file'].includes(el.type)
}

export function crearLector({ buscador, alEscanear }) {
  let buffer = ''
  let ultimo = 0
  let campo = null
  let previo = null

  function reiniciar() {
    buffer = ''
    campo = null
    previo = null
  }

  function enVentana(el) {
    return Boolean(el?.closest?.('dialog[open]')) || Boolean(document.querySelector('dialog[open]'))
  }

  function onKeydown(e) {
    if (e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return
    const ahora = e.timeStamp || performance.now()
    const el = document.activeElement
    const input = buscador()

    if (e.key === 'Enter') {
      const rafaga = buffer.length >= MINIMO && ahora - ultimo < UMBRAL * 4
      if (!rafaga) {
        reiniciar()
        return
      }
      e.preventDefault()
      e.stopImmediatePropagation()
      const codigo = buffer
      const desdeBuscador = el === input
      if (campo && campo !== input && previo !== null) {
        // El código entró a otro campo: se le devuelve su valor y el código va a la venta
        campo.value = previo
        campo.dispatchEvent(new Event('input', { bubbles: true }))
      }
      reiniciar()
      alEscanear(codigo, { desdeBuscador })
      return
    }

    if (e.key.length !== 1) return
    if (buffer && ahora - ultimo > UMBRAL) reiniciar()
    if (!buffer) {
      campo = editable(el) ? el : null
      previo = campo ? campo.value : null
    }
    buffer += e.key
    ultimo = ahora

    if (!editable(el)) {
      if (input && !enVentana(el)) {
        // Sin campo con foco: la tecla (de persona o de lector) entra al buscador
        input.focus()
      } else {
        // Dentro de una ventana con un botón enfocado: se guarda aparte
        e.preventDefault()
      }
    }
  }

  return {
    iniciar() { window.addEventListener('keydown', onKeydown, true) },
    detener() { window.removeEventListener('keydown', onKeydown, true) },
  }
}
