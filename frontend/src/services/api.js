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
let pedirAutorizacion = null

// El store de sesión registra aquí cómo leer el token, cómo renovarlo y qué hacer si la sesión se pierde
export function configureApi(opciones) {
  getToken = opciones.getToken
  renovar = opciones.renovar
  onSesionPerdida = opciones.onSesionPerdida
}

// La ventana del supervisor (SupervisorDialog) se registra aquí: recibe { permiso, entidad, entidadId }
// y devuelve el token de autorización, o null si el usuario cancela
export function configurarSupervisor(funcion) {
  pedirAutorizacion = funcion
}

export async function enviar(path, body = {}, headersExtra = {}) {
  // El backend solo procesa la petición si el header accept es exactamente application/json
  const headers = { accept: 'application/json', 'Content-Type': 'application/json', ...headersExtra }
  const token = getToken()
  if (token && headers.Authorization === undefined) headers.Authorization = `Bearer ${token}`
  try {
    return await fetch(`${API_URL}${path}`, { method: 'POST', headers, body: JSON.stringify(body), credentials: 'same-origin' })
  } catch {
    throw new ApiError('Sin conexión con el servidor. Revisa el internet y vuelve a intentar.', 0)
  }
}

export function revisar(response, json) {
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

async function postUnaVez(path, body, headersExtra) {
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

// opciones.entidad / opciones.entidadId: a qué registro aplica una acción que puede pedir supervisor (F1-02 §5)
// Una acción puede necesitar varias autorizaciones (p. ej. una venta con descuento y precio cambiado): los tokens viajan
// juntos en X-Autorizacion separados por coma
export async function post(path, body = {}, opciones = {}) {
  const tokens = []
  for (;;) {
    const headers = { ...(opciones.headers || {}), ...(tokens.length ? { 'X-Autorizacion': tokens.join(',') } : {}) }
    try {
      return await postUnaVez(path, body, headers)
    } catch (error) {
      if (error.codigo !== 'REQUIERE_SUPERVISOR' || !pedirAutorizacion || tokens.length >= 3) throw error
      const autorizacion = await pedirAutorizacion({ permiso: error.extra?.permiso, entidad: opciones.entidad, entidadId: opciones.entidadId })
      if (!autorizacion) throw new ApiError('La acción quedó sin autorizar.', 403, null, 'CANCELADA')
      tokens.push(autorizacion)
    }
  }
}

// Atajo: solo los datos de la respuesta
export async function postData(path, body = {}, opciones = {}) {
  return (await post(path, body, opciones)).data
}

// Pide un archivo al backend (plantillas, exportaciones) y lo guarda con el nombre que este indique
export async function descargar(path, body = {}) {
  let response = await enviar(path, body)
  if (response.status === 401 && getToken() && (await renovar())) response = await enviar(path, body)
  if (!response.ok) revisar(response, await response.json().catch(() => ({})))
  const nombre = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') || '')?.[1] || 'archivo'
  const url = URL.createObjectURL(await response.blob())
  const enlace = Object.assign(document.createElement('a'), { href: url, download: nombre })
  document.body.append(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Archivos guardados por el backend (fotos, logos, documentos)
export function mediaUrl(ruta) {
  return ruta ? `${API_URL}/media/${ruta}` : null
}

// Lee un archivo del equipo como base64 (los archivos viajan dentro del JSON)
export function leerBase64(archivo) {
  return new Promise((resolve, reject) => {
    const lector = new FileReader()
    lector.onload = () => resolve(String(lector.result).split(',')[1])
    lector.onerror = () => reject(new Error('No se pudo leer el archivo.'))
    lector.readAsDataURL(archivo)
  })
}
