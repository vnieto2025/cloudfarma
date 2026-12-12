<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { descargar, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import RegistrarGastoDialog from '@/components/gastos/RegistrarGastoDialog.vue'

// Gastos (11-08, boceto 18): gastos pagados desde la caja, la caja menor o el banco, con los retiros e ingresos de caja en la
// misma tabla. Indicadores del mes, gastos por categoría y el panel de caja menor (fondo = gastado + saldo) con su reembolso.
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const FILTROS = [['todos', 'Todos'], ['caja_menor', 'Caja menor'], ['caja', 'Pagados desde caja'], ['banco', 'Pagados por banco'],
  ['movimientos_caja', 'Retiros e ingresos de caja'], ['sin_soporte', 'Sin soporte']]
const SOPORTE = { pdf: ['PDF', 'azul'], jpg: ['Foto', 'verde'] }

const sedeId = ref(auth.usuario?.sedes?.[0]?.id || null)
const q = ref('')
const filtro = ref('todos')
const lista = ref(null)
const resumen = ref(null)
const registrando = ref(false)
const anulando = ref(null)
const motivo = ref('')
const categorias = ref(null)
const nuevaCategoria = ref('')
const cajaMenor = ref(null) // formulario del fondo
const reembolso = ref(null) // { ctx, origen, cuenta_bancaria_id, clave }

const puedeRegistrar = computed(() => auth.can('gastos.registrar'))
const puedeAnular = computed(() => auth.can('gastos.anular'))
const puedeConfigurar = computed(() => auth.can('gastos.configurar'))
const menor = computed(() => resumen.value?.caja_menor || null)
const maximoCategoria = computed(() => Math.max(1, ...(resumen.value?.por_categoria || []).map((c) => c.valor)))
const mes = computed(() => {
  if (!resumen.value) return ''
  const [y, m] = String(resumen.value.mes).split('-').map(Number)
  const texto = new Date(y, m - 1, 1).toLocaleDateString('es-CO', { month: 'long', year: 'numeric' })
  return texto.charAt(0).toUpperCase() + texto.slice(1)
})

function dia(valor) {
  const [y, m, d] = String(valor).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }).replace('.', '')
}

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`
}

// ---------- Carga ----------

async function cargarLista() {
  lista.value = await quiet(() => postData('/gasto/list', { sede_id: sedeId.value, filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
}

async function cargarResumen() {
  resumen.value = await quiet(() => postData('/gasto/resumen', { sede_id: sedeId.value }))
}

async function cargar() {
  await Promise.all([cargarLista(), cargarResumen()])
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(cargarLista, 300)
})
watch(filtro, cargarLista)

// ---------- Acciones de la tabla ----------

async function verSoporte(g) {
  const r = await attempt(() => postData('/gasto/soporte', { gasto_id: g.id }))
  if (!r) return
  const blob = await (await fetch(r.archivo)).blob()
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

async function anular() {
  const g = anulando.value
  const r = await attempt(() => postData('/gasto/anular', { gasto_id: g.id, motivo: motivo.value.trim() }, { entidad: 'gasto', entidadId: g.id }),
                          { success: 'Gasto anulado: el dinero volvió a su origen.' })
  if (!r) return
  anulando.value = null
  motivo.value = ''
  await cargar()
}

async function exportar() {
  await attempt(() => descargar('/gasto/exportar', { sede_id: sedeId.value, filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }),
                { success: 'Gastos exportados.' })
}

// ---------- Categorías ----------

async function abrirCategorias() {
  nuevaCategoria.value = ''
  categorias.value = await quiet(() => postData('/gasto/categorias'))
}

async function guardarCategoria(c) {
  const r = await attempt(() => postData('/gasto/guardar_categoria', c.id ? { categoria_id: c.id, nombre: c.nombre.trim(), activo: c.activo }
    : { nombre: nuevaCategoria.value.trim() }), { success: 'Categoría guardada.' })
  if (!r) return
  nuevaCategoria.value = ''
  categorias.value = await quiet(() => postData('/gasto/categorias'))
}

// ---------- Caja menor ----------

function configurarCajaMenor() {
  cajaMenor.value = { fondo: String(menor.value?.fondo || ''), activo: menor.value?.activo ?? true }
}

async function guardarCajaMenor() {
  const f = cajaMenor.value
  const r = await attempt(() => postData('/gasto/guardar_caja_menor', { sede_id: sedeId.value, fondo: Number(f.fondo) || 0, activo: f.activo }),
                          { success: 'Caja menor guardada.' })
  if (!r) return
  cajaMenor.value = null
  await cargarResumen()
}

async function abrirReembolso() {
  const ctx = await quiet(() => postData('/gasto/contexto', { sede_id: sedeId.value }))
  if (!ctx) return
  reembolso.value = { ctx, origen: ctx.caja ? 'caja' : 'banco', cuenta_bancaria_id: ctx.bancos[0]?.id || '', clave: nuevaClave() }
}

const reembolsoListo = computed(() => {
  const r = reembolso.value
  if (!r) return false
  if (r.origen === 'caja') return Boolean(r.ctx.caja) && r.ctx.caja.efectivo >= (menor.value?.gastado || 0)
  return Boolean(r.cuenta_bancaria_id)
})

async function reembolsar() {
  const r = reembolso.value
  const hecho = await attempt(() => postData('/gasto/reembolsar', { sede_id: sedeId.value, origen: r.origen,
    ...(r.origen === 'banco' ? { cuenta_bancaria_id: r.cuenta_bancaria_id } : {}) }, { headers: { 'Idempotency-Key': r.clave } }),
  { success: (d) => `Caja menor reembolsada: queda en ${formatMoney(d.saldo)}.` })
  if (!hecho) return
  reembolso.value = null
  await cargar()
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Dinero" titulo="Gastos" subtitulo="Gastos, caja menor y retiros de caja">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button class="btn btn-secundario" type="button" :disabled="busy" @click="exportar">Exportar</button>
      <button v-if="puedeConfigurar" class="btn btn-secundario" type="button" @click="abrirCategorias">Categorías</button>
      <button v-if="puedeRegistrar" class="btn" type="button" @click="registrando = true">+ Registrar gasto</button>
    </PageHeader>

    <div v-if="resumen" class="kpis">
      <KpiCard etiqueta="Gastos del mes" :valor="formatMoney(resumen.gastos_mes)" :detalle="plural(resumen.numero_gastos, 'gasto', 'gastos')" />
      <KpiCard etiqueta="Saldo caja menor" :valor="menor ? formatMoney(menor.saldo) : 'Sin caja menor'" tono="verde"
               :detalle="menor?.ultimo_reembolso ? `Último reembolso ${formatFechaHora(menor.ultimo_reembolso.fecha)}` : 'Sin reembolsos'" />
      <KpiCard etiqueta="Retiros de caja hoy" :valor="formatMoney(resumen.retiros_hoy.valor)" :detalle="plural(resumen.retiros_hoy.cantidad, 'retiro', 'retiros')" />
      <KpiCard etiqueta="Sin soporte adjunto" :valor="String(resumen.sin_soporte)" :tono="resumen.sin_soporte ? 'ambar' : 'verde'"
               :detalle="`Obligatorio desde ${formatMoney(resumen.soporte_obligatorio_desde)}`" />
    </div>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar concepto" placeholder="Buscar concepto">
      <div class="chips" role="group" aria-label="Filtro">
        <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
      </div>
    </div>

    <div class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Gastos">
        <div class="tabla-envoltura">
          <table v-if="lista?.gastos.length" class="tabla">
            <thead>
              <tr><th>Fecha</th><th>Concepto</th><th>Categoría</th><th>Pagado desde</th><th>Método</th><th class="num">Valor</th><th>Soporte</th><th><span class="visually-hidden">Acciones</span></th></tr>
            </thead>
            <tbody>
              <tr v-for="g in lista.gastos" :key="`${g.clase}-${g.id}`" :class="{ anulado: g.anulado }">
                <td class="nowrap">{{ dia(g.fecha) }}</td>
                <td>
                  <strong :class="{ tachado: g.anulado }">{{ g.concepto }}</strong>
                  <small v-if="g.anulado" class="sub rojo">Anulado: {{ g.motivo_anulacion }}</small>
                  <small v-else-if="g.beneficiario" class="sub">{{ g.beneficiario }}</small>
                </td>
                <td>{{ g.categoria }}</td>
                <td>{{ g.pagado_desde }}</td>
                <td>{{ g.metodo }}</td>
                <td class="num" :class="{ verde: g.clase === 'ingreso' }">{{ g.clase === 'ingreso' ? '+' : '' }}{{ formatMoney(g.valor) }}</td>
                <td>
                  <button v-if="g.soporte" class="badge boton-badge" :class="SOPORTE[g.soporte][1]" type="button"
                          :aria-label="`Ver soporte de ${g.concepto}`" @click="verSoporte(g)">{{ SOPORTE[g.soporte][0] }}</button>
                  <span v-else-if="g.autorizado" class="badge morado">Autorizado</span>
                  <span v-else-if="g.clase === 'gasto'" class="badge ambar">Sin soporte</span>
                  <span v-else class="muted">—</span>
                </td>
                <td>
                  <button v-if="g.clase === 'gasto' && !g.anulado && puedeAnular" class="enlace" type="button"
                          :aria-label="`Anular ${g.concepto}`" @click="anulando = g; motivo = ''">Anular</button>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-else class="vacio">{{ !lista ? 'Cargando…' : q || filtro !== 'todos' ? 'Nada con esos filtros en el mes.' : 'No hay gastos este mes. Regístralos con «+ Registrar gasto».' }}</p>
        </div>
      </section>

      <aside v-if="resumen" class="tarjeta panel" aria-labelledby="t-categorias">
        <h2 id="t-categorias">Gastos por categoría</h2>
        <p class="muted subtitulo">{{ mes }}</p>
        <ul v-if="resumen.por_categoria.length" class="barras" aria-label="Gastos por categoría">
          <li v-for="c in resumen.por_categoria" :key="c.categoria">
            <div class="barra-cabeza"><span>{{ c.categoria }}</span><strong>{{ formatMoney(c.valor) }}</strong></div>
            <div class="barra-pista" aria-hidden="true"><span class="barra" :style="{ width: `${Math.max(2, (c.valor / maximoCategoria) * 100)}%` }" /></div>
          </li>
        </ul>
        <p v-else class="muted">Sin gastos este mes.</p>

        <p class="etiqueta-seccion">Caja menor</p>
        <template v-if="menor">
          <ul class="lista-datos">
            <li><span>Fondo asignado</span><strong>{{ formatMoney(menor.fondo) }}</strong></li>
            <li><span>Gastado</span><strong>{{ formatMoney(menor.gastado) }}</strong></li>
            <li><span>Saldo</span><strong>{{ formatMoney(menor.saldo) }}</strong></li>
          </ul>
          <p v-if="!menor.activo" class="muted">La caja menor está inactiva.</p>
          <div v-if="puedeConfigurar" class="acciones">
            <button class="btn" type="button" :disabled="!menor.gastado || !menor.activo" @click="abrirReembolso">Reembolsar caja menor</button>
            <button class="btn btn-secundario" type="button" @click="configurarCajaMenor">Fondo</button>
          </div>
        </template>
        <template v-else>
          <p class="muted">Esta sede no tiene caja menor.</p>
          <button v-if="puedeConfigurar" class="btn btn-secundario" type="button" @click="configurarCajaMenor">Asignar caja menor</button>
        </template>
      </aside>
    </div>

    <RegistrarGastoDialog :open="registrando" :sede-id="sedeId" @close="registrando = false" @registrado="cargar" />

    <AppModal :open="Boolean(anulando)" title="Anular gasto" width="28rem" @close="anulando = null">
      <form v-if="anulando" class="form-dialogo" @submit.prevent="anular">
        <p>El gasto de {{ formatMoney(anulando.valor) }} no se borra: queda anulado con el motivo y el dinero vuelve a {{ anulando.pagado_desde }}.</p>
        <div class="field">
          <label for="anular-gasto-motivo">Motivo</label>
          <textarea id="anular-gasto-motivo" v-model="motivo" class="input" rows="3" maxlength="200" />
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anulando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || motivo.trim().length < 5">Anular gasto</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="Boolean(categorias)" title="Categorías de gasto" width="30rem" @close="categorias = null">
      <div v-if="categorias" class="form-dialogo">
        <ul class="categorias">
          <li v-for="c in categorias" :key="c.id" :class="{ inactiva: !c.activo }">
            <input v-model="c.nombre" class="input" maxlength="40" :aria-label="`Nombre de ${c.nombre}`">
            <label class="check"><input v-model="c.activo" type="checkbox"> Activa</label>
            <button class="btn btn-secundario btn-sm" type="button" :disabled="busy || c.nombre.trim().length < 2" @click="guardarCategoria(c)">Guardar</button>
          </li>
        </ul>
        <form class="nueva" @submit.prevent="guardarCategoria({})">
          <input v-model="nuevaCategoria" class="input" maxlength="40" aria-label="Nueva categoría" placeholder="Nueva categoría">
          <button class="btn" type="submit" :disabled="busy || nuevaCategoria.trim().length < 2">Agregar</button>
        </form>
        <p class="muted nota">Una categoría con gastos no se borra: se inactiva y deja de aparecer al registrar.</p>
      </div>
    </AppModal>

    <AppModal :open="Boolean(cajaMenor)" title="Caja menor" width="26rem" @close="cajaMenor = null">
      <form v-if="cajaMenor" class="form-dialogo" @submit.prevent="guardarCajaMenor">
        <div class="field">
          <label for="cm-fondo">Fondo asignado</label>
          <input id="cm-fondo" v-model="cajaMenor.fondo" class="input" type="number" min="0" inputmode="numeric">
          <small class="muted">Subir o bajar el fondo queda como un movimiento de la caja menor.</small>
        </div>
        <label v-if="menor" class="check"><input v-model="cajaMenor.activo" type="checkbox"> Activa</label>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="cajaMenor = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || cajaMenor.fondo === ''">Guardar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="Boolean(reembolso)" title="Reembolsar caja menor" width="28rem" @close="reembolso = null">
      <form v-if="reembolso && menor" class="form-dialogo" @submit.prevent="reembolsar">
        <p>Se reponen <strong>{{ formatMoney(menor.gastado) }}</strong> para que la caja menor vuelva a su fondo de {{ formatMoney(menor.fondo) }}.</p>
        <div class="chips" role="radiogroup" aria-label="Pagar el reembolso desde">
          <button v-if="reembolso.ctx.caja" type="button" role="radio" class="chip" :class="{ activo: reembolso.origen === 'caja' }"
                  :aria-checked="reembolso.origen === 'caja'" @click="reembolso.origen = 'caja'">{{ reembolso.ctx.caja.nombre }} (efectivo)</button>
          <button v-if="reembolso.ctx.bancos.length" type="button" role="radio" class="chip" :class="{ activo: reembolso.origen === 'banco' }"
                  :aria-checked="reembolso.origen === 'banco'" @click="reembolso.origen = 'banco'">Banco</button>
        </div>
        <p v-if="!reembolso.ctx.caja && !reembolso.ctx.bancos.length" class="muted">Abre tu turno de caja o crea una cuenta bancaria para reembolsar.</p>
        <p v-else-if="reembolso.origen === 'caja' && reembolso.ctx.caja && reembolso.ctx.caja.efectivo < menor.gastado" class="error-form" role="alert">
          En la caja hay {{ formatMoney(reembolso.ctx.caja.efectivo) }}: no alcanza.</p>
        <div v-if="reembolso.origen === 'banco'" class="field">
          <label for="re-banco">Cuenta</label>
          <select id="re-banco" v-model="reembolso.cuenta_bancaria_id" class="input">
            <option v-for="b in reembolso.ctx.bancos" :key="b.id" :value="b.id">{{ b.nombre }}</option>
          </select>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="reembolso = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || !reembolsoListo">Reembolsar {{ formatMoney(menor.gastado) }}</button>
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
  width: min(100%, 300px);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.subtitulo {
  margin: -6px 0 4px;
  font-size: 13px;
}

/* Barras horizontales: una sola serie, etiqueta y valor en tinta de texto, la barra solo marca la magnitud */
.barras {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.barra-cabeza {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
  font-size: 13px;
}

.barra-cabeza span {
  color: var(--texto-secundario);
}

.barra-pista {
  height: 8px;
  border-radius: 4px;
  background: var(--divisor);
}

.barra {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--marca);
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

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

.categorias {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.categorias li {
  display: grid;
  grid-template-columns: 1fr auto auto;
  align-items: center;
  gap: 10px;
}

.categorias li.inactiva .input {
  color: var(--texto-apagado);
}

.nueva {
  display: flex;
  gap: 10px;
}

.nueva .input {
  flex: 1;
}

.nota {
  margin: 0;
  font-size: 13px;
}

.boton-badge {
  border: 0;
  font-family: inherit;
  cursor: pointer;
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

.tachado {
  text-decoration: line-through;
  color: var(--texto-apagado);
}

.anulado td {
  color: var(--texto-apagado);
}

.error-form {
  color: var(--rojo);
  font-weight: 600;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}
</style>
