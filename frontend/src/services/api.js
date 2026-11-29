// Cliente HTTP del backend. Todos los endpoints son POST con JSON y responden { code, message, data }.
// En desarrollo /api pasa por el proxy de Vite; en producción, por el servidor web del mismo dominio.
export const API_URL = import.meta.env.VITE_API_URL || '/api'

export class ApiError extends Error {
  constructor(message, status, data, codigo, extra) {
    super(message)
    this.status = status
    this.data = data
    this.codigo = codigo
    this.extra = extra
  }
}

let getToken = () => null
let renovar = async () => false
let onSesionPerdida = () => {}

// El store de sesión registra aquí cómo leer el token, cómo renovarlo y qué hacer si la sesión se pierde
export function configureApi(opciones) {
  getToken = opciones.getToken
  renovar = opciones.renovar
  onSesionPerdida = opciones.onSesionPerdida
}

export async function enviar(path, body = {}, headersExtra = {}) {
  // El backend solo procesa la petición si el header accept es exactamente application/json
  const headers = { accept: 'application/json', 'Content-Type': 'application/json', ...headersExtra }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  try {
    return await fetch(`${API_URL}${path}`, { method: 'POST', headers, body: JSON.stringify(body), credentials: 'same-origin' })
  } catch {
    throw new ApiError('Sin conexión con el servidor. Revisa el internet y vuelve a intentar.', 0)
  }
}

function revisar(response, json) {
  // 401/403 vienen de FastAPI con detail = { codigo, mensaje }
  if ((response.status === 401 || response.status === 403) && json.detail) {
    const detail = typeof json.detail === 'object' ? json.detail : { mensaje: json.detail }
    const { codigo, mensaje, ...extra } = detail
    throw new ApiError(mensaje || 'No tienes permiso para esto.', response.status, null, codigo, extra)
  }
  if (!response.ok) {
    throw new ApiError(json.message || 'No se pudo completar la acción.', response.status, json.data)
  }
}

export async function post(path, body = {}, headersExtra = {}) {
  let response = await enviar(path, body, headersExtra)
  // El token de acceso dura 10 minutos: se renueva una vez con la cookie y se repite la petición
  if (response.status === 401 && getToken() && (await renovar())) {
    response = await enviar(path, body, headersExtra)
  }
  const json = await response.json().catch(() => ({}))
  if (response.status === 401 && getToken()) onSesionPerdida()
  revisar(response, json)
  return json
}

// Atajo: solo los datos de la respuesta
export async function postData(path, body = {}, headersExtra = {}) {
  return (await post(path, body, headersExtra)).data
}
