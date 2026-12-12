<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { formatMoney } from '@/utils/format'
import { descuentoTotalDe } from '@/utils/precios'
import AppModal from '@/components/AppModal.vue'

// Descuento al total de la venta (F3-01 tarea 5.7): en % o en $, con motivo. Se reparte entre las líneas sin perder pesos para
// que el documento electrónico lo lleve por línea y la devolución reembolse lo proporcional. Sobre el tope del rol (o bajo el
// costo) el servidor pide el mismo supervisor que el descuento por línea.
const props = defineProps({ open: { type: Boolean, default: false } })
const emit = defineEmits(['cerrar'])
const caja = useCajaStore()

const tipo = ref('porcentaje')
const valor = ref('')
const motivo = ref('')
const campo = ref(null)

// Lo que queda de la venta después de los descuentos por línea: sobre eso se calcula
const neto = computed(() => caja.totales.subtotal - (caja.totales.descuentos - caja.totales.descuento_total))
const umbral = computed(() => caja.contexto?.parametros.descuento_manual_umbral_pct || 0)
const numero = computed(() => Number(String(valor.value).replace(/\D/g, '')) || 0)
const descuento = computed(() => {
  try {
    return descuentoTotalDe(neto.value, { tipo: tipo.value, valor: tipo.value === 'porcentaje' ? Math.min(numero.value, 100) : numero.value })
  } catch {
    return numero.value
  }
})
const error = computed(() => {
  if (tipo.value === 'porcentaje' && numero.value > 100) return 'El porcentaje va de 0 a 100.'
  if (descuento.value > neto.value) return 'El descuento no puede ser mayor que el total de la venta.'
  if (numero.value && motivo.value.trim().length < 3) return 'Escribe el motivo del descuento.'
  return ''
})
const pideSupervisor = computed(() => descuento.value * 100 > caja.totales.subtotal * umbral.value
  && caja.auth.permisos['caja.descuento_manual'] !== 'directo')

watch(() => props.open, async (abierto) => {
  if (!abierto) return
  const d = caja.descuentoTotal
  tipo.value = d?.tipo || 'porcentaje'
  valor.value = d ? String(d.valor) : ''
  motivo.value = d?.motivo || ''
  await nextTick()
  campo.value?.focus()
})

function aplicar() {
  if (error.value) return
  caja.ponerDescuentoTotal(numero.value ? { tipo: tipo.value, valor: numero.value, motivo: motivo.value } : null)
  emit('cerrar')
}

function quitar() {
  caja.ponerDescuentoTotal(null)
  emit('cerrar')
}
</script>

<template>
  <AppModal :open="open" title="Descuento al total de la venta" width="30rem" @close="emit('cerrar')">
    <form class="descuento" @submit.prevent="aplicar">
      <p class="muted">La venta va en {{ formatMoney(neto) }}. El descuento se reparte entre los productos en proporción a su valor.</p>
      <div class="tipo" role="radiogroup" aria-label="Tipo de descuento">
        <button type="button" role="radio" :aria-checked="tipo === 'porcentaje'" :class="{ activo: tipo === 'porcentaje' }" @click="tipo = 'porcentaje'">En %</button>
        <button type="button" role="radio" :aria-checked="tipo === 'valor'" :class="{ activo: tipo === 'valor' }" @click="tipo = 'valor'">En $</button>
      </div>
      <label for="descuento-total-valor">{{ tipo === 'porcentaje' ? 'Porcentaje' : 'Valor en pesos' }}</label>
      <input id="descuento-total-valor" ref="campo" v-model="valor" class="input" inputmode="numeric" autocomplete="off">
      <label for="descuento-total-motivo">Motivo</label>
      <input id="descuento-total-motivo" v-model="motivo" class="input motivo" maxlength="200" autocomplete="off" placeholder="Cliente frecuente, convenio…">
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-else-if="descuento" class="resumen">Descuento {{ formatMoney(descuento) }} · la venta queda en <strong>{{ formatMoney(neto - descuento) }}</strong></p>
      <p v-if="pideSupervisor && !error" class="aviso">Supera el {{ umbral }} % permitido: al cobrar se pide la autorización del supervisor.</p>
      <div class="acciones">
        <button v-if="caja.descuentoTotal" type="button" class="btn btn-secundario" @click="quitar">Quitar descuento</button>
        <span class="espacio" />
        <button type="submit" class="btn" :disabled="Boolean(error)">Aplicar</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.descuento {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.descuento p {
  margin: 0;
}

.tipo {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.tipo button {
  min-height: 38px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.tipo button.activo {
  border-color: var(--marca);
  background: var(--marca);
  color: #fff;
}

label {
  color: var(--texto-secundario);
  font-size: 13px;
}

.input {
  min-height: 44px;
  font-size: 18px;
}

.input.motivo {
  font-size: 15px;
}

.error {
  color: var(--rojo-texto);
  font-weight: 600;
}

.aviso {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
  font-size: 13px;
}

.acciones {
  display: flex;
  gap: 10px;
  margin-top: 6px;
}

.espacio {
  flex: 1;
}
</style>
