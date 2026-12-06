<script setup>
import { ref, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import { imprimirAperturaCajon } from '@/utils/tiquete'
import AppModal from '@/components/AppModal.vue'

// Ventanas de la barra superior de la caja: abrir turno (F2-01 §1), ingreso o retiro de efectivo y abrir cajón (09-caja §9.2).
// Base distinta de la sugerida, retiro y abrir cajón pueden pedir supervisor: el cliente HTTP abre su ventana.
const props = defineProps({ modo: { type: String, default: null } }) // abrir | movimiento | cajon
const emit = defineEmits(['cerrar', 'hecho'])
const caja = useCajaStore()
const { busy, attempt } = useAction()

const base = ref('')
const nota = ref('')
const tipo = ref('ingreso')
const valor = ref('')
const motivo = ref('')
const primerCampo = ref(null)

const TITULOS = { abrir: 'Abrir turno', movimiento: 'Ingreso o retiro de efectivo', cajon: 'Abrir cajón' }

function numero(t) {
  return Number(String(t ?? '').replace(/\D/g, '')) || 0
}

watch(() => props.modo, async (m) => {
  if (!m) return
  base.value = String(caja.contexto?.caja?.base_defecto ?? 0)
  nota.value = ''
  tipo.value = 'ingreso'
  valor.value = ''
  motivo.value = ''
  await nextTick()
  primerCampo.value?.focus()
})

async function enviar() {
  if (props.modo === 'abrir') {
    const r = await attempt(() => caja.abrirTurno(numero(base.value), nota.value.trim()), { success: 'Turno abierto. ¡Buenas ventas!' })
    if (r !== undefined) emit('hecho')
    return
  }
  if (props.modo === 'movimiento') {
    const r = await attempt(() => caja.movimiento(tipo.value, numero(valor.value), motivo.value.trim()),
      { success: tipo.value === 'ingreso' ? 'Ingreso registrado.' : 'Retiro registrado.' })
    if (r !== undefined) emit('hecho')
    return
  }
  const r = await attempt(() => caja.movimiento('apertura_cajon', null, motivo.value.trim()), { success: 'Apertura del cajón registrada.' })
  if (r !== undefined) {
    imprimirAperturaCajon(caja.contexto?.caja?.nombre, motivo.value.trim())
    emit('hecho')
  }
}
</script>

<template>
  <AppModal :open="Boolean(modo)" :title="TITULOS[modo] || ''" width="30rem" @close="emit('cerrar')">
    <form class="formulario" @submit.prevent="enviar">
      <template v-if="modo === 'abrir'">
        <p class="muted">{{ caja.contexto?.caja?.nombre }} · {{ caja.contexto?.sede?.nombre }}. Cuente el efectivo con que empieza la caja.</p>
        <div class="field">
          <label for="turno-base">Base en efectivo</label>
          <input id="turno-base" ref="primerCampo" v-model="base" class="input" inputmode="numeric" autocomplete="off" required>
          <small class="muted">Sugerida: {{ formatMoney(caja.contexto?.caja?.base_defecto) }}. Una base distinta pide autorización del supervisor.</small>
        </div>
        <div class="field">
          <label for="turno-nota">Nota (opcional)</label>
          <input id="turno-nota" v-model="nota" class="input" maxlength="300">
        </div>
      </template>
      <template v-else-if="modo === 'movimiento'">
        <div class="tipos" role="radiogroup" aria-label="Tipo de movimiento">
          <label class="check"><input v-model="tipo" type="radio" value="ingreso"> Ingreso (entra efectivo)</label>
          <label class="check"><input v-model="tipo" type="radio" value="retiro"> Retiro (sale efectivo)</label>
        </div>
        <div class="field">
          <label for="mov-valor">Valor</label>
          <input id="mov-valor" ref="primerCampo" v-model="valor" class="input" inputmode="numeric" autocomplete="off" required>
        </div>
        <div class="field">
          <label for="mov-motivo">Motivo</label>
          <input id="mov-motivo" v-model="motivo" class="input" minlength="3" maxlength="200" required>
        </div>
      </template>
      <template v-else-if="modo === 'cajon'">
        <p class="muted">Abrir el cajón sin una venta queda registrado y, según su rol, pide autorización del supervisor.</p>
        <div class="field">
          <label for="cajon-motivo">Motivo</label>
          <input id="cajon-motivo" ref="primerCampo" v-model="motivo" class="input" minlength="3" maxlength="200" required>
        </div>
      </template>
      <div class="form-actions">
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar</button>
        <button type="submit" class="btn" :disabled="busy" :aria-busy="busy">{{ modo === 'abrir' ? 'Abrir turno' : modo === 'cajon' ? 'Abrir cajón' : 'Registrar' }}</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.formulario p {
  margin: 0;
}

.tipos {
  display: flex;
  gap: 18px;
}
</style>
