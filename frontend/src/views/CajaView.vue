<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useCajaStore } from '@/stores/caja'
import { useToastStore } from '@/stores/toast'
import { formatMoney } from '@/utils/format'
import { crearLector } from '@/utils/escaner'
import { pitidoOk, pitidoError } from '@/utils/sonido'
import { imprimirTiquete } from '@/utils/tiquete'
import { primeraPantalla } from '@/router'
import CatalogoCaja from '@/components/caja/CatalogoCaja.vue'
import DetalleProducto from '@/components/caja/DetalleProducto.vue'
import VentaActual from '@/components/caja/VentaActual.vue'
import CobroDialog from '@/components/caja/CobroDialog.vue'
import TurnoDialogs from '@/components/caja/TurnoDialogs.vue'
import EsperaDialog from '@/components/caja/EsperaDialog.vue'
import LoteDialog from '@/components/caja/LoteDialog.vue'
import QrDialog from '@/components/caja/QrDialog.vue'
import EquivalentesDialog from '@/components/caja/EquivalentesDialog.vue'
import ClienteDialog from '@/components/caja/ClienteDialog.vue'
import DescuentoDialog from '@/components/caja/DescuentoDialog.vue'
import CodigoNoEncontradoDialog from '@/components/caja/CodigoNoEncontradoDialog.vue'
import FormulaDialog from '@/components/caja/FormulaDialog.vue'
import CierreTurnoDialog from '@/components/CierreTurnoDialog.vue'
import DevolucionDialog from '@/components/caja/DevolucionDialog.vue'
import { imprimirDevolucion } from '@/utils/tiquete'
import { postData } from '@/services/api'
import AppModal from '@/components/AppModal.vue'
import { terminalGuardada, useAuthStore } from '@/stores/auth'
import TecladoNumerico from '@/components/caja/TecladoNumerico.vue'
import CamaraDialog from '@/components/caja/CamaraDialog.vue'
import AbonoDialog from '@/components/creditos/AbonoDialog.vue'
import RegistrarGastoDialog from '@/components/gastos/RegistrarGastoDialog.vue'
import DescuentoTotalDialog from '@/components/caja/DescuentoTotalDialog.vue'
import { NOMBRES_CAMPO } from '@/utils/clientes'

// Pantalla de caja de escritorio (09-caja §9.1, bocetos 01 a 03 y 05). Todo se puede hacer sin mouse (§9.6).
const caja = useCajaStore()
const toast = useToastStore()
const router = useRouter()

const catalogo = ref(null)
const vistaProducto = ref(null)
const cobro = ref(false)
const turno = ref(null) // abrir | movimiento | cajon
const espera = ref(null) // poner | lista
const loteDe = ref(-1)
const qr = ref(null)
const equivalentesDe = ref(null)
const clienteAbierto = ref(false)
const clienteAviso = ref('')
const volverACobro = ref(false)
const descuentoDe = ref(-1)
const descuentoTotal = ref(false)
const gasto = ref(false) // gasto pagado con el efectivo del turno (RN-GAS-01)
const codigoPendiente = ref(null)
const formula = ref(null) // { inicial, desdeCobro }
const cierre = ref(false)
const devolucion = ref(false)
const devolucionRef = ref(null)
const lectorVisto = ref(false)
const verCola = ref(false)
// Caja en tablet (09-caja §9.15, boceto 04): la terminal es tablet o la pantalla es táctil y angosta
const tactil = typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse) and (max-width: 1366px)').matches
const esTablet = computed(() => ctx.value?.terminal?.tipo === 'tablet' || tactil)
const panelDetalle = ref(false)
const masOpciones = ref(false)
const lineaTeclado = ref(-1)
const camara = ref(false)

function abrirDetalle(producto) {
  vistaProducto.value = producto
  panelDetalle.value = true
}

function agregarDesdePanel(presentacion) {
  const r = caja.agregarConPrefijo(vistaProducto.value, presentacion, { cantidad: null, tipo: null })
  resultado(r)
  if (r.ok) panelDetalle.value = false
}

function aceptarTeclado(n) {
  const i = lineaTeclado.value
  lineaTeclado.value = -1
  if (i >= 0) resultado(caja.cambiarCantidad(i, n), { silencioOk: true })
}

function opcion(accion) {
  masOpciones.value = false
  accion()
}

function codigoCamara(codigo) {
  camara.value = false
  resultado(caja.escanear(codigo))
}
// Conexión y ventas por sincronizar (09-caja §9.2): "Sin conexión · 3 ventas por sincronizar"
const conexion = computed(() => {
  const pendientes = caja.cola.filter((x) => x.estado !== 'error').length
  const errores = caja.colaErrores.length
  if (errores) return { clase: 'alerta', texto: `${errores} venta${errores !== 1 ? 's' : ''} sin sincronizar` }
  if (!caja.enLinea) return { clase: 'caida', texto: `Sin conexión${pendientes ? ` · ${pendientes} venta${pendientes !== 1 ? 's' : ''} por sincronizar` : ''}` }
  if (pendientes) return { clase: 'caida', texto: `Sincronizando ${pendientes} venta${pendientes !== 1 ? 's' : ''}…` }
  return { clase: '', texto: 'En línea' }
})

const ctx = computed(() => caja.contexto)

// Terminal emparejada con la huella del equipo: si se canceló al ingresar, se puede verificar desde aquí
const conLlave = terminalGuardada()?.metodo === 'webauthn'
async function verificarEquipo() {
  if (await useAuthStore().verificarTerminal()) await caja.recargarContexto()
  else toast.error('No se verificó el equipo. Intenta de nuevo con la huella o el PIN.')
}
// Documentos sin transmitir a la DIAN y tiempo restante del más antiguo (F2-00 §6.2, solo en modos con DIAN)
const contingencia = computed(() => ctx.value?.facturacion?.contingencia)
const contextoTexto = computed(() => {
  if (!ctx.value) return ''
  // En tablet se nombra la tablet (boceto 04: "Tablet 2 · Sede Centro · Laura")
  const puesto = esTablet.value ? ctx.value.terminal.nombre || ctx.value.caja?.nombre : ctx.value.caja?.nombre || ctx.value.terminal.nombre
  const partes = [puesto || 'Sin caja', ctx.value.sede?.nombre]
  if (ctx.value.turno?.en_esta_caja) partes.push(`Turno de ${ctx.value.usuario.nombre.split(' ')[0]}`)
  return partes.filter(Boolean).join(' · ')
})

function enfocar() {
  nextTick(() => catalogo.value?.enfocar())
}

function hayVentana() {
  return Boolean(document.querySelector('dialog[open]'))
}

function resultado(r, { silencioOk = false } = {}) {
  if (!r) return
  if (r.consultado) {
    mostrarConsulta(r.consultado)
    return
  }
  if (r.aviso) toast.info(r.aviso)
  if (r.ok) {
    if (!silencioOk) pitidoOk()
  } else {
    pitidoError()
    if (r.mensaje) toast.show(r.mensaje, 'error', 4500)
  }
}

function ver(producto) {
  vistaProducto.value = producto
}

// F3 (F2-01 §0.2): el producto se muestra en el detalle con sus precios y no entra a la venta
function mostrarConsulta(producto) {
  vistaProducto.value = producto
  pitidoOk()
  toast.info(`${producto.nombre}: ${producto.presentaciones.map((p) => `${p.nombre} ${formatMoney(caja.precioDe(p))}`).join(' · ')}`, 6000)
  enfocar()
}

// ---------- Lector de códigos ----------

const lector = crearLector({
  buscador: () => catalogo.value?.buscador,
  alEscanear(codigo, info) {
    lectorVisto.value = true
    if (devolucion.value) {
      devolucionRef.value?.recibirCodigo(codigo)
      return
    }
    if (hayVentana() && !info.desdeBuscador) {
      // Escaneo con una ventana abierta (p. ej. el cobro): no se pierde, va a la venta
      const r = caja.escanear(codigo)
      resultado(r)
      if (r.ok) toast.info(`Se agregó ${caja.detalle[caja.seleccion]?.producto.nombre} a la venta.`)
      return
    }
    catalogo.value?.escaneado(codigo, info)
  },
})

// ---------- Acciones ----------

function onCobrar() {
  if (hayVentana()) return
  if (!caja.detalle.length) return resultado({ ok: false, mensaje: 'Agregue al menos un producto para cobrar.' })
  if (!ctx.value?.terminal.autorizada) return resultado({ ok: false, mensaje: 'Este equipo no está autorizado como caja. Pida al administrador que lo empareje.' })
  if (!caja.turnoListo) {
    resultado({ ok: false, mensaje: 'Abra el turno para empezar a vender.' })
    if (!ctx.value?.turno && !ctx.value?.caja?.ocupada_por && ctx.value?.caja) turno.value = 'abrir'
    return
  }
  const problema = caja.detalle.find((l) => l.error || l.faltan > 0)
  if (problema) return resultado({ ok: false, mensaje: `Revise la línea de ${problema.producto.nombre}: ${problema.error || 'no alcanza la existencia'}.` })
  // Fórmula y controlados: F8 abre primero la ventana de la fórmula (F2-01 §4.1)
  if (caja.formulaPendiente.length) {
    formula.value = { inicial: null, desdeCobro: true }
    return
  }
  // Factura electrónica: antes del cobro se piden los datos del adquirente (F2-00 §3.2, F2-01 §11)
  if (caja.faltanCliente.length) {
    pitidoError()
    abrirCliente(`Para la factura electrónica faltan: ${caja.faltanCliente.map((c) => NOMBRES_CAMPO[c]).join(', ')}.`, true)
    return
  }
  cobro.value = true
}

function abrirCliente(aviso = '', luegoCobrar = false) {
  if (!ctx.value) return
  clienteAviso.value = aviso
  volverACobro.value = luegoCobrar
  clienteAbierto.value = true
}

function desdeCobroACliente() {
  cobro.value = false
  abrirCliente('', true)
}

function onClienteAsignado({ ficha, cambiadas }) {
  clienteAbierto.value = false
  if (ficha) toast.success(`Cliente: ${ficha.nombre}${cambiadas ? ` · ${cambiadas} línea${cambiadas > 1 ? 's' : ''} con precio de su lista` : ''}`)
  else toast.info('La venta queda a nombre de Consumidor final.')
  const seguir = volverACobro.value
  volverACobro.value = false
  if (seguir && !caja.faltanCliente.length) setTimeout(onCobrar, 0)
  else enfocar()
}

function cerrarCliente() {
  clienteAbierto.value = false
  volverACobro.value = false
  enfocar()
}

function onFormulaGuardada() {
  const seguir = formula.value?.desdeCobro
  formula.value = null
  toast.success('Fórmula registrada. Se guarda con la venta al cobrar.')
  if (seguir) setTimeout(onCobrar, 0)
  else enfocar()
}

// Abono a crédito desde la caja (F3 tarea 3.5): el dinero entra al turno abierto y cuadra en el arqueo
const abono = ref(null)
const puedeAbonar = computed(() => Boolean(caja.auth.permisos['creditos.abonar']))
const puedeGasto = computed(() => Boolean(caja.auth.permisos['gastos.registrar']))

async function abrirAbono() {
  if (!caja.turnoListo) return resultado({ ok: false, mensaje: 'Abra el turno para recibir abonos.' })
  if (!caja.enLinea) return resultado({ ok: false, mensaje: 'Sin conexión no se reciben abonos.' })
  if (!caja.cliente) return resultado({ ok: false, mensaje: 'Identifique al cliente (F4) para recibir su abono.' })
  try {
    const r = await postData('/credito/de_cliente', { cliente_id: caja.cliente.id })
    if (!r.creditos.length) return resultado({ ok: false, mensaje: `${r.nombre} no tiene créditos con saldo.` })
    abono.value = { cliente: `${r.nombre} · debe ${formatMoney(r.usado)}`, creditos: r.creditos }
  } catch (e) {
    resultado({ ok: false, mensaje: e.message })
  }
}

function onAbonoHecho(r) {
  pitidoOk()
  toast.success(`Abono de ${formatMoney(r.valor)} registrado. Saldo: ${formatMoney(r.saldo)}.`)
  caja.recargarContexto().catch(() => {})
}

function abrirDevolucion() {
  if (!caja.turnoListo) return resultado({ ok: false, mensaje: 'Abra el turno para hacer devoluciones.' })
  devolucion.value = true
}

async function onDevolucionHecha(r) {
  devolucion.value = false
  pitidoOk()
  const doc = r.documento
  toast.success(`${r.estado_venta === 'anulada' ? 'Venta anulada' : 'Devolución registrada'} · ${doc.nombre}${doc.numero ? ` ${doc.numero}` : ''} · `
    + `Devolver ${r.reembolsos.map((x) => `${formatMoney(x.valor)} en ${x.nombre}`).join(' y ')}`)
  enfocar()
  caja.recargarCatalogo().catch(() => {})
  caja.recargarContexto().catch(() => {})
  try {
    imprimirDevolucion(await postData('/devolucion/comprobante', { devolucion_id: r.devolucion_id }), enfocar)
  } catch {
    toast.error('No se pudo imprimir el comprobante de la devolución.')
  }
}

function onCodigoAgregado(codigo) {
  codigoPendiente.value = null
  caja.noEncontrado = null
  resultado(caja.escanear(codigo))
  vistaProducto.value = caja.detalle[caja.seleccion]?.producto || vistaProducto.value
  enfocar()
}

async function onFinalizado({ venta, canal, destino }) {
  cobro.value = false
  pitidoOk()
  const doc = venta.documento
  vistaProducto.value = null
  enfocar()
  if (venta.sin_conexion) {
    // La venta quedó en la cola del navegador: se imprime con lo que hay aquí (el QR del servidor no existe todavía)
    toast.success(`Venta guardada sin conexión${doc.numero ? ` · ${doc.nombre} ${doc.numero}` : ''}${venta.cambio ? ` · Cambio ${formatMoney(venta.cambio)}` : ''}. Se sincroniza al volver el internet.`)
    if (canal !== 'ninguno') imprimirTiquete(venta.local, enfocar)
    return
  }
  toast.success(`Venta registrada · ${doc.nombre}${doc.numero ? ` ${doc.numero}` : ''}${venta.cambio ? ` · Cambio ${formatMoney(venta.cambio)}` : ''}`)
  if (canal === 'impreso') {
    try {
      imprimirTiquete(await caja.comprobante(venta.venta_id), enfocar)
    } catch {
      toast.error('No se pudo imprimir: use Ctrl+R para reimprimir.')
    }
  } else if (canal === 'qr') {
    qr.value = venta
  } else if (canal === 'whatsapp') {
    const texto = `Hola. Gracias por su compra. Este es su comprobante: ${venta.enlace}`
    window.open(`https://wa.me/57${destino}?text=${encodeURIComponent(texto)}`, '_blank', 'noopener')
  } else if (canal === 'correo') {
    toast.info(`El comprobante se envía a ${destino}.`)
  }
}

async function reimprimir() {
  try {
    imprimirTiquete(await caja.ultimo(), enfocar)
    toast.success('Reimprimiendo el último comprobante.')
  } catch (e) {
    resultado({ ok: false, mensaje: e.message })
  }
}

function onEspera() {
  if (!ctx.value?.caja) return resultado({ ok: false, mensaje: 'Esta terminal no tiene caja asignada.' })
  espera.value = caja.lineas.length ? 'poner' : 'lista'
}

function moverLinea(paso) {
  if (!caja.lineas.length) return
  const i = Math.max(0, Math.min(caja.lineas.length - 1, (caja.seleccion < 0 ? caja.lineas.length : caja.seleccion) + paso))
  caja.seleccion = i
  vistaProducto.value = caja.detalle[i]?.producto || vistaProducto.value
}

function cantidadLinea(delta) {
  const i = caja.seleccion
  if (i < 0) return
  resultado(caja.cambiarCantidad(i, caja.lineas[i].cantidad + delta), { silencioOk: true })
}

function presentacionLinea(j) {
  const l = caja.detalle[caja.seleccion]
  const pr = l?.producto.presentaciones[j]
  if (!pr) return
  resultado(caja.cambiarPresentacion(caja.seleccion, pr.id), { silencioOk: true })
}

function agregarEquivalente(producto) {
  equivalentesDe.value = null
  const r = caja.agregarConPrefijo(producto, null, { cantidad: null, tipo: null })
  resultado(r)
  if (r.ok) vistaProducto.value = producto
  enfocar()
}

function salir() {
  caja.respaldar()
  const destino = primeraPantalla(caja.auth)
  router.push(destino.name === 'caja' ? { name: 'inicio' } : destino)
}

function cerrarVentana(setter) {
  setter()
  enfocar()
}

// ---------- Atajos (F2-01 §0.2) ----------

function onKeydown(e) {
  if (hayVentana()) return
  const buscadorVacio = !catalogo.value?.texto
  if (e.ctrlKey && !e.altKey) {
    const k = e.key.toLowerCase()
    if (k === 'r') { e.preventDefault(); reimprimir() }
    if (k === 'd') { e.preventDefault(); abrirDevolucion() }
    if (k === 'l') { e.preventDefault(); if (caja.seleccion >= 0) loteDe.value = caja.seleccion }
    return
  }
  switch (e.key) {
    case 'F2': e.preventDefault(); enfocar(); break
    case 'F3': e.preventDefault(); caja.consulta = true; toast.info('Consultar precio: escanee o busque el producto; no se agrega a la venta.'); enfocar(); break
    case 'F4': e.preventDefault(); abrirCliente(); break
    case 'F6': e.preventDefault(); onEspera(); break
    case 'F8': e.preventDefault(); onCobrar(); break
    case 'Delete':
      if (buscadorVacio && caja.seleccion >= 0) { e.preventDefault(); caja.quitar(caja.seleccion); enfocar() }
      break
    case 'Escape':
      if (buscadorVacio) { e.preventDefault(); salir() }
      break
    default:
  }
}

// ---------- Ciclo de vida ----------

let refresco = null
function onOnline() { caja.alCambiarConexion(true) }
function onOffline() { caja.alCambiarConexion(false) }
// Cada 15 s: si hay ventas en cola se intenta enviarlas; si se cayó el servidor (aunque el equipo diga que hay red) se prueba volver
let pulso = null
async function revisarConexion() {
  if (caja.cola.some((x) => x.estado !== 'error')) {
    caja.sincronizar()
  } else if (!caja.enLinea) {
    try {
      if (!caja.auth.token && !(await caja.auth.renovar())) return
      await caja.recargarContexto()
      caja.alCambiarConexion(true)
    } catch {
      // Sigue sin conexión
    }
  }
}
// Al cerrarse cualquier ventana el navegador devuelve el foco al botón que la abrió: la caja lo lleva al buscador (F2-01 §0.3)
function onCierreVentana() {
  setTimeout(() => { if (!hayVentana()) enfocar() }, 0)
}
function onVisible() {
  if (document.visibilityState === 'visible') caja.recargarCatalogo().catch(() => {})
}

// Teclado en pantalla (F4-01 tarea 6.3): Chrome en Android achica la ventana (interactive-widget=resizes-content); Safari en iPad
// solo achica la parte visible, así que se mide lo que tapa el teclado y las ventanas suben por encima. El campo con el foco
// se desplaza a la vista para que el cobro no quede debajo del teclado.
// Las áreas de toque de 44 px (main.css) valen también para las ventanas globales, como la del supervisor
watch(esTablet, (v) => document.documentElement.classList.toggle('modo-tablet', v), { immediate: true })

function ajustarTeclado() {
  const vv = window.visualViewport
  const tapa = vv ? Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop)) : 0
  document.documentElement.style.setProperty('--teclado', `${tapa}px`)
  const el = document.activeElement
  if (el?.matches?.('input, textarea, select') && el.closest('dialog')) requestAnimationFrame(() => el.scrollIntoView({ block: 'nearest' }))
}

onMounted(async () => {
  lector.iniciar()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', ajustarTeclado)
  window.visualViewport?.addEventListener('resize', ajustarTeclado)
  window.addEventListener('online', onOnline)
  window.addEventListener('offline', onOffline)
  document.addEventListener('visibilitychange', onVisible)
  document.addEventListener('close', onCierreVentana, true)
  try {
    await caja.cargar()
  } catch (e) {
    toast.error(e.message)
  }
  if (caja.lineas.length) {
    toast.info('Se recuperó la venta que estaba en curso.')
    vistaProducto.value = caja.detalle.at(-1)?.producto || null
  }
  // Sincronización en segundo plano del catálogo (precios y existencias de la sede)
  refresco = setInterval(() => {
    if (!caja.enLinea) return
    caja.recargarCatalogo().catch(() => {})
    caja.recargarContexto().catch(() => {})
  }, 180000)
  pulso = setInterval(revisarConexion, 15000)
  enfocar()
})

onBeforeUnmount(() => {
  lector.detener()
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', ajustarTeclado)
  window.visualViewport?.removeEventListener('resize', ajustarTeclado)
  document.documentElement.style.removeProperty('--teclado')
  document.documentElement.classList.remove('modo-tablet')
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  document.removeEventListener('visibilitychange', onVisible)
  document.removeEventListener('close', onCierreVentana, true)
  clearInterval(refresco)
  clearInterval(pulso)
})
</script>

<template>
  <div class="pantalla-caja" :class="{ tablet: esTablet }">
    <header class="barra">
      <strong class="marca">CloudFarma</strong>
      <span class="contexto">{{ contextoTexto }}</span>
      <button v-if="ctx && !ctx.terminal.autorizada && conLlave" type="button" class="pildora" @click="verificarEquipo">Verificar este equipo</button>
      <span class="pildora" :class="ctx?.terminal.autorizada ? 'borde' : 'alerta'">{{ ctx ? (ctx.terminal.autorizada ? 'Terminal autorizada' : 'Terminal no autorizada') : '…' }}</span>
      <span class="pildora" :class="lectorVisto ? 'menta' : 'borde'" :title="lectorVisto ? 'Se detectó el lector de códigos' : 'Aún no se ha escaneado en esta sesión'">
        {{ lectorVisto ? 'Lector listo' : 'Lector: esperando escaneo' }}
      </span>
      <button type="button" class="pildora conexion" :class="conexion.clase" data-prueba="conexion" @click="verCola = caja.cola.length > 0">
        <i aria-hidden="true" />{{ conexion.texto }}
      </button>
      <span v-if="contingencia?.documentos" class="pildora" :class="contingencia.alarma ? 'alerta' : 'aviso'" data-prueba="contingencia"
            :title="'Documentos que aún no llegan a la DIAN. Se reenvían solos.'">
        Contingencia · {{ contingencia.documentos }} doc.<template v-if="contingencia.horas_restantes != null"> · {{ Math.max(0, Math.floor(contingencia.horas_restantes)) }} h</template>
      </span>
      <span class="espacio" />
      <template v-if="esTablet">
        <button type="button" class="boton-barra grande" :disabled="!ctx?.caja" @click="espera = 'lista'">{{ ctx?.en_espera || 0 }} en espera</button>
        <div class="mas">
          <button type="button" class="boton-barra grande" aria-label="Más opciones" :aria-expanded="masOpciones" @click="masOpciones = !masOpciones">⋯</button>
          <div v-if="masOpciones" class="menu-mas" role="menu">
            <button type="button" role="menuitem" @click="opcion(abrirCliente)">Cliente</button>
            <button type="button" role="menuitem" @click="opcion(() => { caja.consulta = true; toast.info('Consultar precio: toque o escanee el producto.') })">Consultar precio</button>
            <button type="button" role="menuitem" :disabled="!caja.turnoListo" @click="opcion(abrirDevolucion)">Devolución</button>
            <button v-if="puedeAbonar" type="button" role="menuitem" :disabled="!caja.turnoListo" @click="opcion(abrirAbono)">Abono a crédito</button>
            <button v-if="puedeGasto" type="button" role="menuitem" :disabled="!caja.turnoListo || !caja.enLinea" @click="opcion(() => (gasto = true))">Registrar gasto</button>
            <button type="button" role="menuitem" @click="opcion(reimprimir)">Reimprimir último</button>
            <button type="button" role="menuitem" :disabled="!caja.turnoListo" @click="opcion(() => (turno = 'movimiento'))">Ingreso / retiro</button>
            <button type="button" role="menuitem" :disabled="!caja.turnoListo || caja.cola.length > 0" @click="opcion(() => (cierre = true))">Cerrar turno</button>
            <button type="button" role="menuitem" @click="opcion(salir)">Salir</button>
          </div>
        </div>
      </template>
      <template v-else>
      <button type="button" class="boton-barra" :disabled="!ctx?.caja" @click="espera = 'lista'">{{ ctx?.en_espera || 0 }} en espera (F6)</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="turno = 'movimiento'">Ingreso / retiro</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="turno = 'cajon'">Abrir cajón</button>
      <button v-if="puedeAbonar" type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="abrirAbono">Abono a crédito</button>
      <button v-if="puedeGasto" type="button" class="boton-barra" :disabled="!caja.turnoListo || !caja.enLinea" @click="gasto = true">Gasto</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo || caja.cola.length > 0" @click="cierre = true"
              :title="caja.cola.length ? 'Primero se sincronizan las ventas hechas sin conexión' : undefined">Cerrar turno</button>
      <button type="button" class="boton-barra" @click="salir">Salir (Esc)</button>
      </template>
    </header>

    <main class="area">
      <div class="zona-catalogo">
        <CatalogoCaja ref="catalogo" :tablet="esTablet" @resultado="resultado" @ver="ver" @mover-linea="moverLinea" @cantidad-linea="cantidadLinea"
                      @presentacion-linea="presentacionLinea" @resolver-codigo="codigoPendiente = $event" @detalle="abrirDetalle" @camara="camara = true" />
        <template v-if="esTablet && panelDetalle && vistaProducto">
          <div class="velo-detalle" @click="panelDetalle = false" />
          <DetalleProducto class="panel-detalle" tablet :producto="vistaProducto" :puede-elegir-lote="false"
                           @agregar="agregarDesdePanel" @cerrar="panelDetalle = false" @equivalentes="equivalentesDe = vistaProducto" />
        </template>
      </div>
      <DetalleProducto v-if="!esTablet" :producto="vistaProducto" :puede-elegir-lote="caja.seleccion >= 0 && caja.detalle[caja.seleccion]?.producto.id === vistaProducto?.id"
                       @elegir-lote="loteDe = caja.seleccion" @equivalentes="equivalentesDe = vistaProducto" />
      <VentaActual :tablet="esTablet" @resultado="resultado" @ver="ver" @cobrar="onCobrar" @espera="onEspera" @abrir-turno="turno = 'abrir'" @enfocar="enfocar"
                   @cliente="abrirCliente()" @descuento="descuentoDe = $event" @descuento-total="descuentoTotal = true" @formula="formula = { inicial: $event, desdeCobro: false }"
                   @teclado="lineaTeclado = $event" />
    </main>

    <footer v-if="!esTablet" class="atajos" aria-label="Atajos de teclado">
      <span><kbd>F2</kbd> Buscar</span>
      <span><kbd>F3</kbd> Consultar precio</span>
      <span><kbd>F4</kbd> Cliente</span>
      <span><kbd>F6</kbd> En espera</span>
      <span><kbd>F8</kbd> Cobrar</span>
      <span><kbd>F9</kbd> Efectivo exacto</span>
      <span><kbd>Supr</kbd> Quitar línea</span>
      <span><kbd>Ctrl+L</kbd> Lote</span>
      <span><kbd>Ctrl+R</kbd> Reimprimir</span>
      <span><kbd>Ctrl+D</kbd> Devolución</span>
      <span v-if="caja.consulta" class="modo-consulta">Consultando precio…</span>
    </footer>

    <TecladoNumerico v-if="lineaTeclado >= 0" :valor="lineaTeclado >= 0 ? caja.lineas[lineaTeclado]?.cantidad ?? null : null"
                     :titulo="lineaTeclado >= 0 ? `Cantidad · ${caja.detalle[lineaTeclado]?.producto.nombre || ''}` : ''"
                     @cerrar="lineaTeclado = -1" @aceptar="aceptarTeclado" />
    <CamaraDialog v-if="camara" :open="camara" @cerrar="camara = false" @codigo="codigoCamara" />
    <CobroDialog :tablet="esTablet" :open="cobro" @close="cerrarVentana(() => (cobro = false))" @finalizado="onFinalizado" @cliente="desdeCobroACliente" />
    <ClienteDialog :open="clienteAbierto" :aviso="clienteAviso" @cerrar="cerrarCliente" @asignado="onClienteAsignado" />
    <FormulaDialog :open="Boolean(formula)" :inicial="formula?.inicial" :desde-cobro="Boolean(formula?.desdeCobro)"
                   @cerrar="cerrarVentana(() => (formula = null))" @guardada="onFormulaGuardada" />
    <AppModal :open="verCola" title="Ventas hechas sin conexión" width="40rem" @close="cerrarVentana(() => (verCola = false))">
      <p class="muted">Se envían solas, en orden, cuando vuelve el internet. Una venta con problema se revisa aquí.</p>
      <ul class="lista-cola">
        <li v-for="v in caja.cola" :key="v.id">
          <span>{{ new Date(v.creado_en).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' }) }} · {{ formatMoney(v.total) }}</span>
          <span v-if="v.estado === 'error'" class="error-cola">{{ v.error }}</span>
          <span v-else class="muted">Por sincronizar</span>
          <button v-if="v.estado === 'error'" type="button" class="btn btn-secundario btn-sm" @click="caja.reintentarError(v)">Reintentar</button>
        </li>
      </ul>
    </AppModal>
    <CierreTurnoDialog :open="cierre" @cerrar="cerrarVentana(() => (cierre = false))" @cerrado="caja.recargarContexto()" />
    <DevolucionDialog ref="devolucionRef" :open="devolucion" @cerrar="cerrarVentana(() => (devolucion = false))" @hecha="onDevolucionHecha" />
    <DescuentoDialog :indice="descuentoDe" @cerrar="cerrarVentana(() => (descuentoDe = -1))" />
    <DescuentoTotalDialog :open="descuentoTotal" @cerrar="cerrarVentana(() => (descuentoTotal = false))" />
    <RegistrarGastoDialog :open="gasto" solo-caja @close="cerrarVentana(() => (gasto = false))" />
    <CodigoNoEncontradoDialog :codigo="codigoPendiente" @cerrar="cerrarVentana(() => (codigoPendiente = null))" @agregado="onCodigoAgregado" />
    <TurnoDialogs :modo="turno" @cerrar="cerrarVentana(() => (turno = null))" @hecho="cerrarVentana(() => (turno = null))" />
    <EsperaDialog :modo="espera" @cerrar="cerrarVentana(() => (espera = null))" @hecho="cerrarVentana(() => { espera = null; vistaProducto = caja.detalle.at(-1)?.producto || null })" />
    <LoteDialog :indice="loteDe" @cerrar="cerrarVentana(() => (loteDe = -1))" />
    <QrDialog :venta="qr" @cerrar="cerrarVentana(() => (qr = null))" />
    <EquivalentesDialog :producto="equivalentesDe" @cerrar="cerrarVentana(() => (equivalentesDe = null))" @agregar="agregarEquivalente" />
    <AbonoDialog v-if="abono" :creditos="abono.creditos" :cliente="abono.cliente" desde-caja
                 @cerrar="cerrarVentana(() => (abono = null))" @hecho="onAbonoHecho" />
  </div>
</template>

<style scoped>
.pantalla-caja {
  display: grid;
  grid-template-rows: 56px minmax(0, 1fr) 38px;
  height: 100dvh;
  background: var(--fondo);
}

.barra {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px 0 20px;
  background: var(--marca-oscuro);
  color: #fff;
  white-space: nowrap;
  overflow: hidden;
}

.marca {
  font: 700 19px var(--fuente-titulo);
}

.contexto {
  color: #B9D2CB;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pildora {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  border-radius: var(--radio-pildora);
  font-size: 12px;
  font-weight: 500;
}

.pildora.borde {
  border: 1px solid var(--borde-oscuro);
  color: var(--texto-sobre-oscuro);
}

.pildora.menta {
  background: var(--menta);
  color: var(--marca-oscuro);
  font-weight: 600;
}

.pildora.aviso {
  background: var(--ambar-fondo);
  color: var(--ambar);
  font-weight: 600;
}

.pildora.alerta {
  background: var(--rojo-fondo);
  color: var(--rojo);
  font-weight: 600;
}

.conexion {
  border: 1px solid var(--borde-oscuro);
  color: var(--texto-sobre-oscuro);
}

.conexion i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--menta);
}

.conexion.caida {
  background: var(--ambar-fondo);
  color: var(--ambar);
}

button.pildora {
  border: 1px solid var(--borde-oscuro);
  background: transparent;
  color: var(--texto-sobre-oscuro);
  font-family: var(--fuente);
  cursor: pointer;
}

.conexion.alerta {
  background: var(--rojo-fondo);
  color: var(--rojo);
}

.lista-cola {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.lista-cola li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--divisor);
}

.error-cola {
  flex: 1;
  color: var(--rojo-texto);
  font-size: 13px;
}

.conexion.caida i {
  background: #C77700;
}

.espacio {
  flex: 1;
}

.boton-barra {
  min-height: 36px;
  padding: 0 12px;
  border: 1px solid var(--borde-oscuro);
  border-radius: 10px;
  background: transparent;
  color: var(--texto-sobre-oscuro);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.boton-barra:hover:not(:disabled) {
  background: var(--marca-medio);
}

.boton-barra:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.area {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px 500px;
  gap: 14px;
  min-height: 0;
  padding: 14px 16px;
}

.area > * {
  min-height: 0;
}

.zona-catalogo {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.zona-catalogo > :first-child {
  flex: 1;
  min-height: 0;
}

.barra :focus-visible {
  outline-color: var(--menta);
  outline-offset: -3px;
}

/* ---------- Tablet (09-caja §9.15, boceto 04) ---------- */
.pantalla-caja.tablet {
  grid-template-rows: 64px minmax(0, 1fr);
}

.pantalla-caja.tablet .area {
  grid-template-columns: minmax(0, 1fr) 440px;
}

.boton-barra.grande {
  min-height: 48px;
  min-width: 48px;
  font-size: 16px;
}

.mas {
  position: relative;
}

.menu-mas {
  position: absolute;
  top: 54px;
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  min-width: 220px;
  padding: 8px;
  border-radius: 14px;
  background: var(--superficie);
  box-shadow: 0 16px 40px rgba(15, 42, 36, 0.25);
}

.menu-mas button {
  min-height: 48px;
  padding: 0 14px;
  border: 0;
  border-radius: 10px;
  background: none;
  font: 500 16px var(--fuente);
  text-align: left;
  cursor: pointer;
}

.menu-mas button:disabled {
  opacity: 0.45;
}

.velo-detalle {
  position: absolute;
  inset: -14px -16px -14px -16px;
  z-index: 40;
  background: rgba(15, 42, 36, 0.35);
}

.panel-detalle {
  position: absolute;
  top: -14px;
  right: -14px;
  bottom: -14px;
  z-index: 41;
  width: 384px;
  background: var(--superficie);
  border-radius: 0;
  box-shadow: -12px 0 30px rgba(15, 42, 36, 0.2);
  animation: entrar 0.18s ease-out;
}

@keyframes entrar {
  from { transform: translateX(40px); opacity: 0; }
  to { transform: none; opacity: 1; }
}

/* En tablet las ventanas suben desde abajo */
.pantalla-caja.tablet :deep(dialog[open]) {
  margin: auto auto var(--teclado, 0px);
  max-height: calc(92dvh - var(--teclado, 0px));
  border-radius: 18px 18px 0 0;
}

.atajos {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 0 20px;
  border-top: 1px solid var(--borde);
  background: var(--superficie);
  color: var(--texto-secundario);
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
}

.modo-consulta {
  margin-left: auto;
  color: var(--azul);
  font-weight: 600;
}

@media (max-width: 1360px) {
  .area {
    grid-template-columns: minmax(0, 1fr) 280px 440px;
  }
}
</style>
