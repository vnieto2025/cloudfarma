<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { formatMoney } from '@/utils/format'
import { descuentoDe } from '@/utils/precios'
import AppModal from '@/components/AppModal.vue'

// Descuento manual de una línea (F2-01 §2.5): en % o en $. Sobre el tope del rol, o por debajo del costo, el servidor pide
// la autorización del supervisor al cobrar (F2-01 §10); aquí solo se avisa.
const props = defineProps({ indice: { type: Number, default: -1 } })
const emit = defineEmits(['cerrar'])
const caja = useCajaStore()

const tipo = ref('porcentaje')
const valor = ref('')
const campo = ref(null)

const linea = computed(() => caja.detalle[props.indice] || null)
const bruto = computed(() => linea.value?.calculo?.bruto || 0)
const umbral = computed(() => caja.contexto?.parametros.descuento_manual_umbral_pct || 0)
const numero = computed(() => Number(String(valor.value).replace(/\D/g, '')) || 0)
// Mismo redondeo que el servidor (utils/precios.js)
const descuento = computed(() => (tipo.value === 'porcentaje' ? descuentoDe(bruto.value, { tipo: 'porcentaje', valor: Math.min(numero.value, 100) }) : numero.value))
const error = computed(() => {
  if (tipo.value === 'porcentaje' && numero.value > 100) return 'El porcentaje va de 0 a 100.'
  if (descuento.value > bruto.value) return 'El descuento no puede ser mayor que el valor de la línea.'
  return ''
})
const pideSupervisor = computed(() => umbral.value >= 0 && descuento.value * 100 > bruto.value * umbral.value
  && caja.auth.permisos['caja.descuento_manual'] !== 'directo')

watch(() => props.indice, async (i) => {
  if (i < 0) return
  const d = caja.lineas[i]?.descuento
  tipo.value = d?.tipo || 'porcentaje'
  valor.value = d ? String(d.valor) : ''
  await nextTick()
  campo.value?.focus()
})

function aplicar() {
  if (error.value) return
  caja.ponerDescuento(props.indice, numero.value ? { tipo: tipo.value, valor: numero.value } : null)
  emit('cerrar')
}

function quitar() {
  caja.ponerDescuento(props.indice, null)
  emit('cerrar')
}
</script>

<template>
  <AppModal :open="indice >= 0 && Boolean(linea)" :title="`Descuento · ${linea?.producto.nombre || ''}`" width="30rem" @close="emit('cerrar')">
    <form class="descuento" @submit.prevent="aplicar">
      <p class="muted">{{ linea?.cantidad }} × {{ linea?.presentacion.nombre }} · valor de la línea {{ formatMoney(bruto) }}</p>
      <div class="tipo" role="radiogroup" aria-label="Tipo de descuento">
        <button type="button" role="radio" :aria-checked="tipo === 'porcentaje'" :class="{ activo: tipo === 'porcentaje' }" @click="tipo = 'porcentaje'">En %</button>
        <button type="button" role="radio" :aria-checked="tipo === 'valor'" :class="{ activo: tipo === 'valor' }" @click="tipo = 'valor'">En $</button>
      </div>
      <label for="descuento-valor">{{ tipo === 'porcentaje' ? 'Porcentaje' : 'Valor en pesos' }}</label>
      <input id="descuento-valor" ref="campo" v-model="valor" class="input" inputmode="numeric" autocomplete="off">
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-else-if="descuento" class="resumen">Descuento {{ formatMoney(descuento) }} · la línea queda en <strong>{{ formatMoney(bruto - descuento) }}</strong></p>
      <p v-if="pideSupervisor && !error" class="aviso">Supera el {{ umbral }} % permitido: al cobrar se pide la autorización del supervisor.</p>
      <div class="acciones">
        <button v-if="caja.lineas[indice]?.descuento" type="button" class="btn btn-secundario" @click="quitar">Quitar descuento</button>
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
