<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import { imprimirAbono } from '@/utils/tiquete'
import AppModal from '@/components/AppModal.vue'

// Registrar abono (F3 bloque 3, tarea 3.5). Desde la caja el dinero entra al turno abierto y cuadra en el arqueo;
// desde el módulo Créditos queda solo el registro del abono. Siempre deja comprobante imprimible y enlace.
const props = defineProps({
  creditos: { type: Array, required: true }, // [{ id, venta, saldo, proxima, cliente? }] con saldo pendiente
  cliente: { type: String, default: '' },
  creditoId: { type: String, default: '' },
  desdeCaja: { type: Boolean, default: false },
})
const emit = defineEmits(['cerrar', 'hecho'])
const { busy, attempt, quiet } = useAction()

const metodos = ref([])
const elegido = ref(props.creditoId || props.creditos[0]?.id || '')
const metodoId = ref('')
// Sugerencia: la próxima cuota (o el saldo si es menor). Se pone al abrir, no después de cargar: nunca pisa lo que se escribió
const inicial = props.creditos.find((c) => c.id === (props.creditoId || props.creditos[0]?.id))
const valor = ref(inicial?.proxima?.valor ? String(Math.min(inicial.proxima.valor, inicial.saldo)) : '')
const referencia = ref('')
const hecho = ref(null)
const clave = nuevaClave()

const credito = computed(() => props.creditos.find((c) => c.id === elegido.value))
const metodo = computed(() => metodos.value.find((m) => m.id === metodoId.value))
const numero = computed(() => Number(valor.value) || 0)
const error = computed(() => {
  if (!credito.value) return 'Elige el crédito.'
  if (numero.value <= 0) return ''
  if (numero.value > credito.value.saldo) return `El abono supera el saldo (${formatMoney(credito.value.saldo)}).`
  return ''
})
const listo = computed(() => credito.value && metodo.value && numero.value > 0 && !error.value && (!metodo.value.requiere_referencia || referencia.value.trim()))

onMounted(async () => {
  const lista = await quiet(() => postData('/metodo_pago/list'))
  metodos.value = (lista || []).filter((m) => !['credito', 'saldo_favor'].includes(m.tipo))
  metodoId.value = metodos.value.find((m) => m.tipo === 'efectivo')?.id || metodos.value[0]?.id || ''
})

async function guardar() {
  if (!listo.value || busy.value) return
  const r = await attempt(() => postData('/credito/abonar', {
    credito_id: elegido.value, valor: numero.value, metodo_pago_id: metodoId.value, referencia: referencia.value.trim() || null,
    desde_caja: props.desdeCaja,
  }, { headers: { 'Idempotency-Key': clave } }), { success: 'Abono registrado.' })
  if (!r) return
  hecho.value = r
  emit('hecho', r)
  if (props.desdeCaja) imprimirAbono(r.comprobante)
}
</script>

<template>
  <AppModal open :title="hecho ? 'Abono registrado' : 'Registrar abono'" width="30rem" @close="emit('cerrar')">
    <template v-if="!hecho">
      <form class="form-abono" @submit.prevent="guardar">
        <p v-if="cliente" class="muted">{{ cliente }}</p>
        <div class="field">
          <label for="abono-credito">Crédito</label>
          <select id="abono-credito" v-model="elegido" class="input">
            <option v-for="c in creditos" :key="c.id" :value="c.id">
              {{ c.venta || 'Venta' }} · saldo {{ formatMoney(c.saldo) }}</option>
          </select>
          <small v-if="credito?.proxima" class="muted">Próxima cuota {{ formatMoney(credito.proxima.valor) }}</small>
        </div>
        <div class="field">
          <label for="abono-valor">Valor del abono</label>
          <input id="abono-valor" v-model="valor" class="input" type="number" min="1" :max="credito?.saldo" inputmode="numeric" autocomplete="off">
          <button v-if="credito" class="enlace" type="button" @click="valor = String(credito.saldo)">Pagar todo el saldo ({{ formatMoney(credito.saldo) }})</button>
        </div>
        <div class="field">
          <label for="abono-metodo">Método de pago</label>
          <select id="abono-metodo" v-model="metodoId" class="input">
            <option v-for="m in metodos" :key="m.id" :value="m.id">{{ m.nombre }}</option>
          </select>
        </div>
        <div v-if="metodo?.requiere_referencia" class="field">
          <label for="abono-ref">Referencia</label>
          <input id="abono-ref" v-model="referencia" class="input" maxlength="60" autocomplete="off">
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <p class="muted nota">{{ desdeCaja ? 'El dinero entra al turno abierto de esta caja.' : 'Se registra en el crédito; no entra a ningún turno de caja.' }}</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
          <button class="btn" type="submit" :disabled="!listo || busy" :aria-busy="busy">Registrar abono</button>
        </div>
      </form>
    </template>
    <template v-else>
      <ul class="lista-datos">
        <li><span>Abono</span><strong>{{ formatMoney(hecho.valor) }}</strong></li>
        <li><span>Saldo pendiente</span><strong>{{ formatMoney(hecho.saldo) }}</strong></li>
        <li><span>Enlace del comprobante</span><a :href="hecho.enlace" target="_blank" rel="noopener">Abrir</a></li>
      </ul>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="imprimirAbono(hecho.comprobante)">Imprimir comprobante</button>
        <button class="btn" type="button" @click="emit('cerrar')">Listo</button>
      </div>
    </template>
  </AppModal>
</template>

<style scoped>
.form-abono {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.field .input {
  width: 100%;
}

.nota {
  margin: 0;
  font-size: 13px;
}
</style>
