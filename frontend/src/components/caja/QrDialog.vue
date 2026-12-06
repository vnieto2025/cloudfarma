<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import AppModal from '@/components/AppModal.vue'

// QR del comprobante en pantalla (F2-01 §3.6): 20 segundos o hasta Enter
const props = defineProps({ venta: { type: Object, default: null } })
const emit = defineEmits(['cerrar'])
const restante = ref(20)
let reloj = null

watch(() => props.venta, (v) => {
  clearInterval(reloj)
  if (!v) return
  restante.value = 20
  reloj = setInterval(() => {
    restante.value -= 1
    if (restante.value <= 0) {
      clearInterval(reloj)
      emit('cerrar')
    }
  }, 1000)
})
onBeforeUnmount(() => clearInterval(reloj))
</script>

<template>
  <AppModal :open="Boolean(venta)" title="Comprobante digital" width="26rem" @close="emit('cerrar')">
    <div class="qr-caja" @keydown.enter.prevent="emit('cerrar')">
      <p class="muted">El cliente escanea el código con la cámara del celular.</p>
      <!-- eslint-disable-next-line vue/no-v-html -- SVG generado por el servidor (segno), sin datos del usuario -->
      <div class="qr" role="img" :aria-label="`Código QR del comprobante ${venta?.documento?.numero || ''}`" v-html="venta?.qr" />
      <p class="enlace-qr">{{ venta?.enlace }}</p>
      <button type="button" class="btn btn-bloque" autofocus @click="emit('cerrar')">Listo <kbd>Enter</kbd> · se cierra en {{ restante }} s</button>
    </div>
  </AppModal>
</template>

<style scoped>
.qr-caja {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  text-align: center;
}

.qr-caja p {
  margin: 0;
}

.qr :deep(svg) {
  width: 240px;
  height: 240px;
}

.enlace-qr {
  color: var(--texto-apagado);
  font-size: 12px;
  word-break: break-all;
}
</style>
