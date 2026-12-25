<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { descargar, leerBase64, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'

// Cartera y pagos (11-09, boceto 19). Por pagar: las compras a crédito (RN-CAR-01) con su saldo calculado y pagos parciales
// con soporte y cuenta de origen (RN-CAR-02). Por cobrar: los créditos de clientes por antigüedad. Bancos: el saldo es la suma
// de los movimientos; no se edita.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const PESTANAS = [['por_pagar', 'Por pagar a proveedores'], ['por_cobrar', 'Por cobrar a clientes'], ['bancos', 'Bancos']]
const FILTROS = [['todas', 'Todas'], ['pendientes', 'Pendientes'], ['en_mora', 'En mora'], ['proximas', 'Próximos 7 días'], ['pagadas', 'Pagadas']]
const TONOS = { en_mora: 'rojo', vence_hoy: 'ambar', vence_pronto: 'ambar', abono_parcial: 'azul', pendiente: 'verde', pagada: '' }
const TONOS_TRAMO = { corriente: '', d1_30: 'ambar', d31_60: 'rojo', d61_90: 'rojo', mas_90: 'rojo' }

const pestana = computed(() => (PESTANAS.some(([p]) => p === route.query.t) ? route.query.t : 'por_pagar'))
const puedePagar = computed(() => auth.can('cartera.pagar'))
const puedeAnular = computed(() => auth.can('cartera.anular_pago'))
const puedeBancos = computed(() => auth.can('bancos.editar'))

const q = ref('')
const filtro = ref(FILTROS.some(([f]) => f === route.query.filtro) ? route.query.filtro : 'todas')
const pagar = ref(null) // lista por pagar
const elegida = ref(null) // detalle de la cuenta por pagar
const cobrar = ref(null)
const bancos = ref(null)
const banco = ref(null) // movimientos de la cuenta bancaria elegida
const form = ref(null)
const archivo = ref(null)
const valorInput = ref(null)
const anulando = ref(null)
const motivo = ref('')
const nuevaCuenta = ref(null)
const movimiento = ref(null)
let clavePago = nuevaClave()

function dia(valor) {
  if (!valor) return '—'
  const [y, m, d] = String(valor).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
}

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`
}

const hoy = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })

// ---------- Carga ----------

async function cargarBancos() {
  bancos.value = await quiet(() => postData('/cartera/bancos'))
}

async function cargarPagar() {
  pagar.value = await quiet(() => postData('/cartera/por_pagar', { filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
  const id = route.query.c || elegida.value?.id || pagar.value?.cuentas.find((c) => c.saldo > 0)?.id || pagar.value?.cuentas[0]?.id
  if (id) await verCuenta(id)
  else elegida.value = null
}

async function verCuenta(id) {
  elegida.value = await quiet(() => postData('/cartera/cuenta', { cuenta_id: id }))
  prepararPago()
}

async function cargarCobrar() {
  cobrar.value = await quiet(() => postData('/cartera/por_cobrar', q.value.trim() ? { q: q.value.trim() } : {}))
}

async function verBanco(id) {
  banco.value = await quiet(() => postData('/cartera/movimientos', { cuenta_bancaria_id: id }))
}

async function cargar() {
  await cargarBancos()
  if (pestana.value === 'por_pagar') await cargarPagar()
  else if (pestana.value === 'por_cobrar') await cargarCobrar()
  else {
    const id = banco.value?.cuenta.id || bancos.value?.cuentas[0]?.id
    if (id) await verBanco(id)
  }
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(cargar, 300)
})
watch(filtro, cargarPagar)
watch(pestana, () => { q.value = ''; cargar() })
watch(() => route.query.c, (id) => { if (id && id !== elegida.value?.id) verCuenta(id) })

function irA(p) {
  router.replace({ name: 'cartera', query: { t: p } })
}

// ---------- Pago ----------

const cuentasActivas = computed(() => (bancos.value?.cuentas || []).filter((c) => c.activo))
const bancoPago = computed(() => cuentasActivas.value.find((c) => c.id === form.value?.cuenta_bancaria_id))
const valorPago = computed(() => Number(form.value?.valor) || 0)
const quedaBanco = computed(() => (bancoPago.value ? bancoPago.value.saldo - valorPago.value : 0))
const maximo = computed(() => (elegida.value ? elegida.value.saldo - (form.value?.pronto_pago ? elegida.value.pronto_pago.descuento : 0) : 0))
const errorPago = computed(() => {
  if (!form.value || !elegida.value) return ''
  if (valorPago.value > maximo.value) return `El pago supera el saldo (${formatMoney(maximo.value)}).`
  return ''
})
const listoPago = computed(() => form.value && bancoPago.value && valorPago.value > 0 && !errorPago.value && archivo.value)

function prepararPago() {
  archivo.value = null
  clavePago = nuevaClave()
  const e = elegida.value
  if (!e || e.saldo <= 0) {
    form.value = null
    return
  }
  form.value = {
    cuenta_bancaria_id: form.value?.cuenta_bancaria_id || cuentasActivas.value[0]?.id || '', valor: String(e.saldo), referencia: '', fecha: hoy(),
    pronto_pago: false,
  }
}

watch(() => form.value?.pronto_pago, (si) => {
  if (form.value && elegida.value) form.value.valor = String(si ? elegida.value.saldo - elegida.value.pronto_pago.descuento : elegida.value.saldo)
})

async function elegirSoporte(evento) {
  const f = evento.target.files?.[0]
  evento.target.value = ''
  if (!f) return
  if (f.size > 5 * 1024 * 1024) return window.alert('El soporte pesa más de 5 MB.')
  archivo.value = { nombre: f.name, base64: await leerBase64(f) }
}

async function abonoParcial() {
  if (!form.value) return
  form.value.pronto_pago = false
  form.value.valor = ''
  await nextTick()
  valorInput.value?.focus()
}

async function registrarPago() {
  if (!listoPago.value || busy.value) return
  const f = form.value
  const r = await attempt(() => postData('/cartera/pagar', {
    cuenta_id: elegida.value.id, cuenta_bancaria_id: f.cuenta_bancaria_id, valor: valorPago.value, fecha: f.fecha || null,
    referencia: f.referencia.trim() || null, pronto_pago: f.pronto_pago, soporte: { archivo: archivo.value.base64, nombre: archivo.value.nombre },
  }, { headers: { 'Idempotency-Key': clavePago } }), { success: (d) => (d.saldo <= 0 ? 'Pago registrado: la factura quedó pagada.' : `Pago registrado. Saldo ${formatMoney(d.saldo)}.`) })
  if (!r) return
  if (r.aviso) window.alert(r.aviso)
  await cargarBancos()
  await cargarPagar()
  await verCuenta(elegida.value.id)
}

async function verSoporte(pago) {
  const r = await attempt(() => postData('/cartera/soporte', { pago_id: pago.id }))
  if (!r) return
  const blob = await (await fetch(r.archivo)).blob()
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

async function anularPago() {
  const pago = anulando.value
  const r = await attempt(() => postData('/cartera/anular_pago', { pago_id: pago.id, motivo: motivo.value.trim() }, { entidad: 'pago_proveedor', entidadId: pago.id }),
                          { success: 'Pago anulado: el saldo de la factura se reabrió.' })
  if (!r) return
  anulando.value = null
  motivo.value = ''
  await cargarBancos()
  await cargarPagar()
  elegida.value = r
  prepararPago()
}

// ---------- Bancos ----------

function abrirCuenta(c = null) {
  nuevaCuenta.value = c
    ? { cuenta_bancaria_id: c.id, nombre: c.nombre, banco: c.banco || '', tipo: c.tipo, numero_final: c.numero_final || '', activo: c.activo }
    : { nombre: '', banco: '', tipo: 'ahorros', numero_final: '', saldo_inicial: '', motivo: '' }
}

async function guardarCuenta() {
  const f = nuevaCuenta.value
  const cuerpo = { ...f, banco: f.banco.trim() || null, numero_final: f.numero_final.trim() || null }
  if (!f.cuenta_bancaria_id) {
    cuerpo.saldo_inicial = Number(f.saldo_inicial) || 0
    cuerpo.motivo = f.motivo.trim() || null
  }
  const r = await attempt(() => postData('/cartera/guardar_cuenta', cuerpo, { headers: { 'Idempotency-Key': nuevaClave() } }), { success: 'Cuenta guardada.' })
  if (!r) return
  nuevaCuenta.value = null
  await cargarBancos()
  await verBanco(r.id)
}

async function guardarMovimiento() {
  const m = movimiento.value
  const r = await attempt(() => postData('/cartera/movimiento', { cuenta_bancaria_id: banco.value.cuenta.id, tipo: m.tipo, valor: Number(m.valor),
                                                                  motivo: m.motivo.trim(), fecha: m.fecha || null }, { headers: { 'Idempotency-Key': m.clave } }),
                          { success: 'Movimiento registrado.' })
  if (!r) return
  movimiento.value = null
  await cargarBancos()
  await verBanco(banco.value.cuenta.id)
}

async function exportar() {
  await attempt(() => descargar('/cartera/exportar', { pestana: pestana.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
}

async function registrarPagoCabecera() {
  if (pestana.value !== 'por_pagar') await irA('por_pagar')
  await nextTick()
  valorInput.value?.focus()
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Dinero" titulo="Cartera y pagos" subtitulo="Cuentas por pagar a proveedores, por cobrar a clientes y bancos">
      <button class="btn btn-secundario" type="button" :disabled="busy" @click="exportar">Exportar</button>
      <button v-if="puedePagar && pestana === 'por_pagar'" class="btn" type="button" :disabled="!form" @click="registrarPagoCabecera">Registrar pago</button>
      <button v-if="puedeBancos && pestana === 'bancos'" class="btn" type="button" @click="abrirCuenta()">+ Nueva cuenta</button>
    </PageHeader>

    <div class="chips pestanas" role="tablist" aria-label="Cartera">
      <button v-for="[p, nombre] in PESTANAS" :key="p" class="chip" :class="{ activo: pestana === p }" type="button" role="tab"
              :aria-selected="pestana === p" @click="irA(p)">{{ nombre }}</button>
    </div>

    <!-- ===== Por pagar a proveedores ===== -->
    <template v-if="pestana === 'por_pagar'">
      <div v-if="pagar" class="kpis">
        <KpiCard etiqueta="Por pagar" :valor="formatMoney(pagar.indicadores.por_pagar)" :detalle="plural(pagar.indicadores.facturas, 'factura', 'facturas')" />
        <KpiCard etiqueta="Vencido" :valor="formatMoney(pagar.indicadores.vencido)" tono="rojo"
                 :detalle="`${plural(pagar.indicadores.facturas_vencidas, 'factura', 'facturas')} en mora`" />
        <KpiCard etiqueta="Próximos 7 días" :valor="formatMoney(pagar.indicadores.proximos)" tono="ambar"
                 :detalle="plural(pagar.indicadores.facturas_proximas, 'factura', 'facturas')" />
        <KpiCard etiqueta="Saldo en bancos" :valor="formatMoney(pagar.indicadores.bancos)" tono="verde"
                 :detalle="pagar.indicadores.cuentas.join(' y ') || 'Sin cuentas'" />
      </div>

      <div class="filtros">
        <input v-model="q" class="input buscador" type="search" aria-label="Buscar facturas" placeholder="Proveedor o número de factura">
        <div class="chips" role="group" aria-label="Estado">
          <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                  :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
        </div>
      </div>

      <div class="dos-tercios">
        <section class="tarjeta tarjeta-tabla" aria-label="Cuentas por pagar">
          <div class="tabla-envoltura">
            <table v-if="pagar?.cuentas.length" class="tabla">
              <thead><tr><th>Proveedor</th><th>Factura</th><th>Recibida</th><th>Vence</th><th class="num">Total</th><th class="num">Saldo</th><th>Estado</th></tr></thead>
              <tbody>
                <tr v-for="c in pagar.cuentas" :key="c.id" :class="{ seleccionada: elegida?.id === c.id }" tabindex="0"
                    @click="router.replace({ name: 'cartera', query: { t: 'por_pagar', c: c.id } })"
                    @keydown.enter="router.replace({ name: 'cartera', query: { t: 'por_pagar', c: c.id } })">
                  <td><strong>{{ c.proveedor }}</strong></td>
                  <td class="nowrap">{{ c.factura }}</td>
                  <td class="nowrap">{{ c.saldo_inicial ? 'Saldo inicial' : dia(c.recibida) }}</td>
                  <td class="nowrap">{{ dia(c.vence_en) }}</td>
                  <td class="num">{{ formatMoney(c.total) }}</td>
                  <td class="num"><strong>{{ formatMoney(c.saldo) }}</strong></td>
                  <td><span class="badge" :class="TONOS[c.estado]">{{ c.estado_nombre }}</span></td>
                </tr>
              </tbody>
            </table>
            <p v-else class="vacio">{{ !pagar ? 'Cargando…' : q || filtro !== 'todas' ? 'Ninguna factura con esos filtros.' : 'No hay cuentas por pagar. Las compras a crédito aparecen aquí al confirmar la recepción.' }}</p>
          </div>
        </section>

        <aside v-if="elegida" class="tarjeta detalle" aria-labelledby="t-pagar">
          <h2 id="t-pagar">{{ elegida.saldo > 0 ? 'Pagar a' : 'Pagado a' }} {{ elegida.proveedor.nombre }}</h2>
          <ul class="lista-datos">
            <li><span>Factura</span><strong>{{ elegida.factura }}</strong></li>
            <li><span>Valor a pagar</span><strong>{{ formatMoney(elegida.valor) }}</strong></li>
            <li v-if="elegida.devuelto"><span>Devuelto al proveedor</span><strong>−{{ formatMoney(elegida.devuelto) }}</strong></li>
            <li v-if="elegida.pagado"><span>Pagado</span><strong>−{{ formatMoney(elegida.pagado) }}</strong></li>
            <li><span>Saldo</span><strong>{{ formatMoney(elegida.saldo) }}</strong></li>
            <li><span>Vence</span><strong>{{ dia(elegida.vence_en) }}</strong></li>
            <li v-if="elegida.dias_mora"><span>Días en mora</span><span class="badge rojo">{{ elegida.dias_mora }}</span></li>
          </ul>

          <template v-if="form && puedePagar">
            <p class="etiqueta-seccion">Pago</p>
            <form class="form-pago" @submit.prevent="registrarPago">
              <div class="field">
                <label for="pago-banco">Pagar desde</label>
                <select id="pago-banco" v-model="form.cuenta_bancaria_id" class="input">
                  <option v-for="b in cuentasActivas" :key="b.id" :value="b.id">{{ b.nombre }} · {{ formatMoney(b.saldo) }}</option>
                </select>
                <small v-if="!cuentasActivas.length" class="muted">Primero crea una cuenta en la pestaña Bancos.</small>
              </div>
              <label v-if="elegida.pronto_pago" class="check">
                <input v-model="form.pronto_pago" type="checkbox">
                Pronto pago: −{{ elegida.pronto_pago.pct.toLocaleString('es-CO') }} % ({{ formatMoney(elegida.pronto_pago.descuento) }}) hasta {{ dia(elegida.pronto_pago.hasta) }}
              </label>
              <div class="dos">
                <div class="field">
                  <label for="pago-valor">Valor</label>
                  <input id="pago-valor" ref="valorInput" v-model="form.valor" class="input" type="number" min="1" :max="maximo" inputmode="numeric"
                         :readonly="form.pronto_pago">
                </div>
                <div class="field">
                  <label for="pago-fecha">Fecha</label>
                  <input id="pago-fecha" v-model="form.fecha" class="input" type="date" :min="elegida.fecha_factura" :max="hoy()">
                </div>
              </div>
              <div class="field">
                <label for="pago-ref">Referencia (opcional)</label>
                <input id="pago-ref" v-model="form.referencia" class="input" maxlength="60" autocomplete="off" placeholder="Número de la transferencia">
              </div>
              <div class="field">
                <span class="etiqueta">Soporte</span>
                <label class="btn btn-secundario subir">{{ archivo ? 'Cambiar soporte' : 'Adjuntar comprobante' }}
                  <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="visually-hidden" aria-label="Soporte del pago"
                         @change="elegirSoporte"></label>
                <small class="muted">{{ archivo ? archivo.nombre : 'Foto o PDF del comprobante; se guarda cifrado.' }}</small>
              </div>
              <p v-if="errorPago" class="error-form" role="alert">{{ errorPago }}</p>
              <p v-else-if="bancoPago && quedaBanco < 0" class="aviso-sobregiro" role="status">
                {{ bancoPago.nombre }} quedaría en {{ formatMoney(quedaBanco) }}: se permite, revisa que el banco tenga el sobregiro.</p>
              <div class="acciones">
                <button class="btn btn-secundario" type="button" @click="abonoParcial">Abono parcial</button>
                <button class="btn" type="submit" :disabled="!listoPago || busy" :aria-busy="busy">Registrar pago</button>
              </div>
            </form>
          </template>

          <template v-if="elegida.pagos.length">
            <p class="etiqueta-seccion">Pagos</p>
            <ul class="lista-datos pagos" aria-label="Pagos">
              <li v-for="p in elegida.pagos" :key="p.id" :class="{ anulado: p.anulado }">
                <span>
                  {{ dia(p.fecha) }} · {{ p.cuenta }}<template v-if="p.referencia"> · {{ p.referencia }}</template>
                  <small class="sub">Registró {{ p.usuario }}<template v-if="p.descuento"> · pronto pago −{{ formatMoney(p.descuento) }}</template></small>
                  <small v-if="p.anulado" class="sub rojo">Anulado: {{ p.anulacion.motivo }} ({{ p.anulacion.usuario }}, {{ formatFechaHora(p.anulacion.fecha) }})</small>
                  <span class="acciones-pago">
                    <button v-if="p.soporte" class="enlace" type="button" @click="verSoporte(p)">Ver soporte</button>
                    <button v-if="puedeAnular && !p.anulado" class="enlace" type="button" @click="anulando = p; motivo = ''">Anular</button>
                  </span>
                </span>
                <strong :class="{ tachado: p.anulado }">{{ formatMoney(p.valor) }}</strong>
              </li>
            </ul>
          </template>

          <template v-if="bancos?.cuentas.length">
            <p class="etiqueta-seccion">Bancos</p>
            <ul class="lista-datos">
              <li v-for="b in cuentasActivas" :key="b.id"><span>{{ b.nombre }}</span><strong :class="{ rojo: b.saldo < 0 }">{{ formatMoney(b.saldo) }}</strong></li>
            </ul>
          </template>
        </aside>
      </div>
    </template>

    <!-- ===== Por cobrar a clientes ===== -->
    <template v-else-if="pestana === 'por_cobrar'">
      <div v-if="cobrar" class="kpis">
        <KpiCard etiqueta="Por cobrar" :valor="formatMoney(cobrar.indicadores.por_cobrar)" :detalle="plural(cobrar.indicadores.clientes, 'cliente', 'clientes')" />
        <KpiCard etiqueta="En mora" :valor="formatMoney(cobrar.indicadores.en_mora)" tono="rojo"
                 :detalle="plural(cobrar.indicadores.clientes_mora, 'cliente', 'clientes')" />
        <KpiCard etiqueta="Más de 90 días" :valor="formatMoney(cobrar.indicadores.mas_90)" tono="rojo" detalle="Difícil cobro" />
      </div>
      <div class="filtros">
        <input v-model="q" class="input buscador" type="search" aria-label="Buscar clientes" placeholder="Nombre o documento del cliente">
      </div>
      <section class="tarjeta tarjeta-tabla" aria-label="Cuentas por cobrar">
        <div class="tabla-envoltura">
          <table v-if="cobrar?.clientes.length" class="tabla">
            <thead>
              <tr><th>Cliente</th><th class="num">Créditos</th><th class="num">Saldo</th>
                <th v-for="t in cobrar.tramos" :key="t.codigo" class="num">{{ t.nombre }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in cobrar.clientes" :key="c.cliente_id" tabindex="0" @click="router.push({ name: 'creditos', query: { cliente: c.cliente_id } })"
                  @keydown.enter="router.push({ name: 'creditos', query: { cliente: c.cliente_id } })">
                <td><strong>{{ c.cliente }}</strong><small v-if="c.dias_mora" class="sub rojo">{{ c.dias_mora }} días en mora</small></td>
                <td class="num">{{ c.creditos }}</td>
                <td class="num"><strong>{{ formatMoney(c.saldo) }}</strong></td>
                <td v-for="t in cobrar.tramos" :key="t.codigo" class="num" :class="c[t.codigo] ? TONOS_TRAMO[t.codigo] : ''">
                  {{ c[t.codigo] ? formatMoney(c[t.codigo]) : '—' }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr><th>Total</th><th /><th class="num">{{ formatMoney(cobrar.indicadores.por_cobrar) }}</th>
                <th v-for="t in cobrar.tramos" :key="t.codigo" class="num">{{ formatMoney(t.valor) }}</th></tr>
            </tfoot>
          </table>
          <p v-else class="vacio">{{ !cobrar ? 'Cargando…' : 'Ningún cliente debe. Las ventas a crédito se hacen desde la caja.' }}</p>
        </div>
      </section>
    </template>

    <!-- ===== Bancos ===== -->
    <template v-else>
      <div v-if="bancos" class="kpis">
        <KpiCard etiqueta="Saldo en bancos" :valor="formatMoney(bancos.total)" tono="verde" :detalle="plural(cuentasActivas.length, 'cuenta activa', 'cuentas activas')" />
      </div>
      <div class="dos-tercios">
        <section class="tarjeta tarjeta-tabla" aria-label="Movimientos">
          <div class="cabeza">
            <h2>{{ banco ? banco.cuenta.nombre : 'Movimientos' }}</h2>
            <button v-if="banco && puedeBancos" class="btn btn-secundario btn-sm" type="button"
                    @click="movimiento = { tipo: 'ingreso', valor: '', motivo: '', fecha: hoy(), clave: nuevaClave() }">Registrar movimiento</button>
          </div>
          <div class="tabla-envoltura">
            <table v-if="banco?.movimientos.length" class="tabla">
              <thead><tr><th>Fecha</th><th>Movimiento</th><th class="num">Valor</th><th class="num">Saldo</th></tr></thead>
              <tbody>
                <tr v-for="m in banco.movimientos" :key="m.id">
                  <td class="nowrap">{{ dia(m.fecha) }}</td>
                  <td>{{ m.tipo_nombre }}<small class="sub">{{ m.motivo }} · {{ m.usuario }}</small></td>
                  <td class="num" :class="m.valor < 0 ? 'rojo' : 'verde'">{{ m.valor < 0 ? '−' : '+' }}{{ formatMoney(Math.abs(m.valor)) }}</td>
                  <td class="num">{{ formatMoney(m.saldo) }}</td>
                </tr>
              </tbody>
            </table>
            <p v-else class="vacio">{{ !bancos ? 'Cargando…' : bancos.cuentas.length ? 'Esta cuenta no tiene movimientos.' : 'No hay cuentas bancarias. Crea la primera con «+ Nueva cuenta».' }}</p>
          </div>
        </section>
        <aside v-if="bancos?.cuentas.length" class="tarjeta detalle" aria-labelledby="t-bancos">
          <h2 id="t-bancos">Cuentas</h2>
          <ul class="lista-datos cuentas" aria-label="Cuentas bancarias">
            <li v-for="c in bancos.cuentas" :key="c.id" :class="{ elegida: banco?.cuenta.id === c.id, inactiva: !c.activo }">
              <button class="enlace-fila" type="button" @click="verBanco(c.id)">
                <span>{{ c.nombre }}<small class="sub">{{ c.tipo_nombre }}{{ c.numero_final ? ` · termina en ${c.numero_final}` : '' }}{{ c.activo ? '' : ' · inactiva' }}</small></span>
                <strong :class="{ rojo: c.saldo < 0 }">{{ formatMoney(c.saldo) }}</strong>
              </button>
              <button v-if="puedeBancos" class="enlace" type="button" :aria-label="`Editar ${c.nombre}`" @click="abrirCuenta(c)">Editar</button>
            </li>
          </ul>
          <p class="muted nota">El saldo es la suma de los movimientos: no se edita. La conciliación con el extracto llega más adelante.</p>
        </aside>
      </div>
    </template>

    <AppModal :open="Boolean(anulando)" title="Anular pago" width="28rem" @close="anulando = null">
      <form v-if="anulando" class="form-dialogo" @submit.prevent="anularPago">
        <p>El pago de {{ formatMoney(anulando.valor) }} no se borra: queda anulado con el motivo, el dinero vuelve a {{ anulando.cuenta }} y el saldo de la factura se reabre.</p>
        <div class="field">
          <label for="anular-pago-motivo">Motivo</label>
          <textarea id="anular-pago-motivo" v-model="motivo" class="input" rows="3" maxlength="200" />
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anulando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || motivo.trim().length < 5">Anular pago</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="Boolean(nuevaCuenta)" :title="nuevaCuenta?.cuenta_bancaria_id ? 'Editar cuenta' : 'Nueva cuenta bancaria'" width="30rem" @close="nuevaCuenta = null">
      <form v-if="nuevaCuenta" class="form-dialogo" @submit.prevent="guardarCuenta">
        <div class="field"><label for="cb-nombre">Nombre</label>
          <input id="cb-nombre" v-model="nuevaCuenta.nombre" class="input" maxlength="60" placeholder="Bancolombia · cuenta empresa"></div>
        <div class="dos">
          <div class="field"><label for="cb-banco">Banco</label><input id="cb-banco" v-model="nuevaCuenta.banco" class="input" maxlength="60"></div>
          <div class="field"><label for="cb-tipo">Tipo</label>
            <select id="cb-tipo" v-model="nuevaCuenta.tipo" class="input">
              <option v-for="t in bancos?.tipos || []" :key="t.codigo" :value="t.codigo">{{ t.nombre }}</option>
            </select></div>
        </div>
        <div class="field"><label for="cb-numero">Número (se guardan los últimos 4 dígitos)</label>
          <input id="cb-numero" v-model="nuevaCuenta.numero_final" class="input" maxlength="30" inputmode="numeric"></div>
        <template v-if="!nuevaCuenta.cuenta_bancaria_id">
          <div class="field"><label for="cb-saldo">Saldo inicial</label>
            <input id="cb-saldo" v-model="nuevaCuenta.saldo_inicial" class="input" type="number" inputmode="numeric" placeholder="0"></div>
          <div v-if="Number(nuevaCuenta.saldo_inicial)" class="field"><label for="cb-motivo">De dónde sale el saldo inicial</label>
            <input id="cb-motivo" v-model="nuevaCuenta.motivo" class="input" maxlength="200" placeholder="Extracto al 30 de noviembre"></div>
        </template>
        <label v-else class="check"><input v-model="nuevaCuenta.activo" type="checkbox"> Activa</label>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="nuevaCuenta = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || nuevaCuenta.nombre.trim().length < 2">Guardar cuenta</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="Boolean(movimiento)" :title="`Movimiento · ${banco?.cuenta.nombre || ''}`" width="28rem" @close="movimiento = null">
      <form v-if="movimiento" class="form-dialogo" @submit.prevent="guardarMovimiento">
        <div class="chips" role="radiogroup" aria-label="Tipo de movimiento">
          <button v-for="[t, n] in [['ingreso', 'Ingreso'], ['egreso', 'Egreso']]" :key="t" type="button" role="radio" class="chip"
                  :class="{ activo: movimiento.tipo === t }" :aria-checked="movimiento.tipo === t" @click="movimiento.tipo = t">{{ n }}</button>
        </div>
        <div class="dos">
          <div class="field"><label for="mb-valor">Valor</label>
            <input id="mb-valor" v-model="movimiento.valor" class="input" type="number" min="1" inputmode="numeric"></div>
          <div class="field"><label for="mb-fecha">Fecha</label>
            <input id="mb-fecha" v-model="movimiento.fecha" class="input" type="date" :max="hoy()"></div>
        </div>
        <div class="field"><label for="mb-motivo">Motivo</label>
          <input id="mb-motivo" v-model="movimiento.motivo" class="input" maxlength="200" placeholder="Consignación de la caja, comisión del banco…"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="movimiento = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || !(Number(movimiento.valor) > 0) || movimiento.motivo.trim().length < 5">Registrar</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.pestanas {
  margin-bottom: 16px;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.filtros {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.buscador {
  width: min(100%, 340px);
}

.detalle {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.detalle h2,
.cabeza h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.form-pago,
.form-dialogo {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-dialogo p {
  margin: 0;
}

.field .input {
  width: 100%;
}

.dos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.etiqueta {
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.subir {
  align-self: flex-start;
  cursor: pointer;
}

.aviso-sobregiro {
  margin: 0;
  color: var(--ambar);
  font-size: 13px;
  font-weight: 600;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.rojo,
.sub.rojo {
  color: var(--rojo);
}

.verde {
  color: var(--verde);
}

.ambar {
  color: var(--ambar);
}

.pagos li {
  align-items: flex-start;
}

.anulado span:first-child {
  color: var(--texto-apagado);
}

.tachado {
  text-decoration: line-through;
  color: var(--texto-apagado);
}

.acciones-pago {
  display: flex;
  gap: 12px;
  margin-top: 4px;
}

.cuentas li {
  gap: 8px;
}

.enlace-fila {
  display: flex;
  flex: 1;
  justify-content: space-between;
  gap: 8px;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.cuentas li.elegida .enlace-fila span {
  color: var(--marca);
  font-weight: 600;
}

.cuentas li.inactiva {
  opacity: 0.6;
}

.nota {
  margin: 0;
  font-size: 13px;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}

.tabla tbody tr[tabindex] {
  cursor: pointer;
}

.tabla tfoot th {
  padding: 10px 14px;
  border-top: 1px solid var(--divisor);
}
</style>
