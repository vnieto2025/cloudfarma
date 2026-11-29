<script setup>
// Indicador (sistema de diseño 7.5): etiqueta 13 px, cifra en Space Grotesk y una línea de apoyo con color de estado
defineProps({
  etiqueta: { type: String, required: true },
  valor: { type: [String, Number], required: true },
  detalle: { type: String, default: '' },
  tono: { type: String, default: '' }, // verde | ambar | rojo
})
</script>

<template>
  <article class="kpi">
    <p class="etiqueta">{{ etiqueta }}</p>
    <p class="valor">{{ valor }}</p>
    <p v-if="detalle" class="detalle" :class="tono">{{ detalle }}</p>
  </article>
</template>

<style scoped>
.kpi {
  padding: 16px 18px;
  border: 1px solid var(--borde);
  border-radius: var(--radio-tarjeta);
  background: var(--superficie);
}

.kpi p {
  margin: 0;
}

.etiqueta {
  color: var(--texto-secundario);
  font-size: 13px;
}

.valor {
  margin: 4px 0 !important;
  font: 700 27px var(--fuente-titulo);
}

.detalle {
  color: var(--texto-apagado);
  font-size: 13px;
  font-weight: 600;
}

.detalle.verde { color: var(--verde); }
.detalle.ambar { color: var(--ambar); }
.detalle.rojo { color: var(--rojo-texto); }
</style>
