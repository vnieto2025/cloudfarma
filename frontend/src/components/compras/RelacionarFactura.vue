<script setup>
import { ref } from 'vue'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import ProductoBuscador from '@/components/ProductoBuscador.vue'

// Productos de la factura electrónica que el sistema no reconoció (11-04, flujo 2). Se relacionan una vez con la presentación
// del catálogo y la próxima factura de ese proveedor los trae solos; lo que no se recibe (publicidad, fletes) se deja por fuera.
const props = defineProps({ borrador: { type: Object, required: true }, puedeEditar: { type: Boolean, default: true } })
const emit = defineEmits(['actualizado'])
const { busy, attempt, quiet } = useAction()

const abierto = ref(null) // clave del producto de la factura que se está relacionando
const producto = ref(null)
const presentaciones = ref([])
const presentacionId = ref('')

function abrir(item) {
  abierto.value = item.clave
  producto.value = null
  presentaciones.value = []
  presentacionId.value = ''
}

async function elegido(p) {
  const detalle = await quiet(() => postData('/producto/get', { producto_id: p.id }))
  if (!detalle) return
  producto.value = { id: p.id, nombre: p.nombre }
  presentaciones.value = detalle.presentaciones || []
  const compra = presentaciones.value.filter((x) => x.es_compra)
  const preferida = (compra.length ? compra : presentaciones.value).reduce((a, b) => (!a || b.factor > a.factor ? b : a), null)
  presentacionId.value = preferida?.id || ''
}

async function relacionar(item) {
  const r = await attempt(() => postData('/compra/relacionar', { borrador_id: props.borrador.id, clave: item.clave, presentacion_id: presentacionId.value }),
    { success: 'Producto relacionado: la próxima factura de este proveedor lo trae solo.' })
  if (r) {
    abierto.value = null
    emit('actualizado', r)
  }
}

async function dejarPorFuera(item) {
  if (!window.confirm(`¿No recibir «${item.descripcion}»? No entra al inventario.`)) return
  const r = await attempt(() => postData('/compra/relacionar', { borrador_id: props.borrador.id, clave: item.clave, descartar: true }),
    { success: 'Producto dejado por fuera de la recepción.' })
  if (r) emit('actualizado', r)
}
</script>

<template>
  <section class="tarjeta sin-relacionar" aria-labelledby="t-sin-relacionar">
    <h2 id="t-sin-relacionar">Productos de la factura sin relacionar ({{ borrador.sin_relacionar.length }})</h2>
    <p class="muted">El sistema no los reconoció por el código de barras. Dile cuál es cada uno; se recuerda para las próximas facturas de este proveedor.</p>
    <ul class="items">
      <li v-for="item in borrador.sin_relacionar" :key="item.clave">
        <div class="fila">
          <div class="desc">
            <strong>{{ item.descripcion }}</strong>
            <small class="sub">
              <template v-if="item.codigo">Código {{ item.codigo }} · </template>
              {{ item.cantidad_texto || '—' }} × {{ item.costo != null ? formatMoney(item.costo) : '—' }}
              <template v-if="item.iva_pct"> · IVA {{ String(item.iva_pct).replace('.', ',') }} %</template>
              <template v-if="item.lote"> · lote {{ item.lote }}</template>
            </small>
          </div>
          <div v-if="puedeEditar && abierto !== item.clave" class="botones">
            <button class="btn btn-secundario sm" type="button" :aria-label="`Relacionar ${item.descripcion}`" @click="abrir(item)">Relacionar</button>
            <button class="enlace" type="button" :aria-label="`No recibir ${item.descripcion}`" @click="dejarPorFuera(item)">No recibir</button>
          </div>
        </div>
        <div v-if="abierto === item.clave" class="relacion">
          <ProductoBuscador :id="`relacionar-${item.clave}`" etiqueta="¿Cuál producto del catálogo es?" @elegido="elegido" />
          <template v-if="producto">
            <div class="field">
              <label :for="`pres-${item.clave}`">{{ producto.nombre }} · llega en</label>
              <select :id="`pres-${item.clave}`" v-model="presentacionId" class="input">
                <option v-for="p in presentaciones" :key="p.id" :value="p.id">{{ p.nombre }} ({{ p.factor }} u)</option>
              </select>
            </div>
          </template>
          <div class="botones">
            <button class="btn sm" type="button" :disabled="busy || !presentacionId" @click="relacionar(item)">Relacionar</button>
            <button class="enlace" type="button" @click="abierto = null">Cancelar</button>
          </div>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.sin-relacionar {
  border-left: 4px solid var(--ambar, #b7791f);
  margin-bottom: 1rem;
}
.sin-relacionar h2 {
  font-size: 1rem;
  margin: 0 0 0.25rem;
}
.items {
  list-style: none;
  margin: 0.75rem 0 0;
  padding: 0;
}
.items > li {
  border-top: 1px solid var(--borde, #e2e8f0);
  padding: 0.6rem 0;
}
.fila {
  align-items: center;
  display: flex;
  gap: 1rem;
  justify-content: space-between;
}
.desc {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.sub {
  color: var(--texto-suave, #64748b);
}
.botones {
  align-items: center;
  display: flex;
  flex-shrink: 0;
  gap: 0.75rem;
}
.relacion {
  align-items: end;
  display: grid;
  gap: 0.75rem;
  grid-template-columns: minmax(16rem, 1fr) minmax(12rem, 16rem) auto;
  margin-top: 0.6rem;
}
.relacion .field {
  margin: 0;
}
</style>
