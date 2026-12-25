import { ref } from 'vue'
import { defineStore } from 'pinia'
import { enviar, revisar } from '@/services/api'

// Sesión de la consola de soporte: aparte de la de una droguería. El token vive solo en memoria: al recargar se ingresa de nuevo
export const useSoporteStore = defineStore('soporte', () => {
  const sesion = ref(null)

  async function pedir(ruta, cuerpo = {}) {
    const respuesta = await enviar(ruta, cuerpo, { Authorization: sesion.value ? `Bearer ${sesion.value.token}` : '' })
    const json = await respuesta.json().catch(() => ({}))
    // 401 con detail es sesión vencida; sin detail es un código equivocado y la sesión sigue
    if (respuesta.status === 401 && json.detail) sesion.value = null
    revisar(respuesta, json)
    return json
  }

  async function ingresar(cuerpo) {
    sesion.value = null
    sesion.value = (await pedir('/soporte/ingresar', cuerpo)).data
  }

  async function salir() {
    await pedir('/soporte/salir').catch(() => {})
    sesion.value = null
  }

  return { sesion, pedir, ingresar, salir }
})
