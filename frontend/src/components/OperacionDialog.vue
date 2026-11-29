<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { nuevaClave } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'
import ProductoBuscador from '@/components/ProductoBuscador.vue'

// Una ventana para las operaciones de inventario (F1-04 §9): carga inicial, ajuste, merma y traslado.
// Si la operación pide supervisor, el cliente HTTP abre la ventana de autorización y la repite con la misma clave.
const props = defineProps({
  modo: { type: String, required: true }, // carga | ajuste | merma | traslado
  origen: { type: Object, default: null }, // { producto_id, producto, lote_id, lote, ubicacion_id, ubicacion, unidades, cantidad }
})
const emit = defineEmits(['cerrar', 'hecho'])
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const TITULOS = { carga: 'Cargar inventario inicial', ajuste: 'Ajuste de inventario', merma: 'Dar de baja (merma)', traslado: 'Trasladar' }
const motivos = ref(null)
const ubicaciones = ref([])
const producto = ref(null)
const existencias = ref([])
const clave = nuevaClave()
const f = ref({ sentido: '-', motivo: props.modo === 'merma' ? 'vencido' : 'error_conteo', observacion: '', lote_key: '', lote: '', vence_en: '',
                ubicacion_id: '', destino_id: '', cajas: '', sueltas: '', costo: '', motivo_texto: '' })

const nuevoLote = computed(() => props.modo === 'carga' || (props.modo === 'ajuste' && f.value.sentido === '+' && f.value.lote_key === 'nuevo'))
const listaMotivos = computed(() => {
  if (!motivos.value) return {}
  if (props.modo === 'merma') return motivos.value.merma
  return f.value.sentido === '+' ? motivos.value.positivos : motivos.value.negativos
})
const observacionObligatoria = computed(() => ['otro', 'robo'].includes(f.value.motivo))
const destinos = computed(() => ubicaciones.value.filter((u) => u.id !== (props.origen?.ubicacion_id || f.value.ubicacion_id)))
const loteElegido = computed(() => existencias.value.find((e) => `${e.lote_id}|${e.ubicacion_id}` === f.value.lote_key))

async function cargarUbicaciones() {
  const sedes = props.modo === 'traslado' ? auth.usuario.sedes : auth.usuario.sedes.slice(0, 1)
  const listas = await Promise.all(sedes.map((s) => quiet(() => postData('/ubicacion/list', { sede_id: s.id }))))
  ubicaciones.value = listas.flatMap((l) => (l?.ubicaciones || []).filter((u) => u.activo && !u.tiene_hijas)
    .map((u) => ({ ...u, sede: l.sede.nombre, sede_id: l.sede.id })))
}

async function elegirProducto(p) {
  const ficha = await quiet(() => postData('/producto/get', { producto_id: p.id }))
  if (!ficha) return
  producto.value = ficha
  if (props.modo !== 'carga') {
    existencias.value = ((await quiet(() => postData('/inventario/existencias', { producto_id: p.id })))?.existencias || [])
      .filter((e) => e.sede_id === auth.usuario.sedes[0].id)
    f.value.lote_key = existencias.value.length ? `${existencias.value[0].lote_id}|${existencias.value[0].ubicacion_id}` : 'nuevo'
  }
}

onMounted(async () => {
  if (props.modo === 'ajuste' || props.modo === 'merma') motivos.value = await quiet(() => postData('/inventario/motivos'))
  await cargarUbicaciones()
  if (props.origen) {
    await elegirProducto({ id: props.origen.producto_id })
    f.value.lote_key = `${props.origen.lote_id}|${props.origen.ubicacion_id}`
  }
})

function cantidad() {
  return { cajas: f.value.cajas === '' ? null : Number(f.value.cajas), sueltas: f.value.sueltas === '' ? null : Number(f.value.sueltas) }
}

async function guardar() {
  const ficha = producto.value
  const compra = ficha?.presentacion_compra
  let ruta, cuerpo, exito
  if (props.modo === 'carga') {
    ruta = '/inventario/carga_inicial'
    exito = 'Inventario cargado.'
    cuerpo = { lineas: [{ producto_id: ficha.id, ubicacion_id: f.value.ubicacion_id, lote: f.value.lote || null, vence_en: f.value.vence_en || null,
                          ...cantidad(), costo: f.value.costo === '' ? null : Number(f.value.costo), costo_presentacion_id: compra?.id || null }] }
  } else if (props.modo === 'traslado') {
    const [loteId, ubicacionId] = f.value.lote_key.split('|')
    ruta = '/inventario/traslado'
    exito = 'Traslado registrado.'
    cuerpo = { origen_id: ubicacionId, destino_id: f.value.destino_id, motivo: f.value.motivo_texto || null, lineas: [{ lote_id: loteId, ...cantidad() }] }
  } else {
    const [loteId, ubicacionId] = f.value.lote_key === 'nuevo' ? [null, f.value.ubicacion_id] : f.value.lote_key.split('|')
    ruta = props.modo === 'merma' ? '/inventario/merma' : '/inventario/ajuste'
    exito = props.modo === 'merma' ? 'Merma registrada.' : 'Ajuste registrado.'
    cuerpo = { motivo_codigo: f.value.motivo, observacion: f.value.observacion || null, lineas: [{
      producto_id: ficha.id, lote_id: loteId, ubicacion_id: ubicacionId, sentido: props.modo === 'merma' ? '-' : f.value.sentido,
      lote: nuevoLote.value ? f.value.lote : null, vence_en: nuevoLote.value ? f.value.vence_en || null : null, ...cantidad() }] }
  }
  const r = await attempt(() => postData(ruta, cuerpo, { headers: { 'Idempotency-Key': clave }, entidad: props.modo === 'traslado' ? null : props.modo }),
    { success: exito })
  if (r !== undefined) emit('hecho', r)
}
</script>

<template>
  <AppModal :open="true" :title="TITULOS[modo]" width="38rem" @close="emit('cerrar')">
    <form class="formulario" @submit.prevent="guardar">
      <p v-if="origen" class="contexto"><strong>{{ origen.producto }}</strong> · lote {{ origen.lote }} · {{ origen.ubicacion }} ({{ origen.cantidad }})</p>
      <template v-else>
        <ProductoBuscador v-if="!producto" id="op-producto" @elegido="elegirProducto" />
        <p v-else class="contexto"><strong>{{ producto.nombre }}</strong>
          <button class="enlace" type="button" @click="producto = null; existencias = []">Cambiar</button></p>
      </template>

      <template v-if="producto">
        <div v-if="modo === 'ajuste'" class="sentido" role="radiogroup" aria-label="Tipo de ajuste">
          <label class="check"><input v-model="f.sentido" type="radio" value="-" @change="f.motivo = 'error_conteo'"> Sacar (hay menos)</label>
          <label class="check"><input v-model="f.sentido" type="radio" value="+" @change="f.motivo = 'encontrado'"> Agregar (hay más)</label>
        </div>

        <div class="form-grid">
          <div v-if="modo !== 'carga' && !origen" class="field ancho">
            <label for="op-lote">Lote y ubicación</label>
            <select id="op-lote" v-model="f.lote_key" class="input" required>
              <option v-for="e in existencias" :key="`${e.lote_id}|${e.ubicacion_id}`" :value="`${e.lote_id}|${e.ubicacion_id}`">
                Lote {{ e.lote }} · {{ e.ubicacion }} · {{ e.cantidad }}</option>
              <option v-if="modo === 'ajuste' && f.sentido === '+'" value="nuevo">Otro lote o ubicación…</option>
            </select>
          </div>
          <template v-if="nuevoLote">
            <div v-if="producto.maneja_lote" class="field"><label for="op-lote-n">Número de lote</label>
              <input id="op-lote-n" v-model="f.lote" class="input" required maxlength="40"></div>
            <div v-if="producto.maneja_lote" class="field"><label for="op-vence">Vence</label>
              <input id="op-vence" v-model="f.vence_en" class="input" type="date" required></div>
            <div class="field"><label for="op-ubicacion">Ubicación</label>
              <select id="op-ubicacion" v-model="f.ubicacion_id" class="input" required>
                <option v-for="u in ubicaciones" :key="u.id" :value="u.id">{{ u.nombre }} · {{ u.codigo }}</option>
              </select></div>
          </template>
          <div v-if="modo === 'traslado'" class="field ancho"><label for="op-destino">Llevar a</label>
            <select id="op-destino" v-model="f.destino_id" class="input" required>
              <option v-for="u in destinos" :key="u.id" :value="u.id">{{ auth.usuario.sedes.length > 1 ? `${u.sede} · ` : '' }}{{ u.nombre }} · {{ u.codigo }}</option>
            </select></div>
          <div class="field"><label for="op-cajas">{{ producto.fraccionable ? 'Cajas cerradas' : 'Cajas' }}</label>
            <input id="op-cajas" v-model="f.cajas" class="input" type="number" min="0"></div>
          <div class="field"><label for="op-sueltas">Unidades sueltas ({{ producto.unidad_minima }})</label>
            <input id="op-sueltas" v-model="f.sueltas" class="input" type="number" min="0"></div>
          <div v-if="modo === 'carga' && auth.can('ver.costos')" class="field"><label for="op-costo">Costo por {{ producto.presentacion_compra?.nombre || 'unidad' }}</label>
            <input id="op-costo" v-model="f.costo" class="input" type="number" min="0"></div>
          <template v-if="modo === 'ajuste' || modo === 'merma'">
            <div class="field"><label for="op-motivo">Motivo</label>
              <select id="op-motivo" v-model="f.motivo" class="input">
                <option v-for="(nombre, codigo) in listaMotivos" :key="codigo" :value="codigo">{{ nombre }}</option>
              </select></div>
            <div class="field ancho"><label for="op-obs">Observación{{ observacionObligatoria ? ' (obligatoria)' : '' }}</label>
              <input id="op-obs" v-model="f.observacion" class="input" maxlength="300" :required="observacionObligatoria" :minlength="observacionObligatoria ? 5 : 0"></div>
          </template>
          <div v-if="modo === 'traslado'" class="field ancho"><label for="op-motivo-t">Motivo (opcional)</label>
            <input id="op-motivo-t" v-model="f.motivo_texto" class="input" maxlength="200"></div>
        </div>
        <p v-if="modo === 'traslado' && destinos.find((u) => u.id === f.destino_id)?.sede_id !== auth.usuario.sedes[0].id && f.destino_id" class="muted">
          Va a otra sede: queda en tránsito, sin poderse vender, hasta que allá lo reciban.</p>
        <p v-if="loteElegido && modo !== 'carga'" class="muted">Hay {{ loteElegido.cantidad }} en esa ubicación.</p>
      </template>

      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy || !producto" :aria-busy="busy">{{ modo === 'merma' ? 'Dar de baja' : modo === 'traslado' ? 'Trasladar' : 'Guardar' }}</button>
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

.contexto {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
}

.sentido {
  display: flex;
  gap: 18px;
}

.ancho {
  grid-column: 1 / -1;
}
</style>
