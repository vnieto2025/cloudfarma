<script setup>
import { ref, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { useAction } from '@/composables/useAction'
import { useToastStore } from '@/stores/toast'
import { formatMoney, formatFechaHora } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Ventas en espera (F2-01 §6): F6 con venta → la pone en espera con nombre opcional; F6 con la caja vacía → la lista.
const props = defineProps({ modo: { type: String, default: null } }) // poner | lista
const emit = defineEmits(['cerrar', 'hecho'])
const caja = useCajaStore()
const toast = useToastStore()
const { busy, attempt } = useAction()

const nombre = ref('')
const ventas = ref([])
const activa = ref(0)
const campo = ref(null)
const lista = ref(null)

watch(() => props.modo, async (m) => {
  nombre.value = ''
  activa.value = 0
  if (m === 'lista') ventas.value = (await attempt(() => caja.enEspera())) || []
  await nextTick()
  if (m === 'poner') campo.value?.focus()
  else lista.value?.querySelector('button')?.focus()
})

async function poner() {
  const r = await attempt(() => caja.ponerEnEspera(nombre.value.trim()), { success: 'Venta en espera. La caja quedó lista.' })
  if (r !== undefined) emit('hecho')
}

async function retomar(v) {
  const faltantes = await attempt(() => caja.retomar(v))
  if (faltantes === undefined) return
  if (faltantes.length) toast.info(`Revise la existencia de: ${faltantes.join(', ')}.`)
  emit('hecho')
}

async function descartar(v) {
  const r = await attempt(() => caja.descartar(v), { success: 'Venta descartada.' })
  if (r !== undefined) ventas.value = ventas.value.filter((x) => x.id !== v.id)
}

function onKeydown(e) {
  if (props.modo !== 'lista' || !ventas.value.length) return
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    activa.value = Math.max(0, Math.min(ventas.value.length - 1, activa.value + (e.key === 'ArrowDown' ? 1 : -1)))
    lista.value?.querySelectorAll('.retomar')[activa.value]?.focus()
  }
}
</script>

<template>
  <AppModal :open="Boolean(modo)" :title="modo === 'poner' ? 'Poner la venta en espera' : 'Ventas en espera'" width="34rem" @close="emit('cerrar')">
    <form v-if="modo === 'poner'" class="formulario" @submit.prevent="poner">
      <p class="muted">La venta se guarda sin apartar inventario; al retomarla se revisan precios y existencias.</p>
      <div class="field">
        <label for="espera-nombre">Nombre para reconocerla (opcional)</label>
        <input id="espera-nombre" ref="campo" v-model="nombre" class="input" maxlength="40" placeholder="Ej.: Señora de azul">
      </div>
      <div class="form-actions">
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar</button>
        <button type="submit" class="btn" :disabled="busy">Poner en espera</button>
      </div>
    </form>
    <div v-else ref="lista" @keydown="onKeydown">
      <p v-if="!ventas.length" class="muted">No hay ventas en espera en esta caja.</p>
      <ul v-else class="ventas">
        <li v-for="v in ventas" :key="v.id" :class="{ antigua: v.antigua }">
          <div>
            <strong>{{ v.nombre || 'Sin nombre' }}</strong>
            <small class="muted">{{ formatFechaHora(v.actualizado_en) }} · {{ v.items }} línea{{ v.items !== 1 ? 's' : '' }}<template v-if="v.antigua"> · más de 12 h</template></small>
          </div>
          <strong>{{ formatMoney(v.total) }}</strong>
          <button type="button" class="btn btn-sm retomar" :disabled="busy" @click="retomar(v)">Retomar</button>
          <button type="button" class="btn btn-secundario btn-sm" :disabled="busy" @click="descartar(v)">Descartar</button>
        </li>
      </ul>
    </div>
  </AppModal>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.formulario p {
  margin: 0;
}

.ventas {
  margin: 0;
  padding: 0;
  list-style: none;
}

.ventas li {
  display: grid;
  grid-template-columns: 1fr auto auto auto;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid var(--divisor);
}

.ventas small {
  display: block;
}

.antigua small {
  color: var(--ambar);
}
</style>
