<script setup>
import { ref, watch, computed } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'
import { principal, existenciaTexto, agotado } from '@/utils/cajaVista'
import AppModal from '@/components/AppModal.vue'

// Equivalentes y precios (09-caja §9.4): mismo principio activo, concentración y forma (ADR-007), aunque haya existencia,
// para ofrecer opciones más económicas. Precio y existencia salen del catálogo local de la sede.
const props = defineProps({ producto: { type: Object, default: null } })
const emit = defineEmits(['cerrar', 'agregar'])
const caja = useCajaStore()
const ids = ref([])
const cargando = ref(false)

watch(() => props.producto, async (p) => {
  ids.value = []
  if (!p) return
  cargando.value = true
  try {
    const r = await postData('/producto/equivalentes', { producto_id: p.id })
    ids.value = r.equivalentes.map((e) => e.id)
  } catch {
    // Sin conexión: los de la misma firma en el catálogo local
    ids.value = caja.productos.filter((x) => x.id !== p.id && x.firma && x.firma === p.firma).map((x) => x.id)
  } finally {
    cargando.value = false
  }
})

const lista = computed(() => ids.value.map((id) => caja.porId.get(id)).filter(Boolean)
  .sort((a, b) => (caja.precioDe(principal(a)) || 0) - (caja.precioDe(principal(b)) || 0)))
</script>

<template>
  <AppModal :open="Boolean(producto)" :title="`Equivalentes de ${producto?.nombre || ''}`" width="38rem" @close="emit('cerrar')">
    <p v-if="cargando" class="muted">Buscando…</p>
    <p v-else-if="!lista.length" class="muted">No hay equivalentes registrados para este producto.</p>
    <ul v-else class="equivalentes">
      <li v-for="e in lista" :key="e.id">
        <div>
          <strong>{{ e.nombre }}</strong>
          <small class="muted">{{ principal(e)?.nombre }}<template v-if="e.laboratorio"> · {{ e.laboratorio }}</template> · {{ existenciaTexto(e) }}</small>
        </div>
        <strong>{{ formatMoney(caja.precioDe(principal(e))) }}</strong>
        <button type="button" class="btn btn-sm" :disabled="agotado(e)" @click="emit('agregar', e)">Agregar</button>
      </li>
    </ul>
  </AppModal>
</template>

<style scoped>
.equivalentes {
  margin: 0;
  padding: 0;
  list-style: none;
}

.equivalentes li {
  display: grid;
  grid-template-columns: 1fr auto auto;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--divisor);
}

.equivalentes small {
  display: block;
}
</style>
