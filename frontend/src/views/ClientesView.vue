<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import ClienteForm from '@/components/clientes/ClienteForm.vue'
import ImportarClientes from '@/components/clientes/ImportarClientes.vue'

// Clientes (F3 bloque 3, boceto 11). En la tabla el documento y el teléfono van enmascarados; el panel muestra la ficha con
// las autorizaciones fechadas (Ley 1581), el crédito y las últimas compras. El historial de fórmulas es dato sensible
// (RN-CLI-03): solo lo abre quien tiene ver.datos_sensibles y cada consulta queda en la auditoría.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { quiet, attempt } = useAction()

const datos = ref(null)
const q = ref('')
const filtro = ref('todos')
const elegido = ref(null)
const editando = ref(null) // null | { cliente }
const importando = ref(false)
const formulas = ref(null)

const FILTROS = [['todos', 'Todos'], ['con_credito', 'Con crédito'], ['convenio', 'Convenio empresas'], ['promociones', 'Autorizaron promociones'],
                 ['incompletos', 'Datos incompletos']]
const DATOS = { comprobante_y_promos: ['Comprobante y promos', 'verde'], solo_comprobante: ['Comprobante', 'verde'],
                solo_promociones: ['Promociones', 'verde'], sin_autorizacion: ['Sin autorización', ''] }
const TONOS = { al_dia: 'verde', vence_hoy: 'ambar', vence_semana: 'ambar', en_mora: 'rojo' }
const FINALIDADES = { comprobante: 'Comprobante digital', promociones: 'Promociones y ofertas' }
const CANALES = { caja: 'caja', modulo: 'módulo', importacion: 'importación' }

const puedeEditar = computed(() => auth.can('clientes.editar'))
const puedeImportar = computed(() => auth.can('clientes.importar'))
const puedeCreditos = computed(() => auth.can('creditos.ver'))

function dia(valor) {
  if (!valor) return '—'
  return new Date(valor).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'America/Bogota' }).replace('.', '')
}

function plural(n, uno, varios) {
  return `${Number(n).toLocaleString('es-CO')} ${n === 1 ? uno : varios}`
}

async function cargar() {
  datos.value = await quiet(() => postData('/cliente/list', { filtro: filtro.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
  const id = route.query.c || elegido.value?.id || datos.value?.clientes[0]?.id
  if (id) await ver(id)
  else elegido.value = null
}

async function ver(id) {
  elegido.value = await quiet(() => postData('/cliente/detalle', { cliente_id: id }))
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(cargar, 300)
})
watch(filtro, cargar)
watch(() => route.query.c, (id) => { if (id && id !== elegido.value?.id) ver(id) })

async function guardado(ficha) {
  editando.value = null
  await router.replace({ name: 'clientes', query: { c: ficha.id } })
  await cargar()
}

async function verFormulas() {
  const r = await attempt(() => postData('/cliente/formulas', { cliente_id: elegido.value.id }))
  if (r) formulas.value = r
}

// Autorización vigente por finalidad: la última del historial
const vigentes = computed(() => {
  const r = {}
  for (const h of elegido.value?.historial_autorizaciones || []) if (!r[h.finalidad]) r[h.finalidad] = h
  return r
})

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Vender" titulo="Clientes"
                :subtitulo="datos ? `${plural(datos.indicadores.registrados, 'cliente registrado', 'clientes registrados')} · ${datos.indicadores.con_autorizacion.toLocaleString('es-CO')} con autorización de datos` : 'Clientes, autorizaciones y crédito'">
      <button v-if="puedeImportar" class="btn btn-secundario" type="button" @click="importando = true">Importar</button>
      <button v-if="puedeEditar" class="btn" type="button" @click="editando = { cliente: null }">+ Nuevo cliente</button>
    </PageHeader>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar clientes" placeholder="Buscar por nombre, cédula o teléfono">
      <div class="chips" role="group" aria-label="Filtros">
        <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
      </div>
    </div>

    <div v-if="datos" class="kpis">
      <KpiCard etiqueta="Clientes activos este mes" :valor="datos.indicadores.activos_mes.toLocaleString('es-CO')" detalle="Con al menos una compra" />
      <KpiCard etiqueta="Con crédito vigente" :valor="datos.indicadores.con_credito.toLocaleString('es-CO')" detalle="Saldo por cobrar" />
      <KpiCard etiqueta="Saldo a favor" :valor="formatMoney(datos.indicadores.saldo_favor)" detalle="De devoluciones" />
      <KpiCard etiqueta="Autorizaron promociones" :valor="`${datos.indicadores.promociones_pct} %`" detalle="De los clientes registrados" />
    </div>

    <div class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Clientes">
        <div class="tabla-envoltura">
          <table v-if="datos?.clientes.length" class="tabla">
            <thead><tr><th>Cliente</th><th>Documento</th><th>Teléfono</th><th>Tipo · lista</th><th>Última compra</th><th>Crédito</th><th>Datos</th></tr></thead>
            <tbody>
              <tr v-for="c in datos.clientes" :key="c.id" :class="{ seleccionada: elegido?.id === c.id }" tabindex="0"
                  @click="router.replace({ name: 'clientes', query: { c: c.id } })" @keydown.enter="router.replace({ name: 'clientes', query: { c: c.id } })">
                <td><strong>{{ c.nombre }}</strong><small v-if="!c.activo" class="sub">Inactivo</small></td>
                <td class="nowrap">{{ c.tipo_documento }} {{ c.documento }}</td>
                <td class="nowrap">{{ c.telefono || '—' }}</td>
                <td>{{ c.lista }}</td>
                <td class="nowrap">{{ c.ultima_compra ? dia(c.ultima_compra) : '—' }}</td>
                <td>
                  <span v-if="c.credito_usado" class="badge" :class="TONOS[c.credito_estado]">{{ formatMoney(c.credito_usado) }} · {{ c.credito_estado_nombre.toLowerCase() }}</span>
                  <span v-else>—</span>
                  <small v-if="c.saldo_favor" class="sub">Saldo a favor {{ formatMoney(c.saldo_favor) }}</small>
                </td>
                <td><span class="badge" :class="DATOS[c.datos][1]">{{ DATOS[c.datos][0] }}</span></td>
              </tr>
            </tbody>
          </table>
          <p v-else class="vacio">{{ !datos ? 'Cargando…' : q || filtro !== 'todos' ? 'Ningún cliente con esos filtros.' : 'Todavía no hay clientes. Créalos aquí, en la caja o impórtalos desde Excel.' }}</p>
          <p v-if="datos && datos.total > datos.clientes.length" class="muted mas">Se muestran {{ datos.clientes.length }} de {{ datos.total }}. Usa la búsqueda para encontrar los demás.</p>
        </div>
      </section>

      <aside v-if="elegido" class="tarjeta detalle" aria-labelledby="t-cliente">
        <h2 id="t-cliente">{{ elegido.nombre }}</h2>
        <p class="muted">{{ elegido.lista || 'Público general' }}</p>
        <p class="etiqueta-seccion">Datos</p>
        <ul class="lista-datos">
          <li><span>Documento</span><strong>{{ elegido.tipo_documento }} {{ elegido.documento }}{{ elegido.dv != null ? `-${elegido.dv}` : '' }}</strong></li>
          <li><span>Teléfono</span><strong>{{ elegido.telefono || '—' }}</strong></li>
          <li><span>Correo</span><strong>{{ elegido.correo || '—' }}</strong></li>
          <li v-if="elegido.direccion"><span>Dirección</span><strong>{{ elegido.direccion }}{{ elegido.municipio ? `, ${elegido.municipio}` : '' }}</strong></li>
        </ul>
        <p class="etiqueta-seccion">Autorizaciones (Ley 1581)</p>
        <ul class="lista-datos">
          <li v-for="(nombre, finalidad) in FINALIDADES" :key="finalidad">
            <span>{{ nombre }}</span>
            <span v-if="vigentes[finalidad]" class="badge" :class="vigentes[finalidad].otorgada ? 'verde' : ''"
                  :title="`Por ${vigentes[finalidad].usuario || 'el sistema'} desde ${CANALES[vigentes[finalidad].canal] || vigentes[finalidad].canal}`">
              {{ vigentes[finalidad].otorgada ? 'Sí' : 'No' }} · {{ dia(vigentes[finalidad].fecha) }}</span>
            <span v-else class="badge">Sin registrar</span>
          </li>
        </ul>
        <p class="etiqueta-seccion">Crédito</p>
        <ul class="lista-datos">
          <li><span>Cupo</span><strong>{{ formatMoney(elegido.cupo_credito) }}</strong></li>
          <li><span>Usado</span><strong>{{ formatMoney(elegido.credito_usado) }}</strong></li>
          <li v-if="elegido.credito_estado"><span>Estado</span><span class="badge" :class="TONOS[elegido.credito_estado]">{{ elegido.en_mora ? 'En mora' : 'Al día' }}</span></li>
          <li v-if="elegido.saldo_favor"><span>Saldo a favor</span><strong>{{ formatMoney(elegido.saldo_favor) }}</strong></li>
          <li><span>Compras este año</span><strong>{{ elegido.compras_anio.numero }} · {{ formatMoney(elegido.compras_anio.total) }}</strong></li>
        </ul>
        <template v-if="elegido.ultimas_compras.length">
          <p class="etiqueta-seccion">Últimas compras</p>
          <ul class="lista-datos">
            <li v-for="v in elegido.ultimas_compras" :key="v.id">
              <span>{{ dia(v.fecha) }} · {{ v.numero || 'venta' }}<template v-if="v.estado === 'anulada'"> · anulada</template></span>
              <strong>{{ formatMoney(v.total) }}</strong>
            </li>
          </ul>
        </template>
        <button v-if="elegido.puede_ver_formulas" class="btn btn-secundario" type="button" @click="verFormulas">
          Ver historial de fórmulas ({{ elegido.formulas }})</button>
        <p v-else class="restringido">Historial de fórmulas: dato sensible, solo visible para regente y administrador.</p>
        <div class="acciones">
          <button v-if="puedeEditar" class="btn btn-secundario" type="button" @click="editando = { cliente: elegido }">Editar</button>
          <router-link v-if="puedeCreditos && elegido.credito_usado" class="btn btn-secundario" :to="{ name: 'creditos', query: { cliente: elegido.id } }">
            Ver créditos</router-link>
          <router-link v-if="auth.can('caja.vender')" class="btn" :to="{ name: 'caja' }">Nueva venta</router-link>
        </div>
      </aside>
    </div>

    <ClienteForm v-if="editando" :cliente="editando.cliente" @cerrar="editando = null" @guardado="guardado" />
    <ImportarClientes v-if="importando" @cerrar="importando = false" @importado="cargar" />

    <AppModal :open="Boolean(formulas)" :title="`Historial de fórmulas · ${elegido?.nombre || ''}`" width="44rem" @close="formulas = null">
      <p class="muted aviso-sensible">Dato sensible: esta consulta queda registrada en la auditoría.</p>
      <ul v-if="formulas?.length" class="formulas">
        <li v-for="f in formulas" :key="f.id">
          <p><strong>{{ formatFechaHora(f.dispensada_en) }}</strong>
            <template v-if="f.numero"> · fórmula {{ f.numero }}</template>
            <template v-if="f.entidad"> · {{ f.entidad }}</template>
            <template v-if="f.medico"> · {{ f.medico }}</template>
            <span v-if="f.controlado" class="badge morado">Controlado</span></p>
          <ul class="lineas">
            <li v-for="(l, i) in f.lineas" :key="i">{{ l.producto }} · formuladas {{ l.formulada }}, entregadas {{ l.dispensada }}{{ l.parcial ? ' (parcial)' : '' }}</li>
          </ul>
        </li>
      </ul>
      <p v-else class="vacio">Este cliente no tiene fórmulas dispensadas.</p>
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

.restringido {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--fondo);
  color: var(--texto-secundario);
  font-size: 13px;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 6px;
}

.mas {
  padding: 10px 18px;
}

.aviso-sensible {
  margin: 0 0 12px;
}

.formulas {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.formulas p {
  margin: 0 0 4px;
}

.formulas .badge {
  margin-left: 6px;
}

.lineas {
  margin: 0;
  padding-left: 18px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.nowrap {
  white-space: nowrap;
}

.tabla tbody tr[tabindex] {
  cursor: pointer;
}
</style>
