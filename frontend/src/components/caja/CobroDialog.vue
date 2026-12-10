<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { formatMoney } from '@/utils/format'
import { documentoVisible } from '@/utils/clientes'

// Ventana de cobro (boceto 05, F2-01 §3.2 a §3.4): efectivo por defecto, billetes que suman, exacto (F9), pago mixto
// con "Pagado / Falta", canal del comprobante y Finalizar (Enter) solo cuando no falta nada.
const props = defineProps({ open: { type: Boolean, default: false }, tablet: { type: Boolean, default: false } })
const emit = defineEmits(['close', 'finalizado', 'cliente'])
const caja = useCajaStore()

const dialogo = ref(null)
const recibidoInput = ref(null)
const valorInput = ref(null)
const metodoId = ref(null)
const pagos = ref([])
const valor = ref('')
const referencia = ref('')
const recibido = ref('')
const canal = ref('impreso')
const destino = ref('')
const autorizaEnvio = ref(true)
const error = ref('')
const enviando = ref(false)

const BILLETES = [10000, 20000, 50000, 100000]
const CANALES = [['impreso', 'Impreso'], ['qr', 'QR en pantalla'], ['whatsapp', 'WhatsApp'], ['correo', 'Correo'], ['ninguno', 'Ninguno']]

const metodos = computed(() => caja.contexto?.metodos || [])
const efectivo = computed(() => metodos.value.find((m) => m.tipo === 'efectivo'))
const metodo = computed(() => metodos.value.find((m) => m.id === metodoId.value))
const total = computed(() => caja.totales.total)
const pagadoElectronico = computed(() => pagos.value.reduce((s, p) => s + p.valor, 0))
const faltaElectronico = computed(() => Math.max(0, total.value - pagadoElectronico.value))
const recibidoN = computed(() => numero(recibido.value))
const falta = computed(() => Math.max(0, faltaElectronico.value - recibidoN.value))
const cambio = computed(() => (faltaElectronico.value > 0 && recibidoN.value >= faltaElectronico.value ? recibidoN.value - faltaElectronico.value : 0))
const listo = computed(() => falta.value === 0 && total.value > 0)
const modo = computed(() => caja.contexto?.facturacion.modo)
const productos = computed(() => caja.totales.productos)
const pideDestino = computed(() => canal.value === 'whatsapp' || canal.value === 'correo')

function numero(texto) {
  return Number(String(texto ?? '').replace(/\D/g, '')) || 0
}

function miles(n) {
  return n ? n.toLocaleString('es-CO') : ''
}

watch(() => props.open, async (abierto) => {
  if (!dialogo.value) return
  if (abierto) {
    pagos.value = []
    recibido.value = ''
    valor.value = ''
    referencia.value = ''
    error.value = ''
    metodoId.value = efectivo.value?.id || null
    // El canal preferido del cliente y su contacto salen de su ficha (F2-01 §5.1)
    const c = caja.cliente
    // En tablet el conector del navegador no imprime (09-caja §9.15): por defecto, el comprobante digital
    const porDefecto = caja.contexto?.parametros.comprobante_canal || 'impreso'
    canal.value = c?.comprobante_preferido || (props.tablet && porDefecto === 'impreso' ? 'qr' : porDefecto)
    destino.value = canal.value === 'whatsapp' ? (c?.telefono || '') : canal.value === 'correo' ? (c?.correo || '') : ''
    autorizaEnvio.value = c ? c.autoriza_comprobante !== false : true
    if (!dialogo.value.open) dialogo.value.showModal()
    await nextTick()
    recibidoInput.value?.focus()
  } else if (dialogo.value.open) {
    dialogo.value.close()
  }
})

async function elegir(m) {
  error.value = ''
  if (m.tipo === 'credito') return
  metodoId.value = m.id
  await nextTick()
  if (m.tipo === 'efectivo') {
    recibidoInput.value?.focus()
  } else {
    valor.value = miles(faltaElectronico.value)
    valorInput.value?.focus()
    valorInput.value?.select()
  }
}

function agregarPago() {
  error.value = ''
  const v = numero(valor.value)
  if (!v) {
    error.value = 'Escriba el valor del pago.'
    return
  }
  if (v > faltaElectronico.value) {
    error.value = 'Ese valor supera lo que falta. Solo el efectivo puede dar cambio.'
    return
  }
  if (metodo.value.requiere_referencia && !referencia.value.trim()) {
    error.value = `Escriba la referencia del pago con ${metodo.value.nombre}.`
    return
  }
  pagos.value.push({ metodo_pago_id: metodo.value.id, nombre: metodo.value.nombre, valor: v, referencia: referencia.value.trim() || null })
  valor.value = ''
  referencia.value = ''
  elegir(efectivo.value)
}

function quitarPago(i) {
  pagos.value.splice(i, 1)
}

function sumarBillete(b) {
  recibido.value = miles(recibidoN.value + b)
  recibidoInput.value?.focus()
}

function exacto() {
  if (efectivo.value) metodoId.value = efectivo.value.id
  recibido.value = miles(faltaElectronico.value)
  nextTick(() => recibidoInput.value?.focus())
}

function formatearRecibido() {
  recibido.value = miles(recibidoN.value)
}

async function finalizar() {
  if (!listo.value || enviando.value) return
  error.value = ''
  let dest = destino.value.trim()
  if (pideDestino.value) {
    if (canal.value === 'whatsapp') {
      dest = dest.replace(/\D/g, '')
      if (dest.length !== 10) {
        error.value = 'Escriba el número de WhatsApp del cliente (10 dígitos).'
        return
      }
    } else if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(dest)) {
      error.value = 'Escriba un correo válido.'
      return
    }
    if (!autorizaEnvio.value) {
      error.value = 'Sin la autorización del cliente no se envía el comprobante: márquela o elija otro medio.'
      return
    }
  }
  const lista = pagos.value.map(({ metodo_pago_id, valor: v, referencia: r }) => ({ metodo_pago_id, valor: v, ...(r ? { referencia: r } : {}) }))
  if (faltaElectronico.value > 0 && recibidoN.value > 0) lista.push({ metodo_pago_id: efectivo.value.id, valor: recibidoN.value })
  enviando.value = true
  try {
    const data = await caja.finalizar({ pagos: lista, canal: canal.value, destino: pideDestino.value ? dest : null })
    emit('finalizado', { venta: data, canal: canal.value, destino: dest })
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}

function onKeydown(e) {
  if (e.key === 'F9') {
    e.preventDefault()
    exacto()
  } else if (e.key === 'F4') {
    e.preventDefault()
    emit('cliente')
  } else if (e.key === 'Enter') {
    const t = e.target
    if (t.tagName === 'BUTTON' || t.tagName === 'SELECT' || t.type === 'checkbox') return
    e.preventDefault()
    if (t === valorInput.value || t.dataset.referencia !== undefined) agregarPago()
    else finalizar()
  }
}
</script>

<template>
  <dialog ref="dialogo" class="cobro" aria-labelledby="cobro-titulo" @cancel.prevent="emit('close')" @keydown="onKeydown">
    <template v-if="open">
      <header class="cab">
        <div>
          <h2 id="cobro-titulo">Cobrar</h2>
          <small class="muted">Venta · {{ productos }} producto{{ productos !== 1 ? 's' : '' }}</small>
        </div>
        <span class="badge verde documento">Documento: {{ caja.documento?.nombre }}</span>
        <button v-if="modo === 'pos_electronico'" type="button" class="btn btn-secundario btn-sm" :aria-pressed="caja.pideFactura"
                :class="{ activo: caja.pideFactura }" @click="caja.pideFactura = !caja.pideFactura">
          {{ caja.pideFactura ? 'Pide factura ✓' : 'Pide factura' }}
        </button>
        <button type="button" class="btn btn-secundario btn-sm cerrar" @click="emit('close')">Cerrar <kbd>Esc</kbd></button>
      </header>

      <div class="cuerpo">
        <div class="col">
          <section class="caja-blanca">
            <p class="etiqueta-seccion">Resumen</p>
            <div class="fila"><span>Subtotal</span><span>{{ formatMoney(caja.totales.subtotal) }}</span></div>
            <div class="fila"><span>Descuento manual</span><span>{{ caja.totales.descuentos ? '−' : '' }}{{ formatMoney(caja.totales.descuentos) }}</span></div>
            <div class="fila"><span>Impuestos incluidos</span><span>{{ formatMoney(caja.totales.impuestos) }}</span></div>
            <div class="fila total"><span>Total a pagar</span><strong data-prueba="total-cobro">{{ formatMoney(total) }}</strong></div>
            <p v-if="modo === 'pos_electronico'" class="nota muted">
              Hasta 5 UVT ({{ formatMoney(caja.contexto.facturacion.tope_pos) }}) sale tiquete POS. Si el cliente pide factura o el total supera el tope, sale factura electrónica.
            </p>
            <p v-else-if="modo === 'basico'" class="nota muted">{{ caja.contexto.facturacion.leyenda }}</p>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">Cliente</p>
            <div class="cliente">
              <span class="avatar">{{ caja.cliente ? caja.cliente.nombre.split(' ').slice(0, 2).map((x) => x[0]).join('') : 'CF' }}</span>
              <div v-if="caja.cliente"><strong>{{ caja.cliente.nombre }}</strong><small class="muted">{{ documentoVisible(caja.cliente) }}<template v-if="caja.cliente.lista"> · {{ caja.cliente.lista }}</template></small></div>
              <div v-else><strong>Consumidor final</strong><small class="muted">Sin datos del cliente</small></div>
              <button type="button" class="btn btn-secundario btn-sm cambiar-cliente" @click="emit('cliente')">{{ caja.cliente ? 'Cambiar' : 'Identificar' }} <kbd>F4</kbd></button>
            </div>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">¿Cómo quiere su comprobante?</p>
            <div class="opciones" role="radiogroup" aria-label="Comprobante">
              <button v-for="c in CANALES" :key="c[0]" type="button" role="radio" :aria-checked="canal === c[0]" class="opcion"
                      :class="{ activo: canal === c[0] }" @click="canal = c[0]">{{ c[1] }}</button>
            </div>
            <template v-if="pideDestino">
              <div class="field separado">
                <label for="cobro-destino">{{ canal === 'whatsapp' ? 'WhatsApp del cliente' : 'Correo del cliente' }}</label>
                <input id="cobro-destino" v-model="destino" class="input" :type="canal === 'whatsapp' ? 'tel' : 'email'" autocomplete="off"
                       :inputmode="canal === 'whatsapp' ? 'numeric' : 'email'">
              </div>
              <label class="check"><input v-model="autorizaEnvio" type="checkbox"> Autoriza enviar el comprobante a este {{ canal === 'whatsapp' ? 'número' : 'correo' }}</label>
            </template>
          </section>
        </div>

        <div class="col">
          <section class="caja-blanca">
            <p class="etiqueta-seccion">Medio de pago</p>
            <div class="metodos">
              <button v-for="m in metodos" :key="m.id" type="button" class="metodo" :class="{ activo: m.id === metodoId }"
                      :disabled="m.tipo === 'credito'" :title="m.tipo === 'credito' ? 'La venta a crédito llega con el módulo de Créditos' : undefined"
                      @click="elegir(m)">{{ m.nombre }}</button>
            </div>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">Pagos agregados</p>
            <ul v-if="pagos.length" class="pagos">
              <li v-for="(p, i) in pagos" :key="i">
                <strong>{{ p.nombre }}</strong>
                <span class="muted">{{ p.referencia ? `Ref. ${p.referencia}` : 'Sin referencia' }}</span>
                <strong>{{ formatMoney(p.valor) }}</strong>
                <button type="button" class="enlace rojo" @click="quitarPago(i)">Quitar</button>
              </li>
            </ul>
            <div class="saldos">
              <div class="pagado"><small>Pagado</small><strong>{{ formatMoney(pagadoElectronico) }}</strong></div>
              <div class="falta" :class="{ cero: !faltaElectronico }"><small>Falta</small><strong data-prueba="falta">{{ formatMoney(faltaElectronico) }}</strong></div>
            </div>
          </section>

          <section v-if="metodo && metodo.tipo !== 'efectivo'" class="caja-blanca">
            <p class="etiqueta-seccion">{{ metodo.nombre }}</p>
            <div class="form-electronico">
              <div class="field">
                <label for="cobro-valor">Valor</label>
                <input id="cobro-valor" ref="valorInput" v-model="valor" class="input grande" inputmode="numeric" autocomplete="off"
                       @blur="valor = miles(numero(valor))">
              </div>
              <div class="field">
                <label for="cobro-referencia">Referencia {{ metodo.requiere_referencia ? '' : '(opcional)' }}</label>
                <input id="cobro-referencia" v-model="referencia" data-referencia class="input grande" maxlength="60" autocomplete="off">
              </div>
              <button type="button" class="btn" @click="agregarPago">Agregar pago</button>
            </div>
          </section>

          <section v-else class="caja-blanca">
            <p class="etiqueta-seccion">Efectivo · cubre lo que falta</p>
            <label for="cobro-recibido" class="sub">Recibido</label>
            <div class="recibido">
              <input id="cobro-recibido" ref="recibidoInput" v-model="recibido" class="input grande dinero" inputmode="numeric" autocomplete="off"
                     placeholder="$0" @blur="formatearRecibido">
              <button type="button" class="btn btn-secundario" @click="exacto">Exacto <kbd>F9</kbd></button>
            </div>
            <div class="billetes">
              <button v-for="b in BILLETES" :key="b" type="button" class="btn btn-secundario" @click="sumarBillete(b)">{{ formatMoney(b) }}</button>
            </div>
            <div class="cambio" :class="{ falta: falta > 0 && recibidoN > 0 }">
              <span>{{ falta > 0 && recibidoN > 0 ? 'Falta' : 'Cambio' }}</span>
              <strong data-prueba="cambio">{{ formatMoney(falta > 0 && recibidoN > 0 ? falta : cambio) }}</strong>
            </div>
          </section>
        </div>
      </div>

      <footer class="pie">
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <p v-else class="muted">Al finalizar se descuenta el inventario por lote (FEFO), se registra el pago y la caja queda lista para la siguiente venta.</p>
        <button type="button" class="btn btn-secundario" @click="emit('close')">Cancelar <kbd>Esc</kbd></button>
        <button type="button" class="btn finalizar" :disabled="!listo || enviando" :aria-busy="enviando" @click="finalizar">
          Finalizar venta <kbd>Enter</kbd>
        </button>
      </footer>
    </template>
  </dialog>
</template>

<style scoped>
.cobro {
  width: min(1100px, calc(100vw - 2rem));
  max-height: calc(100dvh - 2rem);
  padding: 0;
  border: none;
  border-radius: 18px;
  background: var(--superficie);
  color: var(--texto);
  box-shadow: 0 24px 60px rgba(15, 42, 36, 0.3);
}

.cobro::backdrop {
  background: rgba(15, 42, 36, 0.55);
}

.cab {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 22px;
  border-bottom: 1px solid var(--divisor);
}

.cab h2 {
  margin: 0;
  font: 600 20px var(--fuente-titulo);
}

.cab small {
  display: block;
}

.documento {
  font-size: 12px;
}

.cab .activo {
  border-color: var(--marca);
  color: var(--marca);
}

.cerrar {
  margin-left: auto;
}

.cuerpo {
  display: grid;
  grid-template-columns: 1fr 1.4fr;
  gap: 14px;
  padding: 16px 22px;
  background: #F4F7F6;
  overflow-y: auto;
  max-height: calc(100dvh - 210px);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.caja-blanca {
  padding: 14px 16px;
  border: 1px solid var(--borde);
  border-radius: 14px;
  background: var(--superficie);
}

.caja-blanca .etiqueta-seccion {
  margin-bottom: 8px;
}

.fila {
  display: flex;
  justify-content: space-between;
  padding: 3px 0;
}

.fila.total {
  align-items: baseline;
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--borde-campo);
  font-weight: 600;
}

.fila.total strong {
  font: 700 36px var(--fuente-titulo);
}

.nota {
  margin: 6px 0 0;
  font-size: 12px;
}

.cliente {
  display: flex;
  align-items: center;
  gap: 10px;
}

.cambiar-cliente {
  margin-left: auto;
}

.cliente small {
  display: block;
}

.avatar {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  background: var(--verde-fondo);
  color: var(--verde);
  font-weight: 700;
}

.opciones {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.opcion {
  padding: 8px 12px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 500 13px var(--fuente);
  cursor: pointer;
}

.opcion.activo {
  border-color: var(--marca-oscuro);
  background: var(--marca-oscuro);
  color: #fff;
  font-weight: 600;
}

.separado {
  margin: 10px 0 6px;
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.metodos {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}

.metodo {
  min-height: 46px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 600 14px var(--fuente);
  cursor: pointer;
}

.metodo.activo {
  border: 2px solid var(--marca);
  background: var(--verde-fondo);
  color: var(--verde);
}

.metodo:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.pagos {
  margin: 0 0 8px;
  padding: 0;
  list-style: none;
}

.pagos li {
  display: grid;
  grid-template-columns: auto 1fr auto auto;
  align-items: center;
  gap: 12px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--superficie-suave);
}

.rojo {
  color: var(--rojo-texto);
}

.saldos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.saldos > div {
  padding: 8px 12px;
  border-radius: 10px;
}

.saldos small {
  display: block;
  font-size: 12px;
}

.saldos strong {
  font: 700 18px var(--fuente-titulo);
}

.pagado {
  background: var(--verde-fondo);
  color: var(--verde);
}

.falta {
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.falta.cero {
  background: var(--verde-fondo);
  color: var(--verde);
}

.form-electronico {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  align-items: end;
  gap: 8px;
}

.sub {
  display: block;
  margin-bottom: 4px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.recibido {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
}

.grande {
  min-height: 48px;
  font-size: 18px;
}

.dinero {
  font: 700 22px var(--fuente-titulo);
}

.billetes {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  margin: 10px 0;
}

.cambio {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-radius: 12px;
  background: var(--marca-oscuro);
  color: #fff;
}

.cambio strong {
  color: var(--menta);
  font: 700 32px var(--fuente-titulo);
}

.cambio.falta {
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.cambio.falta strong {
  color: var(--aviso-boton);
}

.pie {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 22px;
  border-top: 1px solid var(--divisor);
}

.pie p {
  flex: 1;
  margin: 0;
  font-size: 13px;
}

.finalizar {
  min-height: 50px;
  padding: 0 26px;
  font-size: 17px;
}

.finalizar kbd {
  background: rgba(255, 255, 255, 0.2);
  border-color: transparent;
  color: #fff;
}
</style>
