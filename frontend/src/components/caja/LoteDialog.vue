<script setup>
import { computed } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { lotesDe } from '@/utils/cajaVista'
import AppModal from '@/components/AppModal.vue'

// Selector de lote de la línea (Ctrl+L, F2-01 §2.3): elegir un lote que no es el que vence primero queda registrado
const props = defineProps({ indice: { type: Number, default: -1 } })
const emit = defineEmits(['cerrar'])
const caja = useCajaStore()

const linea = computed(() => caja.detalle[props.indice] || null)
const lotes = computed(() => (linea.value ? lotesDe(linea.value.producto).filter((l) => l.lote !== 'SIN-LOTE') : []))

function elegir(loteId) {
  caja.elegirLote(props.indice, loteId)
  emit('cerrar')
}
</script>

<template>
  <AppModal :open="indice >= 0 && Boolean(linea)" :title="`Elegir lote · ${linea?.producto.nombre || ''}`" width="34rem" @close="emit('cerrar')">
    <ul class="lotes">
      <li>
        <button type="button" class="opcion" :class="{ activo: !linea.lote_id }" @click="elegir(null)">
          <strong>Automático</strong><span class="muted">Sale primero el que vence primero (FEFO)</span>
        </button>
      </li>
      <li v-for="(l, i) in lotes" :key="l.lote_id">
        <button type="button" class="opcion" :class="{ activo: linea.lote_id === l.lote_id }" @click="elegir(l.lote_id)">
          <strong>Lote {{ l.lote }}</strong>
          <span>{{ l.cantidad }} · {{ l.ubicaciones.join(', ') }}</span>
          <span class="vence" :class="l.estado">vence {{ l.vence }}<template v-if="i === 0"> · sale primero</template></span>
        </button>
      </li>
    </ul>
  </AppModal>
</template>

<style scoped>
.lotes {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.opcion {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  width: 100%;
  padding: 10px 14px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 400 14px var(--fuente);
  text-align: left;
  cursor: pointer;
}

.opcion.activo {
  border: 2px solid var(--marca);
  background: var(--seleccion);
}

.vence.verde { color: var(--verde); }
.vence.ambar { color: var(--ambar); }
.vence.rojo { color: var(--rojo-texto); }
</style>
