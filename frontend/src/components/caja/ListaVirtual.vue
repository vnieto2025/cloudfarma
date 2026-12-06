<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'

// Lista virtual (09-caja §9.3 "Rendimiento"): con miles de productos solo se dibujan las filas o tarjetas visibles.
// Filas de alto fijo; en vista de íconos, varias tarjetas por fila.
const props = defineProps({
  items: { type: Array, required: true },
  alto: { type: Number, required: true },
  columnas: { type: Number, default: 1 },
  activo: { type: Number, default: -1 },
  etiqueta: { type: String, default: 'Productos' },
  separacion: { type: Number, default: 0 },
})

const caja = ref(null)
const scroll = ref(0)
const visible = ref(600)
let observador = null

const filas = computed(() => Math.ceil(props.items.length / props.columnas))
const desde = computed(() => Math.max(0, Math.floor(scroll.value / props.alto) - 4))
const hasta = computed(() => Math.min(filas.value, Math.ceil((scroll.value + visible.value) / props.alto) + 4))
const trozo = computed(() => {
  const r = []
  for (let f = desde.value; f < hasta.value; f++) {
    r.push({ fila: f, items: props.items.slice(f * props.columnas, (f + 1) * props.columnas).map((item, j) => ({ item, i: f * props.columnas + j })) })
  }
  return r
})

function onScroll() {
  scroll.value = caja.value.scrollTop
}

// La fila activa (flechas del teclado) siempre queda a la vista
watch(() => props.activo, (i) => {
  if (i < 0 || !caja.value) return
  const top = Math.floor(i / props.columnas) * props.alto
  if (top < caja.value.scrollTop) caja.value.scrollTop = top
  else if (top + props.alto > caja.value.scrollTop + visible.value) caja.value.scrollTop = top + props.alto - visible.value
})

watch(() => props.items, () => {
  if (caja.value) caja.value.scrollTop = 0
  scroll.value = 0
})

onMounted(() => {
  visible.value = caja.value.clientHeight
  observador = new ResizeObserver(() => { visible.value = caja.value?.clientHeight || visible.value })
  observador.observe(caja.value)
})
onBeforeUnmount(() => observador?.disconnect())
</script>

<template>
  <div ref="caja" class="virtual" role="listbox" :aria-label="etiqueta" tabindex="-1" @scroll.passive="onScroll">
    <div :style="{ height: `${filas * alto}px`, position: 'relative' }">
      <div v-for="f in trozo" :key="f.fila" class="fila" :style="{ top: `${f.fila * alto}px`, height: `${alto}px`, gridTemplateColumns: `repeat(${columnas}, minmax(0, 1fr))`, columnGap: `${separacion}px`, paddingBottom: `${separacion}px` }">
        <slot v-for="x in f.items" :key="x.item.id" :item="x.item" :indice="x.i" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.virtual {
  overflow-y: auto;
  min-height: 0;
  flex: 1;
}

.fila {
  position: absolute;
  left: 0;
  right: 0;
  display: grid;
}
</style>
