<script setup>
import { computed, ref } from 'vue'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Devolución al proveedor (RN-COM-03): sale del mismo lote de la compra, desde la ubicación donde esté ahora
// (por ejemplo cuarentena). Si el rol la tiene "con supervisor", el cliente HTTP pide la autorización.
const props = defineProps({ compra: { type: Object, required: true } })
const emit = defineEmits(['cerrar', 'hecho'])
const { busy, attempt } = useAction()
const clave = nuevaClave()

const motivo = ref('vencido')
const observacion = ref('')
const filas = ref(props.compra.lineas.filter((l) => l.disponible_devolver > 0).map((l) => {
  const conExistencia = l.existencias.filter((x) => x.unidades > 0)
  const preferida = conExistencia.find((x) => !x.vendible) || conExistencia.find((x) => x.ubicacion_id === l.ubicacion_id) || conExistencia[0]
  return { linea: l, unidades: '', ubicacion_id: preferida?.ubicacion_id || l.ubicacion_id, opciones: conExistencia }
}))

function hayEn(f) {
  return f.opciones.find((x) => x.ubicacion_id === f.ubicacion_id)?.unidades || 0
}

function valor(f) {
  const u = Number(f.unidades || 0)
  if (!u) return 0
  const total = f.linea.subtotal + f.linea.impuesto_valor
  return u === f.linea.disponible_devolver ? total - f.linea.valor_devuelto : Math.round(total * u / f.linea.unidades)
}

const total = computed(() => filas.value.reduce((s, f) => s + valor(f), 0))
const elegidas = computed(() => filas.value.filter((f) => Number(f.unidades) > 0))

async function confirmar() {
  const cuerpo = { compra_id: props.compra.id, motivo: motivo.value, ...(observacion.value.trim() ? { observacion: observacion.value.trim() } : {}),
                   lineas: elegidas.value.map((f) => ({ compra_linea_id: f.linea.id, unidades: Number(f.unidades), ubicacion_id: f.ubicacion_id })) }
  const r = await attempt(() => postData('/compra/devolver', cuerpo, { headers: { 'Idempotency-Key': clave }, entidad: 'compra', entidadId: props.compra.id }),
    { success: 'Devolución al proveedor registrada.' })
  if (r) emit('hecho', r)
}
</script>

<template>
  <AppModal :open="true" :title="`Devolver a ${compra.proveedor.nombre}`" width="50rem" @close="emit('cerrar')">
    <form @submit.prevent="confirmar">
      <p class="muted">Factura {{ compra.factura_numero }}. La mercancía sale del mismo lote; elige la ubicación donde está ahora.</p>
      <table class="tabla">
        <thead><tr><th>Producto · lote</th><th>Puede volver</th><th>Desde</th><th>Unidades</th><th class="num">Valor</th></tr></thead>
        <tbody>
          <tr v-for="f in filas" :key="f.linea.id">
            <td><strong>{{ f.linea.producto }}</strong><small class="sub">{{ f.linea.lote ? `Lote ${f.linea.lote}` : 'Sin lote' }}</small></td>
            <td>{{ f.linea.disponible_devolver }} u</td>
            <td>
              <select v-if="f.opciones.length" v-model="f.ubicacion_id" class="input sm" :aria-label="`Ubicación de ${f.linea.producto}`">
                <option v-for="o in f.opciones" :key="o.ubicacion_id" :value="o.ubicacion_id">{{ o.ubicacion }} ({{ o.unidades }} u)</option>
              </select>
              <span v-else class="muted">Ya no hay existencia</span>
            </td>
            <td><input v-model="f.unidades" class="input sm cantidad" type="number" min="0" :max="Math.min(f.linea.disponible_devolver, hayEn(f))"
                       :disabled="!f.opciones.length" :aria-label="`Unidades de ${f.linea.producto}`"></td>
            <td class="num">{{ valor(f) ? formatMoney(valor(f)) : '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="!filas.length" class="vacio">Todo lo de esta compra ya se devolvió.</p>
      <div class="form-grid">
        <div class="field"><label for="dp-motivo">Motivo</label>
          <select id="dp-motivo" v-model="motivo" class="input">
            <option v-for="(nombre, codigo) in compra.motivos_devolucion" :key="codigo" :value="codigo">{{ nombre }}</option>
          </select></div>
        <div class="field"><label for="dp-obs">Observación{{ motivo === 'otro' ? ' (obligatoria)' : '' }}</label>
          <input id="dp-obs" v-model="observacion" class="input" maxlength="200" :required="motivo === 'otro'"></div>
      </div>
      <div class="form-actions">
        <span class="total">Total a devolver: <strong>{{ formatMoney(total) }}</strong></span>
        <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy || !elegidas.length" :aria-busy="busy">Devolver al proveedor</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.sm {
  height: 36px;
  padding: 4px 8px;
}

.cantidad {
  width: 6rem;
}

.total {
  margin-right: auto;
  align-self: center;
}
</style>
