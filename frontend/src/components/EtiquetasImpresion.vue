<script setup>
import { nextTick, watch } from 'vue'
import { svgEan13 } from '@/utils/ean13'
import { formatMoney } from '@/utils/format'

// Etiquetas de góndola con código de barras (RN-COD-03). Al recibir etiquetas, las imprime y avisa que terminó.
// Cada etiqueta: { nombre, presentacion, precio, codigo }
const props = defineProps({ etiquetas: { type: Array, default: () => [] } })
const emit = defineEmits(['impreso'])

watch(() => props.etiquetas, async (lista) => {
  if (!lista.length) return
  await nextTick()
  window.print()
  emit('impreso')
})
</script>

<template>
  <Teleport to="body">
    <div v-if="etiquetas.length" class="etiquetas-impresion" aria-hidden="true">
      <div v-for="(e, i) in etiquetas" :key="i" class="etiqueta">
        <p class="nombre">{{ e.nombre }}</p>
        <p class="presentacion">{{ e.presentacion }}</p>
        <p v-if="e.precio != null" class="precio">{{ formatMoney(e.precio) }}</p>
        <!-- eslint-disable-next-line vue/no-v-html -- SVG generado aquí mismo a partir de dígitos validados -->
        <div v-if="svgEan13(e.codigo)" class="barras" v-html="svgEan13(e.codigo)" />
        <p v-else-if="e.codigo" class="codigo-texto">{{ e.codigo }}</p>
      </div>
    </div>
  </Teleport>
</template>
