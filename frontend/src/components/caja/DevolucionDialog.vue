<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { post, postData, ApiError } from '@/services/api'
import { formatMoney, nuevaClave } from '@/utils/format'
import { redondear } from '@/utils/precios'

// Devolución (Ctrl+D, boceto 08, F2-01 §7) y anulación (§8). Buscar la venta por QR o número; por línea cuánto vuelve y si
// está apto (vuelve al mismo lote) o no (merma); reembolso por los mismos medios (proporcional) o en efectivo. El servidor
// pide supervisor según el rol y genera el documento que corresponde al documento original.
const props = defineProps({ open: { type: Boolean, default: false } })
const emit = defineEmits(['cerrar', 'hecha'])
const caja = useCajaStore()

const MOTIVOS = [['desistio', 'Cliente desistió'], ['equivocado', 'Producto equivocado'], ['defectuoso', 'Defectuoso'],
  ['error_precio', 'Error de precio'], ['vencido', 'Vencido'], ['otro', 'Otro']]

const dialogo = ref(null)
const buscarInput = ref(null)
const texto = ref('')
const venta = ref(null)
const recientes = ref([])
const pedido = ref({}) // venta_linea_id → { unidades, apto, enUnidades }
const motivo = ref('')
const observacion = ref('')
const medio = ref('mismos_medios')
const creditoId = ref('')
const error = ref('')
const ocupado = ref(false)
let clave = null
let firma = ''

const pideSupervisor = computed(() => caja.auth.permisos['caja.devolucion'] !== 'directo')

function restringida(l) {
  return l.refrigerado || l.controlado
}

// Devolución de controlados: apagada por defecto hasta verificar la norma (Configuración → Empresa). La anulación sí se permite
function bloqueada(l) {
  return l.controlado && !venta.value?.controlados_devolucion
}

function valorLinea(l) {
  const u = pedido.value[l.id]?.unidades || 0
  if (!u) return 0
  // Igual que el servidor: la última devolución se lleva lo que queda
  return u === l.disponible ? l.valor_restante : Math.min(l.valor_restante, redondear((l.total * u) / l.unidades))
}

const total = computed(() => (venta.value?.lineas || []).reduce((s, l) => s + valorLinea(l), 0))
const elegidas = computed(() => (venta.value?.lineas || []).filter((l) => (pedido.value[l.id]?.unidades || 0) > 0))

// Vista previa del reembolso (la cifra final la calcula el servidor)
const reembolsos = computed(() => {
  if (!venta.value || !total.value) return []
  if (medio.value === 'efectivo') return [{ nombre: 'Efectivo', valor: total.value }]
  if (medio.value === 'saldo_favor') return [{ nombre: 'Saldo a favor del cliente', valor: total.value }]
  if (medio.value === 'abono_credito') return [{ nombre: 'Abono al crédito', valor: total.value }]
  const pagos = venta.value.pagos.map((p) => ({ nombre: p.nombre, libre: p.valor - p.devuelto })).filter((p) => p.libre > 0)
  const disponible = pagos.reduce((s, p) => s + p.libre, 0)
  if (!disponible) return []
  const partes = pagos.map((p) => ({ nombre: p.nombre, valor: Math.floor((total.value * p.libre) / disponible), libre: p.libre }))
  const resto = total.value - partes.reduce((s, p) => s + p.valor, 0)
  if (resto) partes.reduce((a, b) => (b.libre - b.valor > a.libre - a.valor ? b : a)).valor += resto
  return partes.filter((p) => p.valor > 0)
})

// Saldo a favor y abono a crédito (F3 tarea 3.6): necesitan el cliente de la venta. Una venta a crédito que aún se debe
// solo se devuelve por los mismos medios (baja el saldo de ese crédito)
const debeVenta = computed(() => (venta.value?.credito_venta?.saldo || 0) > 0)
const creditosCliente = computed(() => venta.value?.creditos_cliente || [])
const creditoDestino = computed(() => creditosCliente.value.find((c) => c.id === creditoId.value))
function bloqueoMedio(m) {
  if (!venta.value) return ''
  if ((m === 'efectivo' || m === 'saldo_favor') && debeVenta.value) return 'La venta se hizo a crédito y aún se debe: la devolución baja ese saldo.'
  if ((m === 'saldo_favor' || m === 'abono_credito') && !venta.value.cliente_id) return 'La venta no tiene cliente.'
  if (m === 'abono_credito' && !creditosCliente.value.length) return 'El cliente no tiene créditos con saldo.'
  return ''
}
function elegirMedio(m) {
  if (bloqueoMedio(m)) return
  medio.value = m
  if (m === 'abono_credito' && !creditoDestino.value) creditoId.value = creditosCliente.value[0]?.id || ''
}

function dia(valor) {
  return valor ? new Date(valor).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', timeZone: 'America/Bogota' }) : ''
}

function cantidadTexto(l, u) {
  if (!u) return '0'
  if (l.factor > 1 && u % l.factor === 0) {
    const n = u / l.factor
    const nombre = (l.presentacion || '').split(' ')[0].toLowerCase()
    return `${n} ${n === 1 ? nombre : /[aeiou]$/.test(nombre) ? `${nombre}s` : `${nombre}es`}`
  }
  return `${u} u`
}

function paso(l) {
  return l.factor > 1 && !pedido.value[l.id]?.enUnidades && l.disponible >= l.factor ? l.factor : 1
}

function cambiar(l, signo) {
  const p = pedido.value[l.id]
  p.unidades = Math.max(0, Math.min(l.disponible, p.unidades + signo * paso(l)))
}

watch(() => props.open, async (abierto) => {
  if (!dialogo.value) return
  if (abierto) {
    venta.value = null
    recientes.value = []
    texto.value = ''
    error.value = ''
    motivo.value = ''
    observacion.value = ''
    medio.value = 'mismos_medios'
    creditoId.value = ''
    clave = null
    if (!dialogo.value.open) dialogo.value.showModal()
    await nextTick()
    buscarInput.value?.focus()
    try { recientes.value = await postData('/devolucion/recientes') } catch { recientes.value = [] }
  } else if (dialogo.value.open) {
    dialogo.value.close()
  }
})

function preparar(v) {
  venta.value = v
  medio.value = 'mismos_medios'
  creditoId.value = ''
  pedido.value = Object.fromEntries(v.lineas.map((l) => [l.id, { unidades: 0, apto: !restringida(l), enUnidades: false }]))
  error.value = v.estado === 'anulada' ? 'Esta venta está anulada.' : ''
}

async function buscar(cuerpo = null) {
  error.value = ''
  const q = cuerpo || { texto: texto.value.trim() }
  if (!cuerpo && !q.texto) return
  ocupado.value = true
  try {
    preparar(await postData('/devolucion/buscar', q))
  } catch (e) {
    error.value = e.message
  } finally {
    ocupado.value = false
  }
}

function enviar(ruta, cuerpo) {
  // Misma operación reintentada = misma llave (doble clic o red caída)
  const f = JSON.stringify([ruta, cuerpo])
  if (f !== firma) {
    clave = nuevaClave()
    firma = f
  }
  return post(ruta, cuerpo, { headers: { 'Idempotency-Key': clave }, entidad: 'venta', entidadId: venta.value.id })
}

async function confirmar() {
  error.value = ''
  if (!elegidas.value.length) return (error.value = 'Elija cuánto se devuelve de al menos un producto.')
  if (!motivo.value) return (error.value = 'Elija el motivo de la devolución.')
  if (motivo.value === 'otro' && !observacion.value.trim()) return (error.value = 'Escriba el motivo en la observación.')
  if (medio.value === 'abono_credito' && creditoDestino.value && total.value > creditoDestino.value.saldo) {
    return (error.value = `El crédito debe ${formatMoney(creditoDestino.value.saldo)}: la devolución lo supera. Use saldo a favor.`)
  }
  await ejecutar('/devolucion/confirmar', {
    venta_id: venta.value.id, motivo: motivo.value, observacion: observacion.value.trim() || null, medio: medio.value,
    ...(medio.value === 'abono_credito' && creditoId.value ? { credito_id: creditoId.value } : {}),
    lineas: elegidas.value.map((l) => ({ venta_linea_id: l.id, unidades: pedido.value[l.id].unidades, apto: pedido.value[l.id].apto })),
  })
}

async function anular() {
  error.value = ''
  if (!motivo.value) return (error.value = 'Elija el motivo de la anulación.')
  if (motivo.value === 'otro' && !observacion.value.trim()) return (error.value = 'Escriba el motivo en la observación.')
  await ejecutar('/devolucion/anular', { venta_id: venta.value.id, motivo: motivo.value, observacion: observacion.value.trim() || null })
}

async function ejecutar(ruta, cuerpo) {
  ocupado.value = true
  try {
    const { data } = await enviar(ruta, cuerpo)
    clave = null
    firma = ''
    emit('hecha', data)
  } catch (e) {
    if (e instanceof ApiError && e.status !== 0) {
      clave = null
      firma = ''
    }
    error.value = e.message
  } finally {
    ocupado.value = false
  }
}

// El lector escaneó el QR o el código del comprobante con esta ventana abierta
function recibirCodigo(codigo) {
  texto.value = codigo
  buscar()
}
defineExpose({ recibirCodigo })

function onKeydown(e) {
  if (e.key === 'Enter' && e.target === buscarInput.value) {
    e.preventDefault()
    buscar()
  }
}

function fecha(valor) {
  return new Date(valor).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Bogota' })
}

function lotesTexto(l) {
  return l.lotes.map((x) => [x.lote, x.ubicacion].filter(Boolean).join(' · ')).join(', ') || '—'
}
</script>

<template>
  <dialog ref="dialogo" class="ventana" aria-labelledby="devolucion-titulo" @cancel.prevent="emit('cerrar')" @keydown="onKeydown">
    <template v-if="open">
      <header class="cab">
        <div>
          <h2 id="devolucion-titulo">Devolución</h2>
          <small class="muted">{{ venta ? `Venta ${venta.documento?.numero || ''} · ${fecha(venta.fecha)} · ${venta.caja} · ${(venta.cajero || '').split(' ')[0]}` : 'Busque la venta' }}</small>
        </div>
        <span v-if="venta" class="badge azul">Genera: {{ venta.documento_devolucion.nombre }}</span>
        <button type="button" class="btn btn-secundario btn-sm cerrar" @click="emit('cerrar')">Cerrar <kbd>Esc</kbd></button>
      </header>

      <div class="cuerpo">
        <div class="col">
          <section class="caja-blanca">
            <label for="devolucion-buscar" class="etiqueta">Buscar venta: escanee el QR del comprobante o escriba el número</label>
            <div class="buscar">
              <input id="devolucion-buscar" ref="buscarInput" v-model="texto" class="input" autocomplete="off" placeholder="CV-01-12">
              <button type="button" class="btn btn-secundario" :disabled="ocupado" @click="buscar()">Buscar</button>
            </div>
            <p v-if="venta" class="resumen">
              <span v-if="venta.cliente">Cliente: <strong>{{ venta.cliente }}</strong></span>
              <span>Total: <strong>{{ formatMoney(venta.total) }}</strong></span>
              <span>Pagado con: <strong>{{ venta.pagos.map((p) => `${p.nombre} ${formatMoney(p.valor)}`).join(' + ') }}</strong></span>
              <span>Plazo: <span class="badge" :class="venta.plazo.dentro ? 'verde' : 'ambar'">{{ venta.plazo.dentro ? `Dentro de ${venta.plazo.dias} días` : 'Fuera de plazo' }}</span></span>
            </p>
            <ul v-else-if="recientes.length" class="recientes" aria-label="Ventas recientes de esta caja">
              <li v-for="r in recientes" :key="r.id">
                <button type="button" :disabled="r.estado === 'anulada'" @click="buscar({ venta_id: r.id })">
                  <span>{{ r.documento }}</span><span class="muted">{{ fecha(r.fecha) }}</span><strong>{{ formatMoney(r.total) }}</strong>
                  <span v-if="r.estado !== 'finalizada'" class="badge xs ambar">{{ r.estado === 'anulada' ? 'Anulada' : 'Con devolución' }}</span>
                </button>
              </li>
            </ul>
          </section>

          <section v-if="venta" class="caja-blanca sin-relleno">
            <table class="tabla">
              <thead>
                <tr><th>Producto</th><th>Lote</th><th class="der">Vendido</th><th class="der">Ya devuelto</th><th>Devolver</th><th>Estado del producto</th><th class="der">Valor</th></tr>
              </thead>
              <tbody>
                <tr v-for="l in venta.lineas" :key="l.id" :class="{ elegida: pedido[l.id].unidades }">
                  <td><strong>{{ l.producto }}</strong><small class="muted">{{ l.presentacion }}</small></td>
                  <td class="muted">{{ lotesTexto(l) }}</td>
                  <td class="der">{{ cantidadTexto(l, l.unidades) }}</td>
                  <td class="der">{{ l.devuelto ? cantidadTexto(l, l.devuelto) : 0 }}</td>
                  <td>
                    <div class="paso" role="group" :aria-label="`Devolver ${l.producto}`">
                      <button type="button" :aria-label="`Menos ${l.producto}`" @click="cambiar(l, -1)">−</button>
                      <strong :aria-label="`Cantidad a devolver de ${l.producto}`">{{ cantidadTexto(l, pedido[l.id].unidades) }}</strong>
                      <button type="button" :aria-label="`Más ${l.producto}`" :disabled="bloqueada(l) || pedido[l.id].unidades >= l.disponible" @click="cambiar(l, 1)">+</button>
                    </div>
                    <label v-if="l.factor > 1" class="en-unidades"><input v-model="pedido[l.id].enUnidades" type="checkbox"> por unidad</label>
                  </td>
                  <td>
                    <div class="estado" role="radiogroup" :aria-label="`Estado de ${l.producto}`">
                      <button type="button" role="radio" :aria-checked="pedido[l.id].apto" :class="{ apto: pedido[l.id].apto }" @click="pedido[l.id].apto = true">Apto · al lote</button>
                      <button type="button" role="radio" :aria-checked="!pedido[l.id].apto" :class="{ merma: !pedido[l.id].apto }" @click="pedido[l.id].apto = false">No apto · merma</button>
                    </div>
                    <small v-if="bloqueada(l)" class="aviso-linea">Controlado: la droguería no recibe devoluciones de controlados</small>
                    <small v-else-if="restringida(l)" class="aviso-linea">{{ l.refrigerado ? 'Cadena de frío' : 'Controlado' }}: no apto por defecto</small>
                  </td>
                  <td class="der"><strong>{{ formatMoney(valorLinea(l)) }}</strong></td>
                </tr>
              </tbody>
            </table>
          </section>

          <section v-if="venta" class="caja-blanca">
            <p class="etiqueta-seccion">Motivo (obligatorio)</p>
            <div class="motivos" role="radiogroup" aria-label="Motivo">
              <button v-for="m in MOTIVOS" :key="m[0]" type="button" role="radio" :aria-checked="motivo === m[0]" :class="{ activo: motivo === m[0] }"
                      @click="motivo = m[0]">{{ m[1] }}</button>
            </div>
            <label for="devolucion-observacion" class="etiqueta">Observación</label>
            <input id="devolucion-observacion" v-model="observacion" class="input ancho" maxlength="200" :placeholder="motivo === 'otro' ? 'Obligatoria' : 'Opcional'">
          </section>
        </div>

        <div v-if="venta" class="col">
          <section class="caja-blanca">
            <p class="etiqueta-seccion">Reembolso</p>
            <div class="medios" role="radiogroup" aria-label="Medio de reembolso">
              <button type="button" role="radio" :aria-checked="medio === 'mismos_medios'" :class="{ activo: medio === 'mismos_medios' }" @click="elegirMedio('mismos_medios')">Mismos medios</button>
              <button v-for="[m, nombre] in [['efectivo', 'Efectivo'], ['saldo_favor', 'Saldo a favor'], ['abono_credito', 'Abono a crédito']]" :key="m"
                      type="button" role="radio" :aria-checked="medio === m" :class="{ activo: medio === m }" :disabled="Boolean(bloqueoMedio(m))"
                      :title="bloqueoMedio(m) || undefined" @click="elegirMedio(m)">{{ nombre }}</button>
            </div>
            <div v-if="medio === 'abono_credito' && creditosCliente.length > 1" class="credito-destino">
              <label for="devolucion-credito" class="etiqueta">Crédito al que se abona</label>
              <select id="devolucion-credito" v-model="creditoId" class="input ancho">
                <option v-for="c in creditosCliente" :key="c.id" :value="c.id">{{ dia(c.fecha) }} · debe {{ formatMoney(c.saldo) }}</option>
              </select>
            </div>
            <p v-if="debeVenta" class="nota-credito muted">Venta a crédito: lo devuelto baja el saldo pendiente ({{ formatMoney(venta.credito_venta.saldo) }}).</p>
            <div v-for="r in reembolsos" :key="r.nombre" class="fila"><span>{{ r.nombre }}{{ medio === 'mismos_medios' && reembolsos.length > 1 ? ' (proporcional)' : '' }}</span><strong>{{ formatMoney(r.valor) }}</strong></div>
            <div class="fila total"><span>Total a devolver</span><strong data-prueba="total-devolucion">{{ formatMoney(total) }}</strong></div>
          </section>

          <section v-if="elegidas.length" class="caja-blanca">
            <p class="etiqueta-seccion">Qué va a pasar</p>
            <ul class="pasos">
              <li v-for="l in elegidas" :key="l.id">
                {{ cantidadTexto(l, pedido[l.id].unidades) }} de {{ l.producto }}
                {{ pedido[l.id].apto ? `vuelve${l.lotes[0]?.lote ? ` al lote ${l.lotes[0].lote}` : ''}${l.lotes[0]?.ubicacion ? ` (${l.lotes[0].ubicacion})` : ''}.` : 'sale como merma.' }}
              </li>
              <li>Se genera {{ venta.documento_devolucion.nombre.toLowerCase() }} y se imprime.</li>
            </ul>
          </section>

          <section v-if="pideSupervisor" class="caja-blanca supervisor">
            <strong>Requiere autorización del supervisor</strong>
            <small class="muted">Se pedirá su clave al confirmar.</small>
          </section>
        </div>
      </div>

      <footer class="pie">
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-else class="muted">Para cambiar un producto: confirme la devolución y haga la venta nueva.</p>
        <button v-if="venta?.anulable" type="button" class="btn btn-secundario anular" :disabled="ocupado" @click="anular">Anular venta</button>
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar <kbd>Esc</kbd></button>
        <button type="button" class="btn principal" :disabled="!venta || !total || ocupado || venta.estado === 'anulada'" @click="confirmar">
          Confirmar devolución · {{ formatMoney(total) }}
        </button>
      </footer>
    </template>
  </dialog>
</template>

<style scoped>
.ventana {
  width: min(1240px, calc(100vw - 2rem));
  max-height: calc(100dvh - 2rem);
  padding: 0;
  border: none;
  border-radius: 18px;
  background: var(--superficie);
  color: var(--texto);
  box-shadow: 0 24px 60px rgba(15, 42, 36, 0.3);
}

.ventana::backdrop {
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

.cerrar {
  margin-left: auto;
}

.cuerpo {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 14px;
  padding: 16px 22px;
  background: #F4F7F6;
  overflow-y: auto;
  max-height: calc(100dvh - 190px);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.caja-blanca {
  padding: 14px 16px;
  border: 1px solid var(--borde);
  border-radius: 14px;
  background: var(--superficie);
}

.caja-blanca.sin-relleno {
  padding: 0;
  overflow-x: auto;
}

.etiqueta {
  display: block;
  margin: 6px 0 4px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.buscar {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 10px;
}

.resumen {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  margin: 10px 0 0;
  font-size: 14px;
}

.recientes {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.recientes button {
  display: grid;
  grid-template-columns: 110px 1fr auto auto;
  gap: 10px;
  width: 100%;
  padding: 8px 6px;
  border: 0;
  border-bottom: 1px solid var(--divisor);
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.recientes button:hover:not(:disabled) {
  background: var(--seleccion);
}

.tabla {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.tabla th {
  padding: 10px;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  border-bottom: 1px solid var(--borde);
}

.tabla td {
  padding: 10px;
  border-bottom: 1px solid var(--divisor);
  vertical-align: middle;
}

.tabla td small {
  display: block;
}

.tabla .der {
  text-align: right;
}

.tabla tr.elegida {
  background: #F3F8F6;
}

.paso {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
}

.paso button {
  width: 32px;
  height: 34px;
  border: 0;
  background: none;
  font: 600 16px var(--fuente);
  cursor: pointer;
}

.paso strong {
  min-width: 56px;
  text-align: center;
  white-space: nowrap;
}

.en-unidades {
  display: block;
  margin-top: 4px;
  font-size: 12px;
}

.estado {
  display: flex;
  gap: 6px;
}

.estado button {
  padding: 6px 10px;
  border: 1px solid var(--borde-campo);
  border-radius: 8px;
  background: var(--superficie);
  font: 500 13px var(--fuente);
  white-space: nowrap;
  cursor: pointer;
}

.estado button.apto {
  border-color: var(--verde);
  background: var(--verde-fondo);
  color: var(--verde);
  font-weight: 600;
}

.estado button.merma {
  border-color: var(--rojo-texto);
  background: var(--rojo-fondo);
  color: var(--rojo-texto);
  font-weight: 600;
}

.aviso-linea {
  margin-top: 4px;
  color: var(--rojo-texto);
  font-size: 12px;
}

.motivos {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.motivos button,
.medios button {
  padding: 8px 14px;
  border: 1px solid var(--borde-campo);
  border-radius: var(--radio-pildora);
  background: var(--superficie);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.motivos button.activo {
  border-color: var(--marca-oscuro);
  background: var(--marca-oscuro);
  color: #fff;
}

.medios {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 10px;
}

.medios button {
  border-radius: 10px;
}

.medios button.activo {
  border: 2px solid var(--marca);
  background: var(--seleccion);
  font-weight: 600;
}

.medios button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.fila {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  font-size: 14px;
}

.fila.total {
  align-items: baseline;
  margin-top: 6px;
  padding-top: 10px;
  border-top: 1px dashed var(--borde-campo);
  font-weight: 600;
}

.fila.total strong {
  font: 700 30px var(--fuente-titulo);
}

.input.ancho {
  width: 100%;
}

.pasos {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
}

.supervisor {
  display: flex;
  flex-direction: column;
  background: var(--aviso-fondo);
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

.error {
  color: var(--rojo-texto);
  font-weight: 600;
}

.anular {
  border-color: var(--rojo-texto);
  color: var(--rojo-texto);
}

.principal {
  min-height: 48px;
  padding: 0 24px;
  font-size: 16px;
}

.credito-destino {
  margin: 8px 0;
}

.nota-credito {
  margin: 6px 0;
  font-size: 13px;
}
</style>
