<script setup>
import { computed, onMounted, ref } from 'vue'
import { descargar, postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Pedido sugerido (11-04, flujo 3): lo que está en el mínimo o agotado con ventas perdidas, redondeado a la presentación de
// compra. Las cantidades se ajustan aquí y se exporta a Excel o PDF, o se arma el mensaje de WhatsApp. No hay órdenes de compra.
const props = defineProps({ sedeId: { type: String, default: null } })
const emit = defineEmits(['cerrar'])
const { busy, attempt, quiet } = useAction()

const datos = ref(null)
const proveedorId = ref('')
const cantidades = ref({})

async function cargar() {
  const r = await quiet(() => postData('/compra/sugerencia', { ...(props.sedeId ? { sede_id: props.sedeId } : {}),
                                                              ...(proveedorId.value ? { proveedor_id: proveedorId.value } : {}) }))
  if (!r) return
  datos.value = r
  cantidades.value = Object.fromEntries(r.items.map((i) => [i.producto_id, i.cantidad]))
}

const elegidos = computed(() => (datos.value?.items || []).filter((i) => Number(cantidades.value[i.producto_id]) > 0))
const total = computed(() => elegidos.value.reduce((s, i) => s + (i.costo || 0) * Number(cantidades.value[i.producto_id]), 0))
const conCosto = computed(() => (datos.value?.items || []).some((i) => i.costo != null))

function cuerpo() {
  return { ...(props.sedeId ? { sede_id: props.sedeId } : {}), ...(proveedorId.value ? { proveedor_id: proveedorId.value } : {}),
           items: (datos.value?.items || []).map((i) => ({ producto_id: i.producto_id, cantidad: Number(cantidades.value[i.producto_id] || 0) })) }
}

async function exportar(formato = 'xlsx') {
  await attempt(() => descargar('/compra/sugerencia_exportar', { ...cuerpo(), formato }))
}

const mensaje = computed(() => {
  const proveedor = datos.value?.proveedores.find((p) => p.id === proveedorId.value)
  const lineas = elegidos.value.map((i) => `• ${Number(cantidades.value[i.producto_id])} ${i.presentacion} — ${i.producto}${i.laboratorio ? ` (${i.laboratorio})` : ''}`)
  return [`Hola${proveedor ? ` ${proveedor.nombre}` : ''}, este es nuestro pedido:`, '', ...lineas, '', 'Gracias.'].join('\n')
})

function whatsapp() {
  window.open(`https://wa.me/?text=${encodeURIComponent(mensaje.value)}`, '_blank', 'noopener')
}

async function copiar() {
  try {
    await navigator.clipboard.writeText(mensaje.value)
  } catch {
    /* el navegador puede negar el portapapeles: el mensaje sigue en WhatsApp */
  }
}

onMounted(cargar)
</script>

<template>
  <AppModal :open="true" title="Pedido sugerido" width="62rem" @close="emit('cerrar')">
    <div v-if="datos">
      <div class="barra">
        <p class="muted">Productos en el mínimo o por debajo, y agotados con ventas perdidas en los últimos {{ datos.dias_ventas_perdidas }} días
          ({{ datos.sede.nombre }}). Se pide hasta el máximo y se redondea a la presentación de compra.</p>
        <select v-model="proveedorId" class="input" aria-label="Proveedor habitual" @change="cargar">
          <option value="">Todos los proveedores</option>
          <option v-for="p in datos.proveedores" :key="p.id" :value="p.id">{{ p.nombre }}</option>
        </select>
      </div>
      <div v-if="datos.items.length" class="tabla-envoltura">
        <table class="tabla">
          <thead>
            <tr><th>Producto</th><th class="num">Hay</th><th class="num">Mínimo</th><th class="num">Perdidas</th><th>Pedir</th><th>Proveedor habitual</th>
              <th v-if="conCosto" class="num">Costo</th></tr>
          </thead>
          <tbody>
            <tr v-for="i in datos.items" :key="i.producto_id">
              <td><strong>{{ i.producto }}</strong><small class="sub">{{ i.laboratorio || '' }}{{ i.laboratorio ? ' · ' : '' }}{{ i.motivo }}</small></td>
              <td class="num">{{ i.existencia.toLocaleString('es-CO') }}</td>
              <td class="num">{{ i.minimo != null ? i.minimo.toLocaleString('es-CO') : '—' }}</td>
              <td class="num">{{ i.ventas_perdidas || '—' }}</td>
              <td>
                <div class="pedir">
                  <input v-model="cantidades[i.producto_id]" class="input sm num-input" type="number" min="0" :aria-label="`Cantidad a pedir de ${i.producto}`">
                  <span>{{ i.presentacion }}</span>
                </div>
                <small class="sub">= {{ (Number(cantidades[i.producto_id] || 0) * i.factor).toLocaleString('es-CO') }} u (faltan {{ i.necesidad.toLocaleString('es-CO') }})</small>
              </td>
              <td>{{ i.proveedor || '—' }}</td>
              <td v-if="conCosto" class="num">{{ i.costo != null ? formatMoney(i.costo) : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="vacio">Nada por pedir: ningún producto está en el mínimo ni se agotó con ventas perdidas.</p>
      <div v-if="datos.items.length" class="pie">
        <span>{{ elegidos.length }} {{ elegidos.length === 1 ? 'producto' : 'productos' }}<template v-if="conCosto && total"> · aprox. {{ formatMoney(total) }} antes de IVA</template></span>
        <div class="acciones">
          <button class="btn btn-secundario" type="button" :disabled="busy || !elegidos.length" @click="copiar">Copiar texto</button>
          <button class="btn btn-secundario" type="button" :disabled="busy || !elegidos.length" @click="whatsapp">Enviar por WhatsApp</button>
          <button class="btn btn-secundario" type="button" :disabled="busy || !elegidos.length" @click="exportar('pdf')">Descargar PDF</button>
          <button class="btn" type="button" :disabled="busy || !elegidos.length" @click="exportar('xlsx')">Exportar a Excel</button>
        </div>
      </div>
    </div>
    <p v-else class="vacio">Calculando el pedido…</p>
  </AppModal>
</template>

<style scoped>
.barra {
  align-items: start;
  display: flex;
  gap: 1rem;
  justify-content: space-between;
  margin-bottom: 0.75rem;
}
.barra p {
  margin: 0;
}
.barra select {
  max-width: 16rem;
}
.tabla-envoltura {
  max-height: 55vh;
  overflow: auto;
}
.sub {
  color: var(--texto-suave, #64748b);
  display: block;
}
.pedir {
  align-items: center;
  display: flex;
  gap: 0.4rem;
}
.num-input {
  width: 4.5rem;
}
.num {
  text-align: right;
}
.pie {
  align-items: center;
  display: flex;
  gap: 1rem;
  justify-content: space-between;
  margin-top: 1rem;
}
.acciones {
  display: flex;
  gap: 0.5rem;
}
</style>
