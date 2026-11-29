<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import OperacionDialog from '@/components/OperacionDialog.vue'
import ImportarProductos from '@/components/ImportarProductos.vue'

// Lotes y vencimientos (modulos/11-05, boceto aprobado): semáforo, filtros y "Mover a cuarentena".
// La liquidación automática llega con el módulo de promociones.
const auth = useAuthStore()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const FILTROS = [['todos', 'Todos'], ['por_vencer', 'Por vencer'], ['vencidos', 'Vencidos'], ['cuarentena', 'En cuarentena']]
const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const filtro = ref('todos')
const q = ref('')
const datos = ref(null)
const ubicaciones = ref([])
const mover = ref(null)
const operacion = ref(null)
const importar = ref(false)
const traslados = ref([])
const anular = ref(null)

const verCostos = computed(() => auth.can('ver.costos'))
const puedeMover = computed(() => auth.can('inventario.trasladar'))
const semaforo = computed(() => datos.value?.semaforo || { rojo_dias: 30, ambar_dias: 90 })

async function load() {
  datos.value = await quiet(() => postData('/inventario/lotes', { sede_id: sedeId.value, filtro: filtro.value, q: q.value || null }))
  traslados.value = ((await quiet(() => postData('/inventario/traslados'))) || []).filter((t) => t.estado === 'en_transito')
}

function origen(l) {
  return { producto_id: l.producto_id, producto: l.producto, lote_id: l.lote_id, lote: l.lote, ubicacion_id: l.ubicacion_id, ubicacion: l.ubicacion,
           unidades: l.unidades, cantidad: l.cantidad }
}

async function hecho() {
  operacion.value = null
  await load()
}

async function recibir(t) {
  if (await attempt(() => postData('/inventario/traslado_recibir', { traslado_id: t.id }, { headers: { 'Idempotency-Key': nuevaClave() } }),
    { success: 'Traslado recibido: ya está en el inventario.' }) !== undefined) await load()
}

async function confirmarAnular() {
  const r = await attempt(() => postData('/inventario/traslado_anular', { traslado_id: anular.value.id, motivo: anular.value.motivo },
    { headers: { 'Idempotency-Key': anular.value.clave } }), { success: 'Traslado anulado: las unidades volvieron al origen.' })
  if (r === undefined) return
  anular.value = null
  await load()
}

let espera
watch([filtro, q], () => {
  clearTimeout(espera)
  espera = setTimeout(load, 250)
})

function lotes(n) {
  return `${n} ${n === 1 ? 'lote' : 'lotes'}`
}

function vence(l) {
  if (l.dias == null) return ['Sin vencimiento', '']
  if (l.dias < 0) return [`Vencido hace ${-l.dias} día${l.dias === -1 ? '' : 's'}`, 'vencido']
  if (l.dias === 0) return ['Vence hoy', 'rojo']
  return [`${l.dias} días`, { rojo: 'rojo', ambar: 'ambar', verde: 'verde' }[l.estado]]
}

function estado(l) {
  if (l.en_cuarentena) return ['En cuarentena', 'morado']
  if (!l.vendible) return ['No vendible', '']
  if (l.estado === 'vencido') return ['Bloqueado para venta', 'rojo']
  return ['Sin acción', '']
}

// Acción sugerida según el lote (RN-LOT-03): vencidos a cuarentena; lo que está en bodega y vence pronto, a exhibición
function accion(l) {
  if (!puedeMover.value || !l.vendible) return null
  if (l.estado === 'vencido') return { texto: 'Mover a cuarentena', destino: 'cuarentena' }
  if (l.estado === 'rojo' || l.estado === 'ambar') {
    if (/bodega/i.test(l.ubicacion)) return { texto: 'Pasar a exhibición', destino: 'exhibicion' }
  }
  return null
}

async function abrirMover(l, tipo) {
  if (!ubicaciones.value.length) {
    ubicaciones.value = ((await quiet(() => postData('/ubicacion/list', { sede_id: sedeId.value })))?.ubicaciones || [])
      .filter((u) => u.activo && !u.tiene_hijas)
  }
  const opciones = ubicaciones.value.filter((u) => u.id !== l.ubicacion_id && (tipo === 'cuarentena' ? u.condicion === 'cuarentena' : u.vendible))
  const sugerida = tipo === 'cuarentena' ? opciones[0] : opciones.sort((a, b) => a.prioridad_venta - b.prioridad_venta)[0]
  mover.value = { lote: l, tipo, opciones, destino_id: sugerida?.id || '', unidades: l.unidades, motivo: '', clave: nuevaClave() }
}

async function confirmarMover() {
  const m = mover.value
  const r = await attempt(() => postData('/inventario/mover', {
    lote_id: m.lote.lote_id, origen_id: m.lote.ubicacion_id, destino_id: m.destino_id, unidades: Number(m.unidades), motivo: m.motivo || null,
  }, { headers: { 'Idempotency-Key': m.clave } }), { success: m.tipo === 'cuarentena' ? 'Lote movido a cuarentena.' : 'Lote movido a exhibición.' })
  if (r === undefined) return
  mover.value = null
  await load()
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader contexto="Inventario" titulo="Lotes y vencimientos"
                :subtitulo="`${datos?.activos ?? '…'} lotes activos en ${datos?.sede?.nombre || ''} · sale primero el que vence antes`">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="load">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button v-if="auth.can('inventario.carga_inicial')" class="btn btn-secundario" type="button" @click="importar = true">Importar inventario</button>
      <button v-if="auth.can('inventario.carga_inicial')" class="btn btn-secundario" type="button" @click="operacion = { modo: 'carga' }">Cargar inventario</button>
      <button v-if="auth.can('inventario.ajustar')" class="btn btn-secundario" type="button" @click="operacion = { modo: 'ajuste' }">Ajuste</button>
      <button v-if="puedeMover" class="btn" type="button" @click="filtro = 'vencidos'">Mover a cuarentena</button>
    </PageHeader>

    <div v-if="datos" class="kpis">
      <KpiCard etiqueta="Vencidos" :valor="lotes(datos.kpis.vencido.lotes)" tono="rojo"
               :detalle="`${verCostos ? formatMoney(datos.kpis.vencido.valor_costo) + ' · ' : ''}bloqueados para venta`" />
      <KpiCard :etiqueta="`Menos de ${semaforo.rojo_dias} días`" :valor="lotes(datos.kpis.rojo.lotes)" tono="rojo"
               :detalle="verCostos ? formatMoney(datos.kpis.rojo.valor_costo) : 'Vender o liquidar primero'" />
      <KpiCard :etiqueta="`${semaforo.rojo_dias} a ${semaforo.ambar_dias} días`" :valor="lotes(datos.kpis.ambar.lotes)" tono="ambar"
               :detalle="verCostos ? formatMoney(datos.kpis.ambar.valor_costo) : 'Vigilar'" />
      <KpiCard :etiqueta="`Más de ${semaforo.ambar_dias} días`" :valor="lotes(datos.kpis.verde.lotes)" tono="verde" detalle="En orden" />
    </div>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar lotes" placeholder="Producto o número de lote">
      <div class="chips" role="group" aria-label="Filtros">
        <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
      </div>
    </div>

    <div v-if="datos" class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Lotes">
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Producto · lote</th><th>Ubicación</th><th>Cantidad</th><th>Vence</th><th v-if="verCostos" class="num">Valor a costo</th><th>Estado</th><th>Acción</th></tr></thead>
            <tbody>
              <tr v-for="l in datos.lotes" :key="`${l.lote_id}-${l.ubicacion_id}`">
                <td><button class="enlace-producto" type="button" @click="router.push({ name: 'productos', query: { p: l.producto_id } })">{{ l.producto }}</button>
                  <small class="sub">Lote {{ l.lote }}</small></td>
                <td>{{ l.ubicacion }}</td>
                <td class="nowrap">{{ l.cantidad }}</td>
                <td><span class="badge" :class="vence(l)[1]">{{ vence(l)[0] }}</span></td>
                <td v-if="verCostos" class="num">{{ formatMoney(l.valor_costo) }}</td>
                <td><span class="badge" :class="estado(l)[1]">{{ estado(l)[0] }}</span></td>
                <td class="acciones-fila">
                  <button v-if="accion(l)" class="enlace" type="button" @click="abrirMover(l, accion(l).destino)">{{ accion(l).texto }}</button>
                  <button v-if="auth.can('inventario.merma') && (l.estado === 'vencido' || !l.vendible)" class="enlace" type="button"
                          @click="operacion = { modo: 'merma', origen: origen(l) }">Dar de baja</button>
                  <button v-if="puedeMover && l.estado !== 'vencido'" class="enlace" type="button" @click="operacion = { modo: 'traslado', origen: origen(l) }">Trasladar</button>
                  <button v-if="auth.can('inventario.ajustar')" class="enlace" type="button" @click="operacion = { modo: 'ajuste', origen: origen(l) }">Ajustar</button>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-if="!datos.lotes.length" class="vacio">{{ filtro === 'todos' && !q ? 'Todavía no hay existencias. Carga el inventario inicial.' : 'Ningún lote con esos filtros.' }}</p>
        </div>
      </section>

      <div class="columna-derecha">
      <aside v-if="traslados.length" class="tarjeta panel" aria-labelledby="t-traslados">
        <h2 id="t-traslados">Traslados en camino</h2>
        <ul class="lista-datos">
          <li v-for="t in traslados" :key="t.id" class="traslado">
            <span><strong>{{ t.origen }} → {{ t.destino }}</strong>
              <small class="sub">{{ t.lineas.map((x) => `${x.producto} · ${x.lote} · ${x.unidades} u`).join('; ') }}</small></span>
            <span class="acciones-fila">
              <button v-if="t.puedo_recibir" class="btn btn-sm" type="button" :disabled="busy" @click="recibir(t)">Recibir</button>
              <button v-if="puedeMover" class="enlace" type="button" @click="anular = { ...t, motivo: '', clave: nuevaClave() }">Anular</button>
            </span>
          </li>
        </ul>
      </aside>
      <aside class="tarjeta panel" aria-labelledby="t-semaforo">
        <h2 id="t-semaforo">Semáforo de vencimiento</h2>
        <p class="etiqueta-seccion">Rangos</p>
        <ul class="lista-datos">
          <li><span>Vencido</span><span class="badge vencido">No se vende</span></li>
          <li><span>Faltan {{ semaforo.rojo_dias }} días o menos</span><span class="badge rojo">Rojo</span></li>
          <li><span>Faltan {{ semaforo.ambar_dias }} días o menos</span><span class="badge ambar">Ámbar</span></li>
          <li><span>Más tiempo</span><span class="badge verde">Verde</span></li>
        </ul>
        <p class="nota">Los lotes vencidos se bloquean solos en la caja. Al moverlos a cuarentena quedan fuera del inventario vendible.
          La liquidación automática por vencimiento llega con el módulo de promociones.</p>
        <RouterLink v-if="auth.can('config.empresa')" :to="{ name: 'config-empresa' }" class="btn btn-secundario">Cambiar los rangos</RouterLink>
      </aside>
      </div>
    </div>

    <OperacionDialog v-if="operacion" :modo="operacion.modo" :origen="operacion.origen" @cerrar="operacion = null" @hecho="hecho" />
    <ImportarProductos v-if="importar" base="/importacion_inventario" titulo="Importar inventario inicial desde Excel" elementos="líneas de inventario"
                       :sede-id="sedeId" @cerrar="importar = false" @importado="load" />
    <AppModal :open="!!anular" title="Anular traslado" width="28rem" @close="anular = null">
      <form v-if="anular" @submit.prevent="confirmarAnular">
        <p class="muted">Las unidades vuelven a {{ anular.origen }}.</p>
        <div class="field"><label for="a-motivo">Motivo</label><input id="a-motivo" v-model="anular.motivo" class="input" required minlength="3" maxlength="200"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anular = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Anular</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!mover" :title="mover?.tipo === 'cuarentena' ? 'Mover a cuarentena' : 'Pasar a exhibición'" width="30rem" @close="mover = null">
      <form v-if="mover" @submit.prevent="confirmarMover">
        <p><strong>{{ mover.lote.producto }}</strong> · lote {{ mover.lote.lote }} · {{ mover.lote.ubicacion }} ({{ mover.lote.cantidad }})</p>
        <div class="form-grid">
          <div class="field"><label for="m-destino">Llevar a</label>
            <select id="m-destino" v-model="mover.destino_id" class="input" required>
              <option v-for="u in mover.opciones" :key="u.id" :value="u.id">{{ u.nombre }} · {{ u.codigo }}</option>
            </select></div>
          <div class="field"><label for="m-unidades">Unidades</label>
            <input id="m-unidades" v-model="mover.unidades" class="input" type="number" min="1" :max="mover.lote.unidades" required></div>
          <div class="field"><label for="m-motivo">Motivo (opcional)</label><input id="m-motivo" v-model="mover.motivo" class="input" maxlength="200"></div>
        </div>
        <p v-if="!mover.opciones.length" class="error-form" role="alert">No hay una ubicación de cuarentena activa en esta sede. Créala en Ubicaciones.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="mover = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || !mover.destino_id">Mover</button>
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

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.enlace-producto {
  padding: 0;
  border: 0;
  background: none;
  color: var(--texto);
  font: 600 13px var(--fuente);
  text-align: left;
  cursor: pointer;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.nota {
  margin: 8px 0;
  padding: 12px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  color: var(--texto-secundario);
  font-size: 13px;
}

.columna-derecha {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.acciones-fila {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: center;
}

.traslado {
  flex-wrap: wrap;
}

.panel .btn {
  align-self: flex-start;
}
</style>
