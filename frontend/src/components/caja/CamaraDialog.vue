<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import AppModal from '@/components/AppModal.vue'

// Escanear con la cámara de la tablet (09-caja §9.15). Usa el detector de códigos del navegador (sin librerías);
// el botón solo aparece donde existe. Lo leído va a la venta igual que un lector
const props = defineProps({ open: { type: Boolean, default: false } })
const emit = defineEmits(['cerrar', 'codigo'])
const video = ref(null)
const error = ref('')
let flujo = null
let ciclo = null

async function iniciar() {
  error.value = ''
  try {
    flujo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
    video.value.srcObject = flujo
    await video.value.play()
    const detector = new window.BarcodeDetector({ formats: ['ean_13', 'ean_8', 'upc_a', 'code_128', 'qr_code', 'data_matrix'] })
    ciclo = setInterval(async () => {
      const codigos = await detector.detect(video.value).catch(() => [])
      if (codigos.length) {
        emit('codigo', codigos[0].rawValue)
        detener()
      }
    }, 300)
  } catch {
    error.value = 'No se pudo usar la cámara: revise el permiso del navegador.'
  }
}

function detener() {
  clearInterval(ciclo)
  flujo?.getTracks().forEach((t) => t.stop())
  flujo = null
}

watch(() => props.open, (abierto) => (abierto ? setTimeout(iniciar, 50) : detener()))
onBeforeUnmount(detener)
</script>

<template>
  <AppModal :open="open" title="Escanear con la cámara" width="32rem" @close="detener(); emit('cerrar')">
    <video ref="video" class="camara" muted playsinline aria-label="Vista de la cámara" />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else class="muted">Apunte al código de barras del producto.</p>
  </AppModal>
</template>

<style scoped>
.camara {
  width: 100%;
  border-radius: 12px;
  background: #000;
}

.error {
  color: var(--rojo-texto);
}
</style>
