<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import PromocionDialog from '@/components/promociones/PromocionDialog.vue'

// Promociones (12-promociones, F3-01 tarea 6.7): plantillas para crear rápido y la lista con su estado y resultados.
// La caja las aplica sola (la mejor para el cliente, RN-PRM-01); aquí no se borran: se pausan o se terminan.
const auth = useAuthStore()
const route = useRoute()
const { busy, attempt, quiet } = useAction()

const ESTADOS = [['todas', 'Todas'], ['activa', 'Activas'], ['programada', 'Programadas'], ['pausada', 'Pausadas'], ['vencida', 'Vencidas'], ['terminada', 'Terminadas']]
const TONO = { activa: 'verde', programada: 'azul', pausada: 'ambar', vencida: 'neutro', terminada: 'neutro' }

const opciones = ref(null)
const lista = ref(null)
const estado = ref('todas')
const q = ref('')
const dialogo = ref({ open: false, promocion: null, plantilla: null })
const terminando = ref(null)
const motivo = ref('')

const puedeEditar = computed(() => auth.can('promociones.editar'))

async function cargarLista() {
  lista.value = await quiet(() => postData('/promocion/list', { estado: estado.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(cargarLista, 300)
})
watch(estado, cargarLista)

function crear(plantilla = null) {
  dialogo.value = { open: true, promocion: null, plantilla }
}

function editar(p) {
  dialogo.value = { open: true, promocion: p, plantilla: null }
}

async function cambiar(p, accion) {
  const mensajes = { pausar: 'Promoción pausada: la caja deja de aplicarla.', activar: 'Promoción activada.', terminar: 'Promoción terminada.' }
  const r = await attempt(() => postData('/promocion/estado', { promocion_id: p.id, accion, ...(accion === 'terminar' && motivo.value.trim() ? { motivo: motivo.value.trim() } : {}) },
                                         { headers: { 'Idempotency-Key': nuevaClave() } }), { success: mensajes[accion] })
  if (!r) return
  terminando.value = null
  motivo.value = ''
  await cargarLista()
}

function vigencia(p) {
  const partes = []
  if (p.desde || p.hasta) partes.push(`${p.desde ? fecha(p.desde) : 'Desde ya'} → ${p.hasta ? fecha(p.hasta) : 'sin fin'}`)
  if (p.dias.length) partes.push(p.dias.map((d) => ['', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'][d]).join(', '))
  if (p.hora_desde || p.hora_hasta) partes.push(`${p.hora_desde || '00:00'}–${p.hora_hasta || '24:00'}`)
  return partes.join(' · ') || 'Siempre'
}

function fecha(valor) {
  const [y, m, d] = String(valor).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
}

onMounted(async () => {
  opciones.value = await quiet(() => postData('/promocion/contexto'))
  await cargarLista()
  if (route.query.plantilla && puedeEditar.value) crear(String(route.query.plantilla))
})
</script>

<template>
  <div>
    <PageHeader contexto="Vender" titulo="Promociones" subtitulo="Descuentos que la caja aplica sola: la mejor para el cliente">
      <button v-if="puedeEditar" class="btn" type="button" :disabled="!opciones" @click="crear()">+ Nueva promoción</button>
    </PageHeader>

    <section v-if="puedeEditar && opciones" class="plantillas" aria-label="Crear desde una plantilla">
      <button v-for="p in opciones.plantillas" :key="p.clave" type="button" class="tarjeta plantilla" @click="crear(p.clave)">
        <strong>{{ p.nombre }}</strong>
        <span class="muted">{{ p.descripcion }}</span>
      </button>
    </section>

    <div v-if="lista" class="kpis">
      <KpiCard etiqueta="Activas" :valor="String(lista.conteo.activa)" :detalle="`${lista.conteo.programada} programada${lista.conteo.programada !== 1 ? 's' : ''}`" tono="verde" />
      <KpiCard etiqueta="Recuperado con liquidación" :valor="formatMoney(lista.mes.recuperado)" :detalle="`Este mes · ${lista.mes.lineas_liquidacion} líneas`" />
      <KpiCard etiqueta="Mermas por vencimiento" :valor="formatMoney(lista.mes.mermas_vencimiento)" detalle="Este mes, al costo" :tono="lista.mes.mermas_vencimiento ? 'rojo' : ''" />
    </div>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar promoción" placeholder="Buscar promoción">
      <div class="chips" role="group" aria-label="Estado">
        <button v-for="[valor, nombre] in ESTADOS" :key="valor" class="chip" :class="{ activo: estado === valor }" type="button"
                :aria-pressed="estado === valor" @click="estado = valor">{{ nombre }}</button>
      </div>
    </div>

    <section class="tarjeta tarjeta-tabla" aria-label="Promociones">
      <div class="tabla-envoltura">
        <table v-if="lista?.promociones.length" class="tabla">
          <thead>
            <tr><th>Promoción</th><th>Aplica a</th><th>Vigencia</th><th>Estado</th><th class="num">Líneas</th><th class="num">Descontado</th><th><span class="visually-hidden">Acciones</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="p in lista.promociones" :key="p.id">
              <td>
                <strong>{{ p.nombre }}</strong>
                <small class="sub">{{ p.tipo_nombre }} · {{ p.valor_texto }}<template v-if="p.acumulable"> · acumulable</template></small>
                <small v-if="p.autorizada_bajo_costo" class="sub ambar-texto">Autorizada bajo el costo</small>
              </td>
              <td>{{ p.alcance_texto }}<small v-if="p.sedes.length" class="sub">{{ p.sedes_texto }}</small></td>
              <td>{{ vigencia(p) }}</td>
              <td><span class="badge" :class="TONO[p.estado_visible]">{{ p.estado_nombre }}</span></td>
              <td class="num">{{ p.resultados.lineas }}</td>
              <td class="num">{{ formatMoney(p.resultados.descuento) }}</td>
              <td class="nowrap">
                <template v-if="puedeEditar && p.estado !== 'terminada'">
                  <button class="enlace" type="button" :aria-label="`Editar ${p.nombre}`" @click="editar(p)">Editar</button>
                  <button v-if="p.estado === 'activa'" class="enlace" type="button" :disabled="busy" :aria-label="`Pausar ${p.nombre}`" @click="cambiar(p, 'pausar')">Pausar</button>
                  <button v-else class="enlace" type="button" :disabled="busy" :aria-label="`Activar ${p.nombre}`" @click="cambiar(p, 'activar')">Activar</button>
                  <button class="enlace rojo" type="button" :aria-label="`Terminar ${p.nombre}`" @click="terminando = p; motivo = ''">Terminar</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="vacio">{{ !lista ? 'Cargando…' : q || estado !== 'todas' ? 'Nada con esos filtros.' : 'No hay promociones. Crea una desde una plantilla.' }}</p>
      </div>
    </section>

    <PromocionDialog v-if="opciones" :open="dialogo.open" :opciones="opciones" :promocion="dialogo.promocion" :plantilla="dialogo.plantilla"
                     @close="dialogo.open = false" @guardada="cargarLista" />

    <AppModal :open="Boolean(terminando)" title="Terminar promoción" width="28rem" @close="terminando = null">
      <form v-if="terminando" class="form-dialogo" @submit.prevent="cambiar(terminando, 'terminar')">
        <p>«{{ terminando.nombre }}» deja de aplicarse en todas las cajas. No se borra: queda en la lista con sus resultados y ya no se puede reactivar.</p>
        <div class="field">
          <label for="terminar-motivo">Motivo (opcional)</label>
          <input id="terminar-motivo" v-model="motivo" class="input" maxlength="200">
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="terminando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || (motivo.trim().length > 0 && motivo.trim().length < 3)">Terminar promoción</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.plantillas {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.plantilla {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  border: 1px solid var(--borde);
  text-align: left;
  cursor: pointer;
}

.plantilla:hover,
.plantilla:focus-visible {
  border-color: var(--marca);
}

.plantilla span {
  font-size: 13px;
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
  width: min(100%, 300px);
}

.sub {
  display: block;
  color: var(--texto-secundario);
}

.ambar-texto {
  color: var(--aviso-texto);
}

.enlace + .enlace {
  margin-left: 10px;
}

.enlace.rojo {
  color: var(--rojo-texto);
}
</style>
