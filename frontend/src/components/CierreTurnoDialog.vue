<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { postData, ApiError } from '@/services/api'
import { formatMoney } from '@/utils/format'
import { imprimirCierre } from '@/utils/tiquete'
import AppModal from '@/components/AppModal.vue'

// Cerrar mi turno (F2-01 §1 cierre, 11-07): conteo por método de pago, contador de billetes para el efectivo y nota.
// En arqueo ciego el cajero no ve lo esperado. Si la diferencia pasa el umbral, el servidor pide nota y supervisor
// (la ventana del supervisor la abre el cliente HTTP).
// Con turnoId se vuelve a cerrar un turno cuyo cierre anuló el administrador (RN-TUR-06)
const props = defineProps({ open: { type: Boolean, default: false }, turnoId: { type: String, default: null } })
const emit = defineEmits(['cerrar', 'cerrado'])

const turno = ref(null)
const denominaciones = ref([])
const conteos = ref({}) // metodo_pago_id → texto
const billetes = ref({}) // denominación → cantidad
const menores = ref('')
const nota = ref('')
const error = ref('')
const abiertas = ref([])
const enviando = ref(false)
const cerrado = ref(null)
const primerCampo = ref(null)

const metodos = computed(() => (turno.value?.metodos || []))
const efectivo = computed(() => metodos.value.find((m) => m.tipo === 'efectivo'))
const sumaBilletes = computed(() => denominaciones.value.reduce((s, d) => s + d * (Number(billetes.value[d]) || 0), 0) + numero(menores.value))
const usaBilletes = computed(() => sumaBilletes.value > 0)

function numero(t) {
  return Number(String(t ?? '').replace(/\D/g, '')) || 0
}

function contadoDe(m) {
  if (m.tipo === 'efectivo' && usaBilletes.value) return sumaBilletes.value
  return conteos.value[m.metodo_pago_id] === '' || conteos.value[m.metodo_pago_id] == null ? null : numero(conteos.value[m.metodo_pago_id])
}

function diferenciaDe(m) {
  const c = contadoDe(m)
  return c == null || m.esperado == null ? null : c - m.esperado
}

watch(() => props.open, async (abierto) => {
  if (!abierto) return
  turno.value = null
  cerrado.value = null
  error.value = ''
  abiertas.value = []
  nota.value = ''
  billetes.value = {}
  menores.value = ''
  conteos.value = {}
  try {
    const r = await postData('/turno/actual')
    turno.value = props.turnoId ? await postData('/turno/resumen', { turno_id: props.turnoId }) : r.turno
    denominaciones.value = r.denominaciones || []
    if (!turno.value) error.value = 'No tiene un turno abierto.'
  } catch (e) {
    error.value = e.message
  }
  await nextTick()
  primerCampo.value?.focus()
})

async function cerrar() {
  error.value = ''
  abiertas.value = []
  const lista = []
  for (const m of metodos.value) {
    const contado = contadoDe(m)
    if (contado == null) {
      // Sin movimientos y sin conteo: no hace falta contarlo
      if (m.esperado === 0 || (m.esperado == null && !m.numero_ventas && m.tipo !== 'efectivo')) continue
      error.value = `Escriba lo que contó en ${m.nombre}.`
      return
    }
    const fila = { metodo_pago_id: m.metodo_pago_id, contado }
    if (m.tipo === 'efectivo' && usaBilletes.value) {
      fila.billetes = Object.fromEntries([...denominaciones.value.filter((d) => Number(billetes.value[d]) > 0).map((d) => [String(d), Number(billetes.value[d])]),
        ...(numero(menores.value) ? [['1', numero(menores.value)]] : [])])
    }
    lista.push(fila)
  }
  enviando.value = true
  try {
    cerrado.value = await postData('/turno/cerrar', { ...(props.turnoId ? { turno_id: props.turnoId } : {}), conteos: lista, nota: nota.value.trim() || null },
                                   { entidad: 'turno', entidadId: turno.value.id })
    emit('cerrado', cerrado.value)
  } catch (e) {
    error.value = e.message
    if (e instanceof ApiError && e.data?.codigo === 'ventas_abiertas') abiertas.value = e.data.ventas || []
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <AppModal :open="open" :title="cerrado ? 'Turno cerrado' : turnoId ? 'Volver a cerrar el turno' : 'Cerrar mi turno'" width="44rem" @close="emit('cerrar')">
    <div v-if="cerrado" class="cierre-hecho">
      <p>Turno de <strong>{{ cerrado.caja }}</strong> cerrado. Ventas: <strong>{{ formatMoney(cerrado.total_ventas) }}</strong> ({{ cerrado.numero_ventas }}).</p>
      <ul class="metodos">
        <li v-for="m in cerrado.metodos.filter((x) => x.contado != null)" :key="m.metodo_pago_id">
          <span>{{ m.nombre }}</span>
          <span class="badge" :class="m.diferencia ? (m.diferencia < 0 ? 'rojo' : 'ambar') : 'verde'">
            {{ m.diferencia ? `${m.diferencia > 0 ? '+' : ''}${formatMoney(m.diferencia)}` : 'Cuadrado' }}
          </span>
        </li>
      </ul>
      <div class="acciones">
        <button type="button" class="btn btn-secundario" @click="imprimirCierre(cerrado)">Imprimir</button>
        <button type="button" class="btn" @click="emit('cerrar')">Listo</button>
      </div>
    </div>
    <form v-else-if="turno" class="cierre" @submit.prevent="cerrar">
      <p class="muted">{{ turno.caja }} · abierto con base {{ formatMoney(turno.base) }} · {{ turno.numero_ventas }} venta{{ turno.numero_ventas !== 1 ? 's' : '' }}</p>
      <table class="tabla-conteo">
        <thead><tr><th>Método</th><th class="der">Esperado</th><th class="der">Contado</th><th class="der">Diferencia</th></tr></thead>
        <tbody>
          <tr v-for="(m, i) in metodos" :key="m.metodo_pago_id">
            <td>{{ m.nombre }}<small v-if="m.ciego && m.esperado == null" class="muted"> · arqueo ciego</small></td>
            <td class="der">{{ m.esperado == null ? '—' : formatMoney(m.esperado) }}</td>
            <td class="der">
              <input v-if="!(m.tipo === 'efectivo' && usaBilletes)" :ref="i === 0 ? (el) => (primerCampo = el) : undefined" v-model="conteos[m.metodo_pago_id]"
                     class="input" inputmode="numeric" :aria-label="`Contado en ${m.nombre}`" placeholder="$0">
              <strong v-else>{{ formatMoney(sumaBilletes) }}</strong>
            </td>
            <td class="der" :class="{ rojo: diferenciaDe(m) < 0, ambar: diferenciaDe(m) > 0 }">{{ diferenciaDe(m) == null ? '—' : formatMoney(diferenciaDe(m)) }}</td>
          </tr>
        </tbody>
      </table>

      <details v-if="efectivo" class="billetes" :open="usaBilletes">
        <summary>Contador de billetes (efectivo)</summary>
        <div class="rejilla-billetes">
          <label v-for="d in denominaciones" :key="d">
            <span>{{ formatMoney(d) }} ×</span>
            <input v-model="billetes[d]" class="input" type="number" min="0" inputmode="numeric" :aria-label="`Cantidad de ${formatMoney(d)}`">
          </label>
          <label class="menores">
            <span>Monedas y billetes menores $</span>
            <input v-model="menores" class="input" inputmode="numeric" aria-label="Monedas y billetes menores">
          </label>
        </div>
        <p class="muted">Total contado en efectivo: <strong>{{ formatMoney(sumaBilletes) }}</strong></p>
      </details>

      <div class="campo">
        <label for="cierre-nota">Nota del cajero (obligatoria si hay diferencia sobre el umbral)</label>
        <textarea id="cierre-nota" v-model="nota" class="input" rows="2" maxlength="500" />
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <ul v-if="abiertas.length" class="abiertas">
        <li v-for="v in abiertas" :key="v.id">{{ v.estado === 'en_espera' ? 'En espera' : 'Borrador' }}{{ v.nombre ? ` · ${v.nombre}` : '' }}</li>
      </ul>
      <div class="acciones">
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar</button>
        <button type="submit" class="btn" :disabled="enviando">Cerrar turno</button>
      </div>
    </form>
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else class="muted">Cargando…</p>
  </AppModal>
</template>

<style scoped>
.cierre,
.cierre-hecho {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.cierre p,
.cierre-hecho p {
  margin: 0;
}

.tabla-conteo {
  width: 100%;
  border-collapse: collapse;
}

.tabla-conteo th,
.tabla-conteo td {
  padding: 6px 4px;
  border-bottom: 1px solid var(--divisor);
  font-size: 14px;
  text-align: left;
}

.tabla-conteo th {
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
}

.tabla-conteo .der {
  text-align: right;
}

.tabla-conteo .input {
  width: 130px;
  min-height: 34px;
  text-align: right;
}

.rojo {
  color: var(--rojo-texto);
  font-weight: 600;
}

.ambar {
  color: var(--ambar);
  font-weight: 600;
}

.billetes summary {
  font-weight: 600;
  cursor: pointer;
}

.rejilla-billetes {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px 14px;
  margin: 10px 0;
}

.rejilla-billetes label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 13px;
}

.rejilla-billetes .input {
  width: 70px;
  min-height: 32px;
}

.rejilla-billetes .menores {
  grid-column: span 2;
}

.rejilla-billetes .menores .input {
  width: 110px;
}

.campo {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.campo label {
  color: var(--texto-secundario);
  font-size: 13px;
}

.error {
  color: var(--rojo-texto);
  font-weight: 600;
}

.abiertas {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
}

.metodos {
  margin: 0;
  padding: 0;
  list-style: none;
}

.metodos li {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  border-bottom: 1px solid var(--divisor);
}

.acciones {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
</style>
