// Almacén local de la caja en IndexedDB (09-caja §9.14, 15-arquitectura 15.5), sin librerías.
// - "datos": copia del contexto del puesto, del catálogo de la sede y de los números reservados, para abrir la caja sin internet.
// - "cola": ventas hechas sin conexión, con su llave de idempotencia, en el orden en que se hicieron.
// Nunca guarda datos de fórmulas (dato sensible): la caja no vende productos con fórmula sin conexión.
const NOMBRE = 'cloudfarma-caja'
const VERSION = 1
let abierta = null

function abrir() {
  if (abierta) return abierta
  abierta = new Promise((resolver, rechazar) => {
    if (typeof indexedDB === 'undefined') return rechazar(new Error('Este navegador no permite trabajar sin conexión.'))
    const pedido = indexedDB.open(NOMBRE, VERSION)
    pedido.onupgradeneeded = () => {
      const db = pedido.result
      if (!db.objectStoreNames.contains('datos')) db.createObjectStore('datos')
      if (!db.objectStoreNames.contains('cola')) db.createObjectStore('cola', { keyPath: 'id' })
    }
    pedido.onsuccess = () => resolver(pedido.result)
    pedido.onerror = () => {
      abierta = null
      rechazar(pedido.error)
    }
  })
  return abierta
}

function operar(almacen, modo, accion) {
  return abrir().then((db) => new Promise((resolver, rechazar) => {
    const tx = db.transaction(almacen, modo)
    const pedido = accion(tx.objectStore(almacen))
    tx.oncomplete = () => resolver(pedido?.result)
    tx.onerror = () => rechazar(tx.error)
    tx.onabort = () => rechazar(tx.error)
  }))
}

// Los datos se guardan por usuario y terminal: otro cajero en el mismo equipo no ve ni envía lo ajeno
export function leer(clave) {
  return operar('datos', 'readonly', (s) => s.get(clave)).catch(() => undefined)
}

export function guardar(clave, valor) {
  // Se guarda una copia simple (sin proxies de Vue)
  return operar('datos', 'readwrite', (s) => s.put(JSON.parse(JSON.stringify(valor)), clave)).catch(() => undefined)
}

export function colaAgregar(item) {
  return operar('cola', 'readwrite', (s) => s.put(JSON.parse(JSON.stringify(item))))
}

export async function colaListar(usuarioId) {
  const todos = (await operar('cola', 'readonly', (s) => s.getAll()).catch(() => [])) || []
  return todos.filter((x) => !usuarioId || x.usuario_id === usuarioId).sort((a, b) => a.orden - b.orden)
}

export function colaQuitar(id) {
  return operar('cola', 'readwrite', (s) => s.delete(id))
}

export function colaActualizar(item) {
  return operar('cola', 'readwrite', (s) => s.put(JSON.parse(JSON.stringify(item))))
}
