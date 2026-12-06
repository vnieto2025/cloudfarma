// Confirmación sonora del escaneo (09-caja §9.7): pitido corto si todo está bien, tono distinto si hay un problema
let contexto = null

function tono(frecuencia, duracion, inicio = 0, volumen = 0.08) {
  try {
    contexto ??= new (window.AudioContext || window.webkitAudioContext)()
    const osc = contexto.createOscillator()
    const gan = contexto.createGain()
    osc.frequency.value = frecuencia
    osc.type = 'square'
    gan.gain.value = volumen
    osc.connect(gan).connect(contexto.destination)
    const t = contexto.currentTime + inicio
    osc.start(t)
    osc.stop(t + duracion)
  } catch {
    // Sin audio (navegador sin permiso o sin parlantes): la línea resaltada sigue confirmando
  }
}

export function pitidoOk() {
  tono(1600, 0.06)
}

export function pitidoError() {
  tono(320, 0.14)
  tono(260, 0.18, 0.17)
}
