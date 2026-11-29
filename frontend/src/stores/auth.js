import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { configureApi, enviar, post } from '@/services/api'

// Terminal emparejada en este navegador (F1-02 §6.2): su token se guarda aquí y se presenta al ingresar
const LLAVE_TERMINAL = 'cf_terminal'

export function terminalGuardada() {
  try {
    return JSON.parse(localStorage.getItem(LLAVE_TERMINAL) || 'null')
  } catch {
    return null
  }
}

export function guardarTerminal(terminal) {
  try {
    if (terminal) localStorage.setItem(LLAVE_TERMINAL, JSON.stringify(terminal))
    else localStorage.removeItem(LLAVE_TERMINAL)
  } catch {
    // Sin almacenamiento (modo privado): la terminal no queda emparejada en este navegador
  }
}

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

  // Respuesta de cualquier paso del ingreso: sesión abierta, elegir droguería o segundo paso (2FA).
  // Devuelve null si ya hay sesión; si no, los datos del paso siguiente
  async function recibir(data) {
    if (data.token) {
      aplicar(data)
      await verificarTerminal()
      return null
    }
    return data
  }

  async function ingresar(correo, clave, empresaId = null) {
    const { data } = await post('/auth/ingresar', { correo, clave, ...(empresaId ? { empresa_id: empresaId } : {}) })
    return recibir(data)
  }

  // Si este navegador es una terminal emparejada, la sesión queda con terminal verificada (RN-PLA-02)
  async function verificarTerminal() {
    const terminal = terminalGuardada()
    if (!terminal) return
    try {
      await post('/terminal/verificar', { terminal_id: terminal.terminal_id, token: terminal.token })
      const { data } = await post('/auth/yo')
      usuario.value = data
    } catch (error) {
      // Revocada o de otra droguería: este navegador deja de ser terminal
      if (error.status === 403 || error.status === 404) guardarTerminal(null)
    }
  }

  async function recargar() {
    const { data } = await post('/auth/yo')
    usuario.value = data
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

  return { token, usuario, listo, autenticado, permisos, iniciar, ingresar, recibir, recargar, salir, renovar, can, verificarTerminal }
})
