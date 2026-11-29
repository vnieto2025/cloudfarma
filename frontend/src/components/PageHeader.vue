<script setup>
// Encabezado común de las páginas de módulo (docs/08-navegacion.md §8.2):
// "Grupo · contexto", título en Space Grotesk 28 px, subtítulo y acciones a la derecha
defineProps({
  contexto: { type: String, default: '' },
  titulo: { type: String, required: true },
  subtitulo: { type: String, default: '' },
})
</script>

<template>
  <header class="encabezado">
    <div class="textos">
      <p v-if="contexto" class="contexto">{{ contexto }}</p>
      <h1>{{ titulo }}</h1>
      <p v-if="subtitulo" class="subtitulo">{{ subtitulo }}</p>
    </div>
    <div v-if="$slots.default" class="acciones">
      <slot />
    </div>
  </header>
</template>

<style scoped>
.encabezado {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}

.contexto {
  margin: 0 0 4px;
  color: var(--texto-apagado);
  font-size: 13px;
}

h1 {
  font-size: 28px;
  font-weight: 700;
}

.subtitulo {
  margin: 4px 0 0;
  color: var(--texto-apagado);
  font-size: 14px;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 18px;
}
</style>
