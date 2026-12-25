<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { descargar, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora } from '@/utils/format'
import { imprimirAbono } from '@/utils/tiquete'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import AbonoDialog from '@/components/creditos/AbonoDialog.vue'

// Créditos a clientes (F3 bloque 3, boceto 12): ventas a crédito, plan de pagos y abonos. El saldo es siempre la venta
// menos los abonos válidos; el estado (al día, vence, en mora) lo calcula el servidor. Un abono no se borra: se anula con motivo.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const datos = ref(null)
const q = ref('')
const filtro = ref(['al_dia', 'vence_semana', 'en_mora', 'pagados'].includes(route.query.filtro) ? route.query.filtro : 'todos')
const elegido = ref(null)
const abonando = ref(null) // { creditos, creditoId, cliente }
const anulando = ref(null) // abono
const motivo = ref('')

const FILTROS = [['todos', 'Todos'], ['al_dia', 'Al día'], ['vence_semana', 'Vencen esta semana'], ['en_mora', 'En mora'], ['pagados', 'Pagados']]
const TONOS = { al_dia: 'verde', vence_hoy: 'ambar', vence_semana: 'ambar', en_mora: 'rojo', pagado: '' }
const TONOS_CUOTA = { pagada: 'verde', parcial: 'ambar', vencida: 'rojo', pendiente: '' }
const NOMBRES_CUOTA = { pagada: 'Pagada', parcial: 'Abonada en parte', vencida: 'Vencida', pendiente: 'Pendiente' }
const puedeAbonar = computed(() => auth.can('creditos.abonar'))
const puedeAnular = computed(() => Boolean(auth.usuario?.permisos?.['creditos.anular_abono']))
const conSaldo = computed(() => (datos.value?.creditos || []).filter((c) => c.saldo > 0))

function dia(valor) {
  if (!valor) return '—'
  const [y, m, d] = String(valor).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
}

function textoEstado(c) {
  return c.estado === 'en_mora' ? `En mora ${c.dias_mora} ${c.dias_mora === 1 ? 'día' : 'días'}` : c.estado_nombre
}

async function cargar() {
  datos.value = await quiet(() => postData('/credito/list', { filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}),
                                                              ...(route.query.cliente ? { cliente_id: route.query.cliente } : {}) }))
  const id = route.query.c || elegido.value?.id || datos.value?.creditos[0]?.id
  if (id) await ver(id)
  else elegido.value = null
}

async function ver(id) {
  elegido.value = await quiet(() => postData('/credito/get', { credito_id: id }))
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(cargar, 300)
})
watch(filtro, cargar)
watch(() => route.query.c, (id) => { if (id && id !== elegido.value?.id) ver(id) })
watch(() => route.query.cliente, cargar)

function abrirAbono(credito = null) {
  if (credito) {
    abonando.value = { creditos: [{ id: credito.id, venta: credito.venta.numero, saldo: credito.saldo, proxima: credito.proxima && { valor: credito.proxima.pendiente } }],
                       creditoId: credito.id, cliente: credito.cliente.nombre }
    return
  }
  abonando.value = { creditos: conSaldo.value.map((c) => ({ id: c.id, venta: `${c.cliente} · ${c.venta || 'venta'}`, saldo: c.saldo, proxima: c.proxima })),
                     creditoId: elegido.value?.saldo > 0 ? elegido.value.id : '', cliente: '' }
}

async function abonoHecho(r) {
  await cargar()
  if (r.credito_id) await ver(r.credito_id)
}

async function anular() {
  const abono = anulando.value
  const r = await attempt(() => postData('/credito/anular_abono', { abono_id: abono.id, motivo: motivo.value.trim() }, { entidad: 'abono', entidadId: abono.id }),
                          { success: 'Abono anulado. Queda en el historial.' })
  if (!r) return
  anulando.value = null
  motivo.value = ''
  elegido.value = r
  await cargar()
}

async function imprimir(abono) {
  const c = await attempt(() => postData('/credito/abono_comprobante', { abono_id: abono.id }))
  if (c) imprimirAbono(c)
}

// Recordatorio por WhatsApp (wa.me): abre la conversación con el texto listo; no se envía nada desde el servidor
const enlaceWhatsapp = computed(() => {
  const c = elegido.value
  const telefono = String(c?.cliente.telefono || '').replace(/\D/g, '')
  if (!c || c.saldo <= 0 || telefono.length < 7) return null
  const numero = telefono.length === 10 ? `57${telefono}` : telefono
  const empresa = auth.usuario?.empresa?.nombre || 'la droguería'
  const cuota = c.proxima ? ` La próxima cuota es de ${formatMoney(c.proxima.pendiente)} y vence el ${dia(c.proxima.vence_en)}.` : ''
  const texto = `Hola, ${c.cliente.nombre.split(' ')[0]}. Le recordamos desde ${empresa} que tiene un saldo de ${formatMoney(c.saldo)} `
    + `${c.venta.id ? `por la compra ${c.venta.numero || ''}` : `por la cuenta ${(c.venta.numero || '').replace('Saldo inicial · ', '')}`}.${cuota} Gracias.`
  return `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`
})

async function exportar() {
  await attempt(() => descargar('/credito/exportar', { filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Vender" titulo="Créditos a clientes" subtitulo="Ventas a crédito, planes de pago y abonos">
      <button class="btn btn-secundario" type="button" :disabled="busy" @click="exportar">Exportar</button>
      <button v-if="puedeAbonar" class="btn" type="button" :disabled="!conSaldo.length" @click="abrirAbono()">Registrar abono</button>
    </PageHeader>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar créditos" placeholder="Buscar cliente o documento">
      <div class="chips" role="group" aria-label="Estado">
        <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
      </div>
      <button v-if="route.query.cliente" class="chip activo" type="button" @click="router.replace({ name: 'creditos' })">
        Solo {{ datos?.creditos[0]?.cliente || 'un cliente' }} ×</button>
    </div>

    <div v-if="datos" class="kpis">
      <KpiCard etiqueta="Cartera total" :valor="formatMoney(datos.indicadores.cartera)" />
      <KpiCard etiqueta="En mora" :valor="formatMoney(datos.indicadores.en_mora)" tono="rojo"
               :detalle="`${datos.indicadores.creditos_en_mora} ${datos.indicadores.creditos_en_mora === 1 ? 'crédito' : 'créditos'}`" />
      <KpiCard etiqueta="Vence esta semana" :valor="formatMoney(datos.indicadores.vence_semana)" tono="ambar" detalle="Cuotas por cobrar" />
      <KpiCard etiqueta="Recaudado este mes" :valor="formatMoney(datos.indicadores.recaudado_mes)" detalle="Abonos válidos" />
    </div>

    <div class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Créditos">
        <div class="tabla-envoltura">
          <table v-if="datos?.creditos.length" class="tabla">
            <thead><tr><th>Cliente</th><th>Venta</th><th>Plan</th><th>Pagado</th><th class="num">Saldo</th><th>Próxima cuota</th><th>Estado</th></tr></thead>
            <tbody>
              <tr v-for="c in datos.creditos" :key="c.id" :class="{ seleccionada: elegido?.id === c.id }" tabindex="0"
                  @click="router.replace({ name: 'creditos', query: { ...route.query, c: c.id } })"
                  @keydown.enter="router.replace({ name: 'creditos', query: { ...route.query, c: c.id } })">
                <td><strong>{{ c.cliente }}</strong></td>
                <td>{{ c.venta || '—' }}<small class="sub">{{ dia(c.fecha) }}</small></td>
                <td>{{ c.plan }}</td>
                <td class="nowrap">{{ formatMoney(c.pagado) }}<small class="sub">de {{ formatMoney(c.total) }}</small></td>
                <td class="num"><strong>{{ formatMoney(c.saldo) }}</strong></td>
                <td class="nowrap">{{ c.proxima ? dia(c.proxima.vence_en) : '—' }}</td>
                <td><span class="badge" :class="TONOS[c.estado]">{{ textoEstado(c) }}</span></td>
              </tr>
            </tbody>
          </table>
          <p v-else class="vacio">{{ !datos ? 'Cargando…' : q || filtro !== 'todos' ? 'Ningún crédito con esos filtros.' : 'Todavía no hay ventas a crédito. Se crean desde la caja con el método «Crédito a cliente».' }}</p>
        </div>
      </section>

      <aside v-if="elegido" class="tarjeta detalle" aria-labelledby="t-credito">
        <h2 id="t-credito">Plan de pagos</h2>
        <p class="muted">{{ elegido.cliente.nombre }} · {{ elegido.venta.numero || 'venta' }} · {{ elegido.plan_texto }}</p>
        <ul class="lista-datos">
          <li><span>Total del crédito</span><strong>{{ formatMoney(elegido.total) }}</strong></li>
          <li><span>Pagado</span><strong>{{ formatMoney(elegido.pagado) }}</strong></li>
          <li><span>Saldo</span><strong>{{ formatMoney(elegido.saldo) }}</strong></li>
          <li><span>Estado</span><span class="badge" :class="TONOS[elegido.estado]">{{ textoEstado(elegido) }}</span></li>
        </ul>
        <p class="etiqueta-seccion">Cuotas</p>
        <ul class="lista-datos" aria-label="Cuotas">
          <li v-for="cu in elegido.cuotas" :key="cu.numero">
            <span>{{ elegido.plan === 'libre' ? 'Fecha límite' : `Cuota ${cu.numero}` }} · {{ dia(cu.vence_en) }} · {{ formatMoney(cu.valor) }}</span>
            <span class="badge" :class="TONOS_CUOTA[cu.estado]">{{ NOMBRES_CUOTA[cu.estado] }}</span>
          </li>
        </ul>
        <p class="etiqueta-seccion">Abonos</p>
        <ul v-if="elegido.abonos.length" class="lista-datos abonos" aria-label="Abonos">
          <li v-for="a in elegido.abonos" :key="a.id" :class="{ anulado: a.anulado }">
            <span>
              {{ formatFechaHora(a.fecha) }} · {{ a.metodo }}<template v-if="a.referencia"> · {{ a.referencia }}</template>
              <small class="sub">Registró {{ a.usuario }}<template v-if="a.origen === 'devolucion'"> · por devolución</template></small>
              <small v-if="a.anulado" class="sub rojo">Anulado: {{ a.anulacion.motivo }} ({{ a.anulacion.usuario }}, {{ formatFechaHora(a.anulacion.fecha) }})</small>
              <span class="acciones-abono">
                <button class="enlace" type="button" @click="imprimir(a)">Comprobante</button>
                <button v-if="puedeAnular && !a.anulado && a.origen !== 'devolucion'" class="enlace" type="button"
                        @click="anulando = a; motivo = ''">Anular</button>
              </span>
            </span>
            <strong :class="{ tachado: a.anulado }">{{ formatMoney(a.valor) }}</strong>
          </li>
        </ul>
        <p v-else class="muted">Sin abonos todavía.</p>
        <p class="etiqueta-seccion">Condiciones</p>
        <ul class="lista-datos">
          <li><span>Interés</span><strong>{{ elegido.interes_valor ? `${elegido.interes_pct.toLocaleString('es-CO')} % · ${formatMoney(elegido.interes_valor)}` : 'Sin interés' }}</strong></li>
          <li><span>Fecha límite</span><strong>{{ dia(elegido.vence_en) }}</strong></li>
          <li><span>Registró</span><strong>{{ elegido.registro }}{{ elegido.con_supervisor ? ' · con supervisor' : '' }}</strong></li>
        </ul>
        <div class="acciones">
          <a v-if="enlaceWhatsapp" class="btn btn-secundario" :href="enlaceWhatsapp" target="_blank" rel="noopener">Recordatorio por WhatsApp</a>
          <button v-if="puedeAbonar && elegido.saldo > 0" class="btn" type="button" @click="abrirAbono(elegido)">Registrar abono</button>
        </div>
      </aside>
    </div>

    <AbonoDialog v-if="abonando" :creditos="abonando.creditos" :credito-id="abonando.creditoId" :cliente="abonando.cliente"
                 @cerrar="abonando = null" @hecho="abonoHecho" />

    <AppModal :open="Boolean(anulando)" title="Anular abono" width="28rem" @close="anulando = null">
      <form v-if="anulando" class="form-anular" @submit.prevent="anular">
        <p>El abono de {{ formatMoney(anulando.valor) }} del {{ formatFechaHora(anulando.fecha) }} no se borra: queda anulado con el motivo y
          el saldo del crédito vuelve a subir.</p>
        <div class="field">
          <label for="anular-motivo">Motivo</label>
          <textarea id="anular-motivo" v-model="motivo" class="input" rows="3" maxlength="300" />
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anulando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || motivo.trim().length < 5">Anular abono</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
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

.detalle h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.detalle > .muted {
  margin: 0;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.sub.rojo {
  color: var(--rojo);
}

.abonos li {
  align-items: flex-start;
}

.anulado span:first-child {
  color: var(--texto-apagado);
}

.tachado {
  text-decoration: line-through;
  color: var(--texto-apagado);
}

.acciones-abono {
  display: flex;
  gap: 12px;
  margin-top: 4px;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 6px;
}

.form-anular {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-anular p {
  margin: 0;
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
</style>
