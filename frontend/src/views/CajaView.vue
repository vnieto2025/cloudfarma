<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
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
const codigoPendiente = ref(null)
const formula = ref(null) // { inicial, desdeCobro }
const cierre = ref(false)
const devolucion = ref(false)
const devolucionRef = ref(null)
const lectorVisto = ref(false)
const enLinea = ref(navigator.onLine)

const ctx = computed(() => caja.contexto)
// Documentos sin transmitir a la DIAN y tiempo restante del más antiguo (F2-00 §6.2, solo en modos con DIAN)
const contingencia = computed(() => ctx.value?.facturacion?.contingencia)
const contextoTexto = computed(() => {
  if (!ctx.value) return ''
  const partes = [ctx.value.caja?.nombre || ctx.value.terminal.nombre || 'Sin caja', ctx.value.sede?.nombre]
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
  toast.success(`Venta registrada · ${doc.nombre}${doc.numero ? ` ${doc.numero}` : ''}${venta.cambio ? ` · Cambio ${formatMoney(venta.cambio)}` : ''}`)
  vistaProducto.value = null
  enfocar()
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
function onOnline() { enLinea.value = true }
function onOffline() { enLinea.value = false }
// Al cerrarse cualquier ventana el navegador devuelve el foco al botón que la abrió: la caja lo lleva al buscador (F2-01 §0.3)
function onCierreVentana() {
  setTimeout(() => { if (!hayVentana()) enfocar() }, 0)
}
function onVisible() {
  if (document.visibilityState === 'visible') caja.recargarCatalogo().catch(() => {})
}

onMounted(async () => {
  lector.iniciar()
  window.addEventListener('keydown', onKeydown)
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
    caja.recargarCatalogo().catch(() => {})
    caja.recargarContexto().catch(() => {})
  }, 180000)
  enfocar()
})

onBeforeUnmount(() => {
  lector.detener()
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  document.removeEventListener('visibilitychange', onVisible)
  document.removeEventListener('close', onCierreVentana, true)
  clearInterval(refresco)
})
</script>

<template>
  <div class="pantalla-caja">
    <header class="barra">
      <strong class="marca">CloudFarma</strong>
      <span class="contexto">{{ contextoTexto }}</span>
      <span class="pildora" :class="ctx?.terminal.autorizada ? 'borde' : 'alerta'">{{ ctx ? (ctx.terminal.autorizada ? 'Terminal autorizada' : 'Terminal no autorizada') : '…' }}</span>
      <span class="pildora" :class="lectorVisto ? 'menta' : 'borde'" :title="lectorVisto ? 'Se detectó el lector de códigos' : 'Aún no se ha escaneado en esta sesión'">
        {{ lectorVisto ? 'Lector listo' : 'Lector: esperando escaneo' }}
      </span>
      <span class="pildora conexion" :class="{ caida: !enLinea }"><i aria-hidden="true" />{{ enLinea ? 'En línea' : 'Sin conexión' }}</span>
      <span v-if="contingencia?.documentos" class="pildora" :class="contingencia.alarma ? 'alerta' : 'aviso'" data-prueba="contingencia"
            :title="'Documentos que aún no llegan a la DIAN. Se reenvían solos.'">
        Contingencia · {{ contingencia.documentos }} doc.<template v-if="contingencia.horas_restantes != null"> · {{ Math.max(0, Math.floor(contingencia.horas_restantes)) }} h</template>
      </span>
      <span class="espacio" />
      <button type="button" class="boton-barra" :disabled="!ctx?.caja" @click="espera = 'lista'">{{ ctx?.en_espera || 0 }} en espera (F6)</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="turno = 'movimiento'">Ingreso / retiro</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="turno = 'cajon'">Abrir cajón</button>
      <button type="button" class="boton-barra" :disabled="!caja.turnoListo" @click="cierre = true">Cerrar turno</button>
      <button type="button" class="boton-barra" @click="salir">Salir (Esc)</button>
    </header>

    <main class="area">
      <CatalogoCaja ref="catalogo" @resultado="resultado" @ver="ver" @mover-linea="moverLinea" @cantidad-linea="cantidadLinea"
                    @presentacion-linea="presentacionLinea" @resolver-codigo="codigoPendiente = $event" />
      <DetalleProducto :producto="vistaProducto" :puede-elegir-lote="caja.seleccion >= 0 && caja.detalle[caja.seleccion]?.producto.id === vistaProducto?.id"
                       @elegir-lote="loteDe = caja.seleccion" @equivalentes="equivalentesDe = vistaProducto" />
      <VentaActual @resultado="resultado" @ver="ver" @cobrar="onCobrar" @espera="onEspera" @abrir-turno="turno = 'abrir'" @enfocar="enfocar"
                   @cliente="abrirCliente()" @descuento="descuentoDe = $event" @formula="formula = { inicial: $event, desdeCobro: false }" />
    </main>

    <footer class="atajos" aria-label="Atajos de teclado">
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

    <CobroDialog :open="cobro" @close="cerrarVentana(() => (cobro = false))" @finalizado="onFinalizado" @cliente="desdeCobroACliente" />
    <ClienteDialog :open="clienteAbierto" :aviso="clienteAviso" @cerrar="cerrarCliente" @asignado="onClienteAsignado" />
    <FormulaDialog :open="Boolean(formula)" :inicial="formula?.inicial" :desde-cobro="Boolean(formula?.desdeCobro)"
                   @cerrar="cerrarVentana(() => (formula = null))" @guardada="onFormulaGuardada" />
    <CierreTurnoDialog :open="cierre" @cerrar="cerrarVentana(() => (cierre = false))" @cerrado="caja.recargarContexto()" />
    <DevolucionDialog ref="devolucionRef" :open="devolucion" @cerrar="cerrarVentana(() => (devolucion = false))" @hecha="onDevolucionHecha" />
    <DescuentoDialog :indice="descuentoDe" @cerrar="cerrarVentana(() => (descuentoDe = -1))" />
    <CodigoNoEncontradoDialog :codigo="codigoPendiente" @cerrar="cerrarVentana(() => (codigoPendiente = null))" @agregado="onCodigoAgregado" />
    <TurnoDialogs :modo="turno" @cerrar="cerrarVentana(() => (turno = null))" @hecho="cerrarVentana(() => (turno = null))" />
    <EsperaDialog :modo="espera" @cerrar="cerrarVentana(() => (espera = null))" @hecho="cerrarVentana(() => { espera = null; vistaProducto = caja.detalle.at(-1)?.producto || null })" />
    <LoteDialog :indice="loteDe" @cerrar="cerrarVentana(() => (loteDe = -1))" />
    <QrDialog :venta="qr" @cerrar="cerrarVentana(() => (qr = null))" />
    <EquivalentesDialog :producto="equivalentesDe" @cerrar="cerrarVentana(() => (equivalentesDe = null))" @agregar="agregarEquivalente" />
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
