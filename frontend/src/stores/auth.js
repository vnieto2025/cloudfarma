import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { configureApi, enviar, post } from '@/services/api'
import { usarLlave } from '@/utils/llaves'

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

// Sesión sin conexión (09-caja §9.14): en una terminal de caja se guarda quién estaba (sin el token) para que la caja abra
// sin internet tras recargar. Vence a las 12 horas y al volver la red se renueva la sesión real con la cookie
const LLAVE_SESION_LOCAL = 'cf_sesion_local'
const HORAS_SESION_LOCAL = 12

function sesionLocal() {
  try {
    const s = JSON.parse(localStorage.getItem(LLAVE_SESION_LOCAL) || 'null')
    return s && Date.now() - s.guardada < HORAS_SESION_LOCAL * 3600000 ? s.usuario : null
  } catch {
    return null
  }
}

function guardarSesionLocal(usuario) {
  try {
    if (usuario?.terminal_verificada) localStorage.setItem(LLAVE_SESION_LOCAL, JSON.stringify({ usuario, guardada: Date.now() }))
    else localStorage.removeItem(LLAVE_SESION_LOCAL)
  } catch {
    // Sin almacenamiento: no hay sesión sin conexión
  }
}

// Sesión (F1-02 §3). El token de acceso vive solo en memoria; el refresh va en una cookie httpOnly que
// JavaScript no puede leer. Al recargar la página, la sesión se recupera con /auth/refrescar.
export const useAuthStore = defineStore('auth', () => {
  const token = ref(null)
  const usuario = ref(null)
  const listo = ref(false)
  const sinConexion = ref(false) // sesión abierta con la copia local, sin token: solo sirve para la caja sin internet
  let renovando = null

  const autenticado = computed(() => !!usuario.value && (!!token.value || sinConexion.value))
  const permisos = computed(() => usuario.value?.permisos || {})

  function aplicar(data) {
    token.value = data.token
    usuario.value = data.usuario
    sinConexion.value = false
    guardarSesionLocal(data.usuario)
  }

  function limpiar() {
    token.value = null
    usuario.value = null
    sinConexion.value = false
    guardarSesionLocal(null)
  }

  // Una sola renovación a la vez, también entre pestañas: dos refresh simultáneos con la misma cookie
  // se verían como un refresh reutilizado y el servidor cerraría la sesión
  async function renovar() {
    if (!renovando) {
      const tarea = async () => {
        let response
        try {
          response = await enviar('/auth/refrescar')
        } catch (error) {
          // Sin red: la terminal de caja sigue con la sesión local (sin token) hasta que vuelva el internet
          const local = sesionLocal()
          if (local) {
            usuario.value = local
            sinConexion.value = true
            return false
          }
          throw error
        }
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
    if (!terminal) return false
    try {
      const terminalId = terminal.terminal_id
      if (terminal.metodo === 'webauthn') {
        const { data } = await post('/terminal/llave/reto', { terminal_id: terminalId })
        const credencial = await usarLlave(data.opciones)
        await post('/terminal/llave/verificar', { terminal_id: terminalId, reto_id: data.reto_id, credencial })
      } else {
        await post('/terminal/verificar', { terminal_id: terminalId, token: terminal.token })
      }
      const { data } = await post('/auth/yo')
      usuario.value = data
      guardarSesionLocal(data)
      return true
    } catch (error) {
      // Si se cancela la huella se entra igual, sin caja: la pantalla de caja permite intentarlo de nuevo. Revocada o de otra droguería: este navegador deja de ser terminal
      if (error.status === 403 || error.status === 404) guardarTerminal(null)
      return false
    }
  }

  async function recargar() {
    const { data } = await post('/auth/yo')
    usuario.value = data
    guardarSesionLocal(data)
  }

  async function salir() {
    try {
      await post('/auth/salir')
    } catch {
      // Sin red (o si el servidor no responde) la sesión local se borra igual y se vuelve a ingresar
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

  return { token, usuario, listo, autenticado, permisos, sinConexion, iniciar, ingresar, recibir, recargar, salir, renovar, can, verificarTerminal }
})
