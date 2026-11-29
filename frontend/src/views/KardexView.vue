<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { postData, descargar } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatFechaHora, formatMoney } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'

// Kardex del producto (F1-04 §9.5): saldo inicial, cada movimiento con su saldo y saldo final; exportable a Excel
const route = useRoute()
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const TIPOS = {
  carga_inicial: 'Carga inicial', compra: 'Compra', venta: 'Venta', devolucion_venta: 'Devolución de venta', devolucion_proveedor: 'Devolución a proveedor',
  traslado_salida: 'Traslado (sale)', traslado_entrada: 'Traslado (entra)', ajuste_positivo: 'Ajuste +', ajuste_negativo: 'Ajuste −', merma: 'Merma',
  anulacion: 'Anulación',
}
const filtros = ref({ desde: '', hasta: '' })
const kardex = ref(null)
const verCostos = computed(() => auth.can('ver.costos'))

function cuerpo() {
  return { producto_id: route.params.id, ...(filtros.value.desde ? { desde: filtros.value.desde } : {}), ...(filtros.value.hasta ? { hasta: filtros.value.hasta } : {}) }
}

async function load() {
  kardex.value = await quiet(() => postData('/inventario/kardex', cuerpo()))
}

async function exportar() {
  await attempt(() => descargar('/inventario/kardex_exportar', cuerpo()), { success: 'Kardex descargado.' })
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader contexto="Inventario · Productos" :titulo="`Kardex · ${kardex?.producto?.nombre || ''}`"
                :subtitulo="kardex ? `Saldo actual: ${kardex.saldo_final_texto} (${kardex.saldo_final} ${kardex.producto.unidad_minima}${kardex.saldo_final === 1 || kardex.producto.unidad_minima.endsWith('s') ? '' : 's'})` : ''">
      <RouterLink :to="{ name: 'productos', query: { p: route.params.id } }" class="btn btn-secundario">Volver al producto</RouterLink>
      <button class="btn" type="button" :disabled="busy || !kardex" @click="exportar">Exportar a Excel</button>
    </PageHeader>

    <form class="filtros" @submit.prevent="load">
      <div class="field"><label for="k-desde">Desde</label><input id="k-desde" v-model="filtros.desde" class="input" type="date"></div>
      <div class="field"><label for="k-hasta">Hasta</label><input id="k-hasta" v-model="filtros.hasta" class="input" type="date"></div>
      <button class="btn btn-secundario" type="submit">Filtrar</button>
    </form>

    <section v-if="kardex" class="tarjeta tarjeta-tabla" aria-label="Movimientos">
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead><tr><th>Fecha</th><th>Movimiento</th><th>Lote</th><th>Ubicación</th><th class="num">Entrada</th><th class="num">Salida</th>
            <th class="num">Saldo</th><th v-if="verCostos" class="num">Costo unitario</th><th>Usuario</th><th>Motivo</th></tr></thead>
          <tbody>
            <tr class="saldo"><td colspan="6">Saldo inicial</td><td class="num">{{ kardex.saldo_inicial }}</td><td v-if="verCostos" /><td /><td /></tr>
            <tr v-for="(m, i) in kardex.movimientos" :key="i">
              <td class="nowrap">{{ formatFechaHora(m.fecha) }}</td>
              <td><span class="badge" :class="m.entrada ? 'verde' : 'rojo'">{{ TIPOS[m.tipo] || m.tipo }}</span></td>
              <td>{{ m.lote }}</td>
              <td>{{ m.ubicacion }}<small v-if="auth.usuario.sedes.length > 1" class="sub">{{ m.sede }}</small></td>
              <td class="num">{{ m.entrada ?? '' }}</td>
              <td class="num">{{ m.salida ?? '' }}</td>
              <td class="num"><strong>{{ m.saldo }}</strong></td>
              <td v-if="verCostos" class="num">{{ m.costo_unitario != null ? formatMoney(m.costo_unitario) : '' }}</td>
              <td>{{ m.usuario }}</td>
              <td class="motivo">{{ m.motivo }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="!kardex.movimientos.length" class="vacio">Sin movimientos en ese periodo.</p>
        <p v-if="kardex.truncado" class="vacio">Se muestran los primeros 2.000 movimientos: acota las fechas o exporta.</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.filtros {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  margin-bottom: 16px;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}

.saldo td {
  background: var(--superficie-suave);
  font-weight: 600;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.motivo {
  max-width: 16rem;
  color: var(--texto-secundario);
}
</style>
