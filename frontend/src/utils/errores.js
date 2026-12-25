// Errores inesperados de la interfaz (F4-01 tarea 7.8): se envían al servidor, sin datos de la pantalla, para verlos en soporte.
// Los avisos normales (ApiError) no son errores de programa y no se envían.
import { ApiError, enviar } from '@/services/api'

const vistos = new Set()
const MAXIMO = 10

export function vigilarErrores(app, auth) {
  function reportar(error, detalle = '') {
    if (!error || error instanceof ApiError || !auth.token || vistos.size >= MAXIMO) return
    const cuerpo = {
      ruta: location.pathname.replace(/^\/(c|a)\/.*/, '/$1/…').slice(0, 300), tipo: String(error.name || 'Error').slice(0, 100),
      mensaje: String(error.message || error).slice(0, 1000) || 'Sin mensaje', detalle: `${detalle}\n${error.stack || ''}`.trim().slice(0, 6000) || null,
    }
    const huella = `${cuerpo.ruta}|${cuerpo.mensaje}`
    if (vistos.has(huella)) return
    vistos.add(huella)
    enviar('/errores/interfaz', cuerpo).catch(() => {})
  }
  app.config.errorHandler = (error, _instancia, donde) => {
    console.error(error)
    reportar(error, donde)
  }
  window.addEventListener('error', (e) => reportar(e.error))
  window.addEventListener('unhandledrejection', (e) => reportar(e.reason))
}
