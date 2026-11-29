import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { configureApi, enviar, post } from '@/services/api'

// Sesión (F1-02 §3). El token de acceso vive solo en memoria; el refresh va en una cookie httpOnly que
// JavaScript no puede leer. Al recargar la página, la sesión se recupera con /auth/refrescar.
export const useAuthStore = defineStore('auth', () => {
  const token = ref(null)
  const usuario = ref(null)
  const listo = ref(false)
  let renovando = null

  const autenticado = computed(() => !!token.value && !!usuario.value)
  const permisos = computed(() => usuario.value?.permisos || {})

  function aplicar(data) {
    token.value = data.token
    usuario.value = data.usuario
  }

  function limpiar() {
    token.value = null
    usuario.value = null
  }

  // Una sola renovación a la vez, también entre pestañas: dos refresh simultáneos con la misma cookie
  // se verían como un refresh reutilizado y el servidor cerraría la sesión
  async function renovar() {
    if (!renovando) {
      const tarea = async () => {
        const response = await enviar('/auth/refrescar')
        if (!response.ok) {
          limpiar()
          return false
        }
        aplicar((await response.json()).data)
        return true
      }
      renovando = (navigator.locks ? navigator.locks.request('cf-refresh', tarea) : tarea()).catch(() => false)
        .finally(() => { renovando = null })
    }
    return renovando
  }

  async function iniciar() {
    if (!listo.value) {
      await renovar()
      listo.value = true
    }
  }

  // Devuelve { elegir_empresa } si el correo está en varias droguerías con la misma clave
  async function ingresar(correo, clave, empresaId = null) {
    const { data } = await post('/auth/ingresar', { correo, clave, ...(empresaId ? { empresa_id: empresaId } : {}) })
    if (data.elegir_empresa) return data
    aplicar(data)
    return null
  }

  async function salir() {
    try {
      await post('/auth/salir')
    } finally {
      limpiar()
    }
  }

  // Basta con tener el permiso, directo o con supervisor (la API pide la autorización cuando haga falta)
  function can(...codigos) {
    return codigos.some((codigo) => !!permisos.value[codigo])
  }

  configureApi({
    getToken: () => token.value,
    renovar,
    onSesionPerdida: () => {
      limpiar()
      if (location.pathname !== '/ingresar') location.assign('/ingresar')
    },
  })

  return { token, usuario, listo, autenticado, permisos, iniciar, ingresar, salir, renovar, can }
})
