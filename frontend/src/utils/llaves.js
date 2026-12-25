// Llaves de acceso del navegador (WebAuthn): huella, rostro o PIN del equipo, o una llave USB (F4-01 tarea 7.1).
// La conversión a base64url se hace a mano: no todos los navegadores traen parseCreationOptionsFromJSON.
const aBytes = (t) => Uint8Array.from(atob(t.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))
const aTexto = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const esIp = () => /^[\d.]+$|:/.test(location.hostname.replace(/^\[|\]$/g, ''))

// Solo con HTTPS (o localhost) y con un dominio: sobre una IP de la red no existen
export function llavesDisponibles() {
  return window.isSecureContext && typeof window.PublicKeyCredential === 'function' && !esIp()
}

// ¿Este equipo tiene Windows Hello, huella o rostro?
export async function llaveDelEquipo() {
  if (!llavesDisponibles()) return false
  return PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().catch(() => false)
}

function traducir(error) {
  const textos = {
    NotAllowedError: 'No se usó la llave: se canceló o se acabó el tiempo.',
    InvalidStateError: 'Esa llave ya está registrada.',
    SecurityError: 'Las llaves de acceso no funcionan en esta dirección.',
  }
  return new Error(textos[error.name] || 'Este equipo no pudo usar la llave de acceso.')
}

export async function crearLlave(opciones) {
  try {
    const c = await navigator.credentials.create({
      publicKey: {
        ...opciones, challenge: aBytes(opciones.challenge), user: { ...opciones.user, id: aBytes(opciones.user.id) },
        excludeCredentials: (opciones.excludeCredentials || []).map((x) => ({ ...x, id: aBytes(x.id) })),
      },
    })
    return { id: c.id, rawId: aTexto(c.rawId), type: c.type,
      response: { clientDataJSON: aTexto(c.response.clientDataJSON), attestationObject: aTexto(c.response.attestationObject) } }
  } catch (error) {
    throw traducir(error)
  }
}

export async function usarLlave(opciones) {
  try {
    const c = await navigator.credentials.get({
      publicKey: { ...opciones, challenge: aBytes(opciones.challenge), allowCredentials: (opciones.allowCredentials || []).map((x) => ({ ...x, id: aBytes(x.id) })) },
    })
    return { id: c.id, rawId: aTexto(c.rawId), type: c.type,
      response: { clientDataJSON: aTexto(c.response.clientDataJSON), authenticatorData: aTexto(c.response.authenticatorData), signature: aTexto(c.response.signature) } }
  } catch (error) {
    throw traducir(error)
  }
}
