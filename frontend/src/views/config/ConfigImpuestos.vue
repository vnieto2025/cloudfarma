<script setup>
import { onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Configuración → Impuestos y precios: impuestos de la tabla configurable, listas de precios y cambio masivo (F1-03 §5)
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const opciones = ref(null)
const impuesto = ref(null)
const lista = ref(null)
const masivo = ref({ porcentaje: '', categoria_id: '', laboratorio_id: '', redondeo: 50 })
const vista = ref(null)

async function load() {
  opciones.value = await quiet(() => postData('/catalogo/opciones'))
}

function tarifa(i) {
  return i.porcentaje_bp != null ? `${(i.porcentaje_bp / 100).toLocaleString('es-CO')} %` : `${formatMoney(i.valor_fijo)} por unidad`
}

async function guardarImpuesto() {
  const i = impuesto.value
  const r = await attempt(() => postData('/catalogo/guardar_impuesto', {
    impuesto_id: i.id || null, nombre: i.nombre, tipo: i.tipo, activo: i.activo,
    porcentaje_bp: i.modo === 'porcentaje' ? Math.round(Number(String(i.porcentaje).replace(',', '.')) * 100) : null,
    valor_fijo: i.modo === 'fijo' ? Number(i.valor_fijo) : null,
  }), { success: 'Impuesto guardado.' })
  if (r) {
    impuesto.value = null
    await load()
  }
}

async function guardarLista() {
  const r = await attempt(() => postData('/catalogo/guardar_lista', { lista_id: lista.value.id || null, nombre: lista.value.nombre }), { success: 'Lista guardada.' })
  if (r) {
    lista.value = null
    await load()
  }
}

function cuerpoMasivo(vistaPrevia) {
  const m = masivo.value
  return { porcentaje: String(m.porcentaje), categoria_id: m.categoria_id || null, laboratorio_id: m.laboratorio_id || null,
           redondeo: Number(m.redondeo), vista_previa: vistaPrevia }
}

async function previsualizar() {
  vista.value = await attempt(() => postData('/catalogo/cambio_masivo', cuerpoMasivo(true)))
}

async function aplicarMasivo() {
  const r = await attempt(() => postData('/catalogo/cambio_masivo', cuerpoMasivo(false)), { success: (d) => `Se cambiaron ${d.total} precios.` })
  if (r) vista.value = null
}

onMounted(load)
</script>

<template>
  <div v-if="opciones" class="dos-tercios">
    <div class="columna">
      <section class="tarjeta tarjeta-tabla" aria-labelledby="t-impuestos">
        <div class="cabeza">
          <h2 id="t-impuestos">Impuestos</h2>
          <button v-if="auth.can('config.empresa')" class="btn btn-sm" type="button"
                  @click="impuesto = { nombre: '', tipo: 'iva', modo: 'porcentaje', porcentaje: '', valor_fijo: '', activo: true }">+ Nuevo impuesto</button>
        </div>
        <p class="nota">La clasificación tributaria de cada producto debe revisarla tu contador [por verificar].</p>
        <table class="tabla">
          <thead><tr><th>Impuesto</th><th>Tipo</th><th>Tarifa</th><th>Estado</th><th /></tr></thead>
          <tbody>
            <tr v-for="i in opciones.impuestos" :key="i.id">
              <td><strong>{{ i.nombre }}</strong></td>
              <td>{{ i.tipo.toUpperCase() }}</td>
              <td>{{ tarifa(i) }}</td>
              <td><span class="badge" :class="i.activo ? 'verde' : ''">{{ i.activo ? 'Activo' : 'Inactivo' }}</span></td>
              <td class="derecha"><button v-if="auth.can('config.empresa')" class="btn btn-secundario btn-sm" type="button"
                  @click="impuesto = { ...i, modo: i.porcentaje_bp != null ? 'porcentaje' : 'fijo', porcentaje: i.porcentaje_bp != null ? i.porcentaje_bp / 100 : '' }">Editar</button></td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-if="auth.permisos['catalogo.precios'] === 'directo'" class="tarjeta" aria-labelledby="t-masivo">
        <h2 id="t-masivo">Cambio masivo de precios</h2>
        <p class="muted">Sube o baja por porcentaje los precios de venta de una categoría o un laboratorio. Primero ves cómo quedan.</p>
        <form class="form-grid" @submit.prevent="previsualizar">
          <div class="field"><label for="m-pct">Porcentaje (negativo para bajar)</label>
            <input id="m-pct" v-model="masivo.porcentaje" class="input" inputmode="decimal" required placeholder="5"></div>
          <div class="field"><label for="m-cat">Categoría</label>
            <select id="m-cat" v-model="masivo.categoria_id" class="input"><option value="">Todas</option>
              <option v-for="c in opciones.categorias" :key="c.id" :value="c.id">{{ c.nombre }}</option></select></div>
          <div class="field"><label for="m-lab">Laboratorio</label>
            <select id="m-lab" v-model="masivo.laboratorio_id" class="input"><option value="">Todos</option>
              <option v-for="l in opciones.laboratorios" :key="l.id" :value="l.id">{{ l.nombre }}</option></select></div>
          <div class="field"><label for="m-red">Redondear a</label>
            <select id="m-red" v-model="masivo.redondeo" class="input">
              <option v-for="r in [1, 50, 100, 500, 1000]" :key="r" :value="r">{{ r === 1 ? 'Sin redondeo' : formatMoney(r) }}</option></select></div>
          <div class="form-actions"><button class="btn btn-secundario" type="submit" :disabled="busy">Ver cómo quedan</button></div>
        </form>
      </section>
    </div>

    <aside class="tarjeta" aria-labelledby="t-listas">
      <h2 id="t-listas">Listas de precios</h2>
      <p class="muted">La de por defecto es la del precio de cada presentación; las demás (convenios, mayoristas) se llenan en cada producto.</p>
      <ul class="lista-datos">
        <li v-for="l in opciones.listas" :key="l.id"><span>{{ l.nombre }}</span>
          <span><span v-if="l.defecto" class="badge verde">Por defecto</span>
            <button v-if="auth.permisos['catalogo.precios'] === 'directo'" class="enlace" type="button" @click="lista = { ...l }">Renombrar</button></span></li>
      </ul>
      <div v-if="auth.permisos['catalogo.precios'] === 'directo'" class="form-actions">
        <button class="btn btn-secundario" type="button" @click="lista = { nombre: '' }">+ Nueva lista</button>
      </div>
    </aside>

    <AppModal :open="!!impuesto" :title="impuesto?.id ? `Editar ${impuesto.nombre}` : 'Nuevo impuesto'" width="30rem" @close="impuesto = null">
      <form v-if="impuesto" @submit.prevent="guardarImpuesto">
        <div class="form-grid">
          <div class="field"><label for="i-nombre">Nombre</label><input id="i-nombre" v-model="impuesto.nombre" class="input" required maxlength="40"></div>
          <div class="field"><label for="i-tipo">Tipo</label>
            <select id="i-tipo" v-model="impuesto.tipo" class="input"><option v-for="t in opciones.tipos_impuesto" :key="t" :value="t">{{ t.toUpperCase() }}</option></select></div>
          <div class="field"><label for="i-modo">Se cobra</label>
            <select id="i-modo" v-model="impuesto.modo" class="input"><option value="porcentaje">Porcentaje del precio</option><option value="fijo">Valor fijo por unidad</option></select></div>
          <div v-if="impuesto.modo === 'porcentaje'" class="field"><label for="i-pct">Porcentaje</label>
            <input id="i-pct" v-model="impuesto.porcentaje" class="input" inputmode="decimal" required></div>
          <div v-else class="field"><label for="i-fijo">Valor por unidad</label><input id="i-fijo" v-model="impuesto.valor_fijo" class="input" type="number" min="0" required></div>
        </div>
        <label class="check espacio"><input v-model="impuesto.activo" type="checkbox"> Activo</label>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="impuesto = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!lista" :title="lista?.id ? 'Renombrar lista' : 'Nueva lista de precios'" width="26rem" @close="lista = null">
      <form v-if="lista" @submit.prevent="guardarLista">
        <div class="field"><label for="l-nombre">Nombre</label><input id="l-nombre" v-model="lista.nombre" class="input" required maxlength="60" placeholder="Convenio EPS"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="lista = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!vista" title="Así quedarían los precios" width="40rem" @close="vista = null">
      <template v-if="vista">
        <p><strong>{{ vista.total }}</strong> precios cambiarían{{ vista.total > vista.cambios.length ? ` (se muestran ${vista.cambios.length})` : '' }}.</p>
        <div class="tabla-envoltura alto">
          <table class="tabla">
            <thead><tr><th>Producto</th><th>Presentación</th><th class="derecha">Antes</th><th class="derecha">Después</th></tr></thead>
            <tbody><tr v-for="(c, i) in vista.cambios" :key="i"><td>{{ c.producto }}</td><td>{{ c.presentacion }}</td>
              <td class="derecha">{{ formatMoney(c.antes) }}</td><td class="derecha"><strong>{{ formatMoney(c.despues) }}</strong></td></tr></tbody>
          </table>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="vista = null">Cancelar</button>
          <button class="btn" type="button" :disabled="busy || !vista.total" @click="aplicarMasivo">Aplicar {{ vista.total }} cambios</button>
        </div>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.columna {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.nota {
  margin: 0;
  padding: 0 18px 10px;
  color: var(--texto-apagado);
  font-size: 13px;
}

.derecha {
  text-align: right;
}

.espacio {
  margin-top: 12px;
}

.alto {
  max-height: 22rem;
  overflow-y: auto;
}
</style>
