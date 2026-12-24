<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { fechaCorta, formatFechaHora, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import AppModal from '@/components/AppModal.vue'
import ProductoBuscador from '@/components/ProductoBuscador.vue'

// Conteo cíclico de una ubicación (F1-04 §9.4). Ciego: no se ve lo que dice el sistema hasta cerrarlo.
// Al cerrar se ajustan las diferencias; lo que el sistema tenía ahí y no se contó queda en cero.
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { busy, run, attempt, quiet } = useAction()

const conteo = ref(null)
const producto = ref(null)
const lotes = ref([])
const linea = ref(null)
const resultado = ref(null)
const confirmar = ref(false)
const anular = ref(null)
const claveCierre = nuevaClave()
// Medicamentos con libro (controlados u otro grupo): una diferencia pide motivo al cerrar (RN-CTR-05)
const motivo = ref('')
const pideMotivo = ref(false)

const abierto = computed(() => conteo.value?.estado === 'abierto')

async function load() {
  conteo.value = await quiet(() => postData('/conteo/get', { conteo_id: route.params.id }))
}

async function elegir(p) {
  const ficha = await quiet(() => postData('/producto/get', { producto_id: p.id }))
  if (!ficha) return
  producto.value = ficha
  // Los lotes del producto (sin cantidades: el conteo es ciego)
  const existencias = (await quiet(() => postData('/inventario/existencias', { producto_id: p.id })))?.existencias || []
  const vistos = new Map()
  for (const e of existencias) if (!vistos.has(e.lote_id)) vistos.set(e.lote_id, { lote_id: e.lote_id, lote: e.lote, vence_en: e.vence_en })
  lotes.value = [...vistos.values()]
  linea.value = { lote_id: lotes.value[0]?.lote_id || 'nuevo', lote: '', vence_en: '', cajas: '', sueltas: '' }
}

async function guardarLinea() {
  const l = linea.value
  const nuevo = l.lote_id === 'nuevo'
  const r = await attempt(() => postData('/conteo/linea', {
    conteo_id: conteo.value.id, producto_id: producto.value.id, lote_id: nuevo ? null : l.lote_id, lote: nuevo ? l.lote : null,
    vence_en: nuevo ? l.vence_en || null : null, cajas: l.cajas === '' ? 0 : Number(l.cajas), sueltas: l.sueltas === '' ? 0 : Number(l.sueltas),
  }), { success: 'Contado.' })
  if (r === undefined) return
  producto.value = null
  linea.value = null
  await load()
}

async function quitar(l) {
  if (await attempt(() => postData('/conteo/quitar_linea', { conteo_id: conteo.value.id, lote_id: l.lote_id })) !== undefined) await load()
}

async function cerrar() {
  const cuerpo = { conteo_id: conteo.value.id, ...(motivo.value.trim() ? { motivo: motivo.value.trim() } : {}) }
  let r
  try {
    r = await run(() => postData('/conteo/cerrar', cuerpo, { headers: { 'Idempotency-Key': claveCierre }, entidad: 'conteo', entidadId: conteo.value.id }))
  } catch (error) {
    // Diferencia en un medicamento con libro sin motivo: el diálogo sigue abierto y pide el motivo
    if (error.data?.codigo === 'motivo_libro') pideMotivo.value = true
    else confirmar.value = false
    return
  }
  confirmar.value = false
  resultado.value = r
  await load()
}

async function confirmarAnular() {
  if (await attempt(() => postData('/conteo/anular', { conteo_id: conteo.value.id, motivo: anular.value.motivo || null }),
    { success: 'Conteo anulado.' }) !== undefined) router.push({ name: 'ubicaciones' })
}

onMounted(load)
</script>

<template>
  <div v-if="conteo">
    <PageHeader contexto="Inventario · Ubicaciones" :titulo="`Conteo de ${conteo.ubicacion.nombre}`"
                :subtitulo="`${conteo.ubicacion.codigo} · abierto ${formatFechaHora(conteo.abierto_en)}${conteo.ciego ? ' · ciego' : ''}`">
      <RouterLink :to="{ name: 'ubicaciones' }" class="btn btn-secundario">Volver a ubicaciones</RouterLink>
      <template v-if="abierto">
        <button class="btn btn-secundario" type="button" @click="anular = { motivo: '' }">Anular</button>
        <button v-if="auth.can('inventario.cerrar_conteo')" class="btn" type="button" :disabled="busy || !conteo.lineas.length" @click="confirmar = true">
          Cerrar conteo</button>
      </template>
    </PageHeader>

    <div class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Lo contado">
        <div class="cabeza"><h2>{{ abierto ? 'Lo contado' : 'Resultado del conteo' }}</h2>
          <span class="badge" :class="{ abierto: 'ambar', cerrado: 'verde', anulado: '' }[conteo.estado]">{{ { abierto: 'Abierto', cerrado: 'Cerrado', anulado: 'Anulado' }[conteo.estado] }}</span>
        </div>
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Producto · lote</th><th>Contado</th><th v-if="!abierto || !conteo.ciego">Sistema</th><th v-if="conteo.estado === 'cerrado'">Diferencia</th><th /></tr></thead>
            <tbody>
              <tr v-for="l in conteo.lineas" :key="l.lote_id">
                <td><strong>{{ l.producto }}</strong><small class="sub">Lote {{ l.lote }}{{ l.vence_en ? ` · vence ${fechaCorta(l.vence_en)}` : '' }}</small></td>
                <td>{{ l.contado ?? (l.contadas == null ? 'Sin contar' : l.contadas) }}</td>
                <td v-if="!abierto || !conteo.ciego">{{ l.sistema ?? '—' }}</td>
                <td v-if="conteo.estado === 'cerrado'"><span class="badge" :class="l.diferencia > 0 ? 'azul' : l.diferencia < 0 ? 'rojo' : 'verde'">
                  {{ l.diferencia > 0 ? `+${l.diferencia}` : l.diferencia || 'Sin diferencia' }}</span></td>
                <td><button v-if="abierto && l.contadas != null" class="enlace" type="button" :aria-label="`Quitar ${l.producto} lote ${l.lote}`" @click="quitar(l)">Quitar</button></td>
              </tr>
            </tbody>
          </table>
          <p v-if="!conteo.lineas.length" class="vacio">Escanea o busca cada producto del estante y escribe lo que hay.</p>
        </div>
      </section>

      <aside v-if="abierto" class="tarjeta panel" aria-label="Contar un producto">
        <h2>Contar</h2>
        <ProductoBuscador v-if="!producto" id="conteo-producto" @elegido="elegir" />
        <form v-else-if="linea" class="formulario" @submit.prevent="guardarLinea">
          <p class="contexto"><strong>{{ producto.nombre }}</strong> <button class="enlace" type="button" @click="producto = null">Cambiar</button></p>
          <div class="field"><label for="c-lote">Lote</label>
            <select id="c-lote" v-model="linea.lote_id" class="input">
              <option v-for="l in lotes" :key="l.lote_id" :value="l.lote_id">{{ l.lote }}{{ l.vence_en ? ` · vence ${fechaCorta(l.vence_en)} ${l.vence_en.slice(0, 4)}` : '' }}</option>
              <option value="nuevo">Otro lote…</option>
            </select></div>
          <template v-if="linea.lote_id === 'nuevo'">
            <div class="field"><label for="c-lote-n">Número de lote</label><input id="c-lote-n" v-model="linea.lote" class="input" :required="producto.maneja_lote"></div>
            <div class="field"><label for="c-vence">Vence</label><input id="c-vence" v-model="linea.vence_en" class="input" type="date" :required="producto.maneja_lote"></div>
          </template>
          <div class="fila">
            <div class="field"><label for="c-cajas">{{ producto.fraccionable ? 'Cajas cerradas' : 'Cajas' }}</label><input id="c-cajas" v-model="linea.cajas" class="input" type="number" min="0"></div>
            <div class="field"><label for="c-sueltas">Sueltas ({{ producto.unidad_minima }})</label><input id="c-sueltas" v-model="linea.sueltas" class="input" type="number" min="0"></div>
          </div>
          <button class="btn" type="submit" :disabled="busy">Registrar</button>
        </form>
        <p class="nota">{{ conteo.ciego ? 'Conteo ciego: cuenta lo que ves; el sistema compara al cerrar.' : 'Conteo con existencias a la vista.' }}
          Lo que el sistema tenga en esta ubicación y no se cuente quedará en cero.</p>
      </aside>
    </div>

    <AppModal :open="confirmar" title="Cerrar el conteo" width="28rem" @close="confirmar = false">
      <p>Se compara lo contado con el sistema y se ajusta el inventario por las diferencias. Lo que el sistema tenga en
        {{ conteo.ubicacion.nombre }} y no se haya contado queda en cero.</p>
      <div v-if="conteo.con_libro || pideMotivo" class="field">
        <label for="ct-motivo">{{ pideMotivo ? 'Hay diferencias en medicamentos con libro: ¿qué pasó?' : 'Si hay diferencias en medicamentos con libro, ¿qué pasó?' }}</label>
        <textarea id="ct-motivo" v-model="motivo" class="input" rows="2" maxlength="300" :required="pideMotivo"
                  placeholder="Por ejemplo: dos tabletas rotas en el gabinete" />
        <small class="muted">Queda en el libro de controlados y en la auditoría.</small>
      </div>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="confirmar = false">Seguir contando</button>
        <button class="btn" type="button" :disabled="busy || (pideMotivo && motivo.trim().length < 5)" @click="cerrar">Cerrar y ajustar</button>
      </div>
    </AppModal>

    <AppModal :open="!!resultado" title="Conteo cerrado" width="30rem" @close="resultado = null">
      <p v-if="!resultado?.diferencias.length" role="status">Sin diferencias: el inventario estaba bien.</p>
      <template v-else>
        <p role="status">Se ajustaron {{ resultado.diferencias.length }} lotes:</p>
        <ul class="lista-datos">
          <li v-for="d in resultado.diferencias" :key="d.lote"><span>{{ d.producto }} · {{ d.lote }}</span>
            <strong>{{ d.diferencia > 0 ? `+${d.diferencia}` : d.diferencia }} u</strong></li>
        </ul>
      </template>
      <div class="form-actions"><button class="btn" type="button" @click="resultado = null">Listo</button></div>
    </AppModal>

    <AppModal :open="!!anular" title="Anular el conteo" width="28rem" @close="anular = null">
      <form v-if="anular" @submit.prevent="confirmarAnular">
        <p class="muted">No cambia el inventario.</p>
        <div class="field"><label for="an-motivo">Motivo (opcional)</label><input id="an-motivo" v-model="anular.motivo" class="input" maxlength="200"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anular = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Anular</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.panel,
.formulario {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.contexto {
  margin: 0;
}

.fila {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.nota {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  color: var(--texto-secundario);
  font-size: 13px;
}
</style>
