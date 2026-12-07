<script setup>
import { ref, computed, onMounted } from 'vue'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'

// Alertas de facturación en el tablero (F2-00 §6.2, §8 y §10.3): contingencia con tiempo restante, rechazos,
// rangos por agotarse o vencer y tope de no obligados en el modo Básico. No bloquean nada: avisan.
const alertas = ref(null)
onMounted(async () => {
  try { alertas.value = await postData('/facturacion/alertas') } catch { alertas.value = null }
})

const hay = computed(() => {
  const a = alertas.value
  return a && (a.contingencia.documentos || a.rechazados || a.rangos.length || (a.tope && a.tope.nivel !== 'normal'))
})
</script>

<template>
  <section v-if="hay" class="tarjeta alertas-fact" aria-labelledby="t-alertas-fact" role="alert">
    <h2 id="t-alertas-fact">Facturación</h2>
    <p v-if="alertas.contingencia.documentos" :class="{ fuerte: alertas.contingencia.alarma }">
      <strong>{{ alertas.contingencia.documentos }} documento{{ alertas.contingencia.documentos !== 1 ? 's' : '' }} sin transmitir a la DIAN.</strong>
      <template v-if="alertas.contingencia.horas_restantes != null"> Quedan {{ Math.max(0, alertas.contingencia.horas_restantes) }} h para el más antiguo.</template>
    </p>
    <p v-if="alertas.rechazados"><strong>{{ alertas.rechazados }} documento{{ alertas.rechazados !== 1 ? 's' : '' }} rechazado{{ alertas.rechazados !== 1 ? 's' : '' }}.</strong></p>
    <p v-for="r in alertas.rangos" :key="r.numeracion">{{ r.numeracion }}: {{ r.alerta }}</p>
    <template v-if="alertas.tope && alertas.tope.nivel !== 'normal'">
      <p :class="{ fuerte: alertas.tope.nivel === 'superado' }">
        {{ alertas.tope.nivel === 'superado'
          ? 'Sus ventas del año superan el tope de no obligados. Consulte con su contador; probablemente debe facturar electrónicamente.'
          : `Sus ventas del año llevan el ${alertas.tope.pct} % del tope de no obligados (${formatMoney(alertas.tope.tope)}).` }}
      </p>
      <RouterLink v-if="alertas.tope.nivel === 'superado'" :to="{ name: 'config-facturacion' }" class="btn btn-sm">Activar facturación electrónica</RouterLink>
    </template>
    <RouterLink v-if="!(alertas.tope && alertas.tope.nivel === 'superado')" :to="{ name: 'config-facturacion' }" class="btn btn-secundario btn-sm">Ir a Facturación</RouterLink>
  </section>
</template>

<style scoped>
.alertas-fact {
  border-color: var(--aviso-borde);
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.alertas-fact p {
  margin: 0 0 6px;
}

.fuerte {
  color: var(--rojo-texto);
  font-weight: 600;
}
</style>
