<script setup>
import { ref, watch } from 'vue'
import AppModal from '@/components/AppModal.vue'

// Teclado numérico en pantalla para la cantidad de una línea (tablet, 09-caja §9.15)
const props = defineProps({ titulo: { type: String, default: '' }, valor: { type: Number, default: null } })
const emit = defineEmits(['cerrar', 'aceptar'])
const texto = ref('')

watch(() => props.valor, (v) => { texto.value = v != null ? String(v) : '' }, { immediate: true })

function tecla(t) {
  if (t === '⌫') texto.value = texto.value.slice(0, -1)
  else if (texto.value.length < 4) texto.value = (texto.value === '0' ? '' : texto.value) + t
}

function aceptar() {
  const n = Number(texto.value || 0)
  emit('aceptar', n)
}
</script>

<template>
  <AppModal :open="valor != null" :title="titulo || 'Cantidad'" width="22rem" @close="emit('cerrar')">
    <div class="teclado">
      <output class="pantalla" aria-live="polite">{{ texto || '0' }}</output>
      <div class="teclas">
        <button v-for="t in ['1', '2', '3', '4', '5', '6', '7', '8', '9', '⌫', '0']" :key="t" type="button" :aria-label="t === '⌫' ? 'Borrar' : t"
                @click="tecla(t)">{{ t }}</button>
        <button type="button" class="ok" @click="aceptar">Listo</button>
      </div>
      <p class="muted">0 quita la línea.</p>
    </div>
  </AppModal>
</template>

<style scoped>
.teclado {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.pantalla {
  display: block;
  padding: 10px 16px;
  border: 1px solid var(--borde-campo);
  border-radius: 12px;
  font: 700 32px var(--fuente-titulo);
  text-align: right;
}

.teclas {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.teclas button {
  min-height: 60px;
  border: 1px solid var(--borde-campo);
  border-radius: 12px;
  background: var(--superficie);
  font: 600 22px var(--fuente);
  cursor: pointer;
}

.teclas .ok {
  border-color: var(--marca);
  background: var(--marca);
  color: #fff;
  font-size: 18px;
}

.teclado p {
  margin: 0;
  text-align: center;
}
</style>
