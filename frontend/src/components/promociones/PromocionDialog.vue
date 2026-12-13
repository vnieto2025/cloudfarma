<script setup>
import { computed, ref, watch } from 'vue'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Crear o editar una promoción (12-promociones, F3-01 tarea 6.7). Las plantillas solo precargan el formulario. Antes de guardar se
// revisa el piso de precio (RN-PRM-02): si algún producto queda bajo el costo o el margen mínimo, se muestra y se pide supervisor.
const props = defineProps({
  open: { type: Boolean, default: false },
  opciones: { type: Object, default: null }, // /promocion/contexto
  promocion: { type: Object, default: null }, // para editar
  plantilla: { type: String, default: null }, // liquidar | laboratorio | temporada | franja
})
const emit = defineEmits(['close', 'guardada'])
const { busy, attempt } = useAction()

const DIAS = [[1, 'Lun'], [2, 'Mar'], [3, 'Mié'], [4, 'Jue'], [5, 'Vie'], [6, 'Sáb'], [7, 'Dom']]
const form = ref(null)
const piso = ref(null) // resultado de /promocion/revisar
const productoPrecio = ref('')
let clave = nuevaClave()

const hoy = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })
const nombrePor = computed(() => {
  const o = props.opciones
  const m = new Map()
  for (const x of [...(o?.laboratorios || []), ...(o?.categorias || []), ...(o?.productos || [])]) m.set(x.id, x.nombre)
  return m
})
const productoElegido = computed(() => props.opciones?.productos.find((p) => p.id === productoPrecio.value) || null)
const presentacionPrecio = computed(() => productoElegido.value?.presentaciones.find((x) => x.id === form.value?.presentacion_id) || null)

function nuevo(plantilla) {
  const base = {
    promocion_id: null, nombre: '', tipo: 'descuento', porcentaje: '10', precio: '', presentacion_id: '',
    escalones: (props.opciones?.escalones || []).map((e) => ({ ...e })), alcance: { productos: [], laboratorios: [], categorias: [], poblaciones: [] },
    sedes: [], desde: hoy(), hasta: '', dias: [], hora_desde: '', hora_hasta: '', acumulable: false, prioridad: 0, incluye_controlados: false,
  }
  const p = props.opciones?.plantillas.find((x) => x.clave === plantilla)
  if (p) {
    base.tipo = p.tipo
    base.nombre = p.clave === 'liquidar' ? 'Liquidación por vencimiento' : ''
    if (p.clave === 'liquidar') base.desde = ''
    if (p.clave === 'franja') base.dias = [3]
  }
  return base
}

function desde(p) {
  return {
    promocion_id: p.id, nombre: p.nombre, tipo: p.tipo, porcentaje: p.porcentaje ? String(p.porcentaje) : '', precio: p.precio != null ? String(p.precio) : '',
    presentacion_id: p.presentacion_id || '', escalones: (p.escalones || []).map((e) => ({ ...e })),
    alcance: { productos: [...p.productos], laboratorios: [...p.laboratorios], categorias: [...p.categorias], poblaciones: [...p.poblaciones] },
    sedes: [...p.sedes], desde: p.desde || '', hasta: p.hasta || '', dias: [...p.dias], hora_desde: p.hora_desde || '', hora_hasta: p.hora_hasta || '',
    acumulable: p.acumulable, prioridad: p.prioridad, incluye_controlados: p.incluye_controlados,
  }
}

watch(() => props.open, (abierto) => {
  if (!abierto) return
  piso.value = null
  clave = nuevaClave()
  form.value = props.promocion ? desde(props.promocion) : nuevo(props.plantilla)
  productoPrecio.value = form.value.presentacion_id
    ? props.opciones?.productos.find((p) => p.presentaciones.some((x) => x.id === form.value.presentacion_id))?.id || '' : ''
}, { immediate: true })

const titulo = computed(() => {
  if (props.promocion) return `Editar · ${props.promocion.nombre}`
  return props.opciones?.plantillas.find((x) => x.clave === props.plantilla)?.nombre || 'Nueva promoción'
})

function alternar(lista, valor) {
  const i = lista.indexOf(valor)
  if (i >= 0) lista.splice(i, 1)
  else lista.push(valor)
}

function agregar(campo, evento) {
  const valor = evento.target.value
  if (valor && !form.value.alcance[campo].includes(valor)) form.value.alcance[campo].push(valor)
  evento.target.value = ''
}

const error = computed(() => {
  const f = form.value
  if (!f) return ''
  if (f.nombre.trim().length < 3) return 'Escribe el nombre.'
  if (f.tipo === 'descuento' && !(Number(f.porcentaje) >= 1 && Number(f.porcentaje) <= 100)) return 'El descuento va de 1 % a 100 %.'
  if (f.tipo === 'precio') {
    if (!f.presentacion_id) return 'Elige el producto y la presentación.'
    if (f.precio === '' || Number(f.precio) < 0) return 'Escribe el precio especial.'
    if (presentacionPrecio.value?.precio != null && Number(f.precio) >= presentacionPrecio.value.precio) return 'El precio especial debe ser menor que el normal.'
  }
  if (f.tipo === 'liquidacion') {
    if (!f.escalones.length) return 'Agrega al menos un escalón.'
    if (f.escalones.some((e) => !(Number(e.dias) >= 1 && Number(e.porcentaje) >= 1 && Number(e.porcentaje) <= 100))) return 'Revisa los escalones.'
  }
  if (f.desde && f.hasta && f.hasta < f.desde) return 'La fecha final es anterior a la inicial.'
  if (f.hora_desde && f.hora_hasta && f.hora_hasta <= f.hora_desde) return 'La hora final debe ser después de la inicial.'
  return ''
})

function cuerpo() {
  const f = form.value
  return {
    ...(f.promocion_id ? { promocion_id: f.promocion_id } : {}), nombre: f.nombre.trim(), tipo: f.tipo,
    ...(f.tipo === 'descuento' ? { porcentaje: Number(f.porcentaje) } : {}),
    ...(f.tipo === 'precio' ? { precio: Number(f.precio), presentacion_id: f.presentacion_id } : {}),
    ...(f.tipo === 'liquidacion' ? { escalones: f.escalones.map((e) => ({ dias: Number(e.dias), porcentaje: Number(e.porcentaje) })) } : {}),
    alcance: f.tipo === 'precio' ? {} : f.alcance, sedes: f.sedes, desde: f.desde || null, hasta: f.hasta || null, dias: f.dias,
    hora_desde: f.hora_desde || null, hora_hasta: f.hora_hasta || null, acumulable: f.acumulable, prioridad: Number(f.prioridad) || 0,
    incluye_controlados: f.incluye_controlados,
  }
}

async function guardar() {
  if (!piso.value) {
    // Primero la revisión del piso de precio: si nada queda bajo el costo, se guarda de una vez
    const r = await attempt(() => postData('/promocion/revisar', cuerpo()))
    if (!r) return
    if (r.total) {
      piso.value = r
      return
    }
  }
  const hecho = await attempt(() => postData('/promocion/guardar', cuerpo(), { headers: { 'Idempotency-Key': clave }, entidad: 'promocion',
    entidadId: form.value.promocion_id || null }), { success: props.promocion ? 'Promoción guardada.' : 'Promoción creada: la caja la aplica desde ya.' })
  if (!hecho) return
  emit('guardada', hecho)
  emit('close')
}

watch(() => form.value && JSON.stringify(cuerpo()), () => { piso.value = null })
</script>

<template>
  <AppModal :open="open" :title="titulo" width="40rem" @close="emit('close')">
    <form v-if="form" class="form-dialogo promo-form" @submit.prevent="guardar">
      <div class="field">
        <label for="pr-nombre">Nombre</label>
        <input id="pr-nombre" v-model="form.nombre" class="input" maxlength="80" placeholder="Ej. Semana del laboratorio">
      </div>

      <div v-if="!promocion && !plantilla" class="chips" role="radiogroup" aria-label="Tipo de promoción">
        <button v-for="(nombre, clave) in opciones.tipos" :key="clave" type="button" role="radio" class="chip" :class="{ activo: form.tipo === clave }"
                :aria-checked="form.tipo === clave" @click="form.tipo = clave">{{ nombre }}</button>
      </div>

      <div v-if="form.tipo === 'descuento'" class="field corto">
        <label for="pr-porcentaje">Descuento (%)</label>
        <input id="pr-porcentaje" v-model="form.porcentaje" class="input" type="number" min="1" max="100" inputmode="numeric">
      </div>

      <template v-if="form.tipo === 'precio'">
        <div class="fila-campos">
          <div class="field">
            <label for="pr-producto">Producto</label>
            <select id="pr-producto" v-model="productoPrecio" class="input" @change="form.presentacion_id = ''">
              <option value="">Elige…</option>
              <option v-for="p in opciones.productos" :key="p.id" :value="p.id">{{ p.nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="pr-presentacion">Presentación</label>
            <select id="pr-presentacion" v-model="form.presentacion_id" class="input" :disabled="!productoElegido">
              <option value="">Elige…</option>
              <option v-for="x in productoElegido?.presentaciones || []" :key="x.id" :value="x.id">{{ x.nombre }} · {{ formatMoney(x.precio) }}</option>
            </select>
          </div>
          <div class="field corto">
            <label for="pr-precio">Precio especial</label>
            <input id="pr-precio" v-model="form.precio" class="input" type="number" min="0" inputmode="numeric">
          </div>
        </div>
      </template>

      <fieldset v-if="form.tipo === 'liquidacion'" class="grupo">
        <legend>Escalones (RN-PRM-05)</legend>
        <p class="muted nota">Solo el lote que cumple recibe el descuento, no todo el producto. Menos días, más descuento.</p>
        <div v-for="(e, i) in form.escalones" :key="i" class="escalon">
          <span>Faltan</span>
          <input v-model="e.dias" class="input mini" type="number" min="1" max="365" :aria-label="`Días del escalón ${i + 1}`">
          <span>días o menos →</span>
          <input v-model="e.porcentaje" class="input mini" type="number" min="1" max="100" :aria-label="`Descuento del escalón ${i + 1}`">
          <span>%</span>
          <button type="button" class="enlace" :aria-label="`Quitar escalón ${i + 1}`" @click="form.escalones.splice(i, 1)">Quitar</button>
        </div>
        <button v-if="form.escalones.length < 5" type="button" class="enlace" @click="form.escalones.push({ dias: '', porcentaje: '' })">+ Escalón</button>
      </fieldset>

      <fieldset v-if="form.tipo !== 'precio'" class="grupo">
        <legend>¿A qué aplica?</legend>
        <p class="muted nota">Vacío = todos los productos. Si eliges varias cosas, deben cumplirse todas.</p>
        <div class="fila-campos">
          <div class="field">
            <label for="pr-lab">Laboratorios</label>
            <select id="pr-lab" class="input" @change="agregar('laboratorios', $event)">
              <option value="">Agregar…</option>
              <option v-for="x in opciones.laboratorios" :key="x.id" :value="x.id">{{ x.nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="pr-cat">Categorías</label>
            <select id="pr-cat" class="input" @change="agregar('categorias', $event)">
              <option value="">Agregar…</option>
              <option v-for="x in opciones.categorias" :key="x.id" :value="x.id">{{ x.nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="pr-prod">Productos</label>
            <select id="pr-prod" class="input" @change="agregar('productos', $event)">
              <option value="">Agregar…</option>
              <option v-for="x in opciones.productos" :key="x.id" :value="x.id">{{ x.nombre }}</option>
            </select>
          </div>
        </div>
        <ul v-if="form.alcance.laboratorios.length + form.alcance.categorias.length + form.alcance.productos.length" class="elegidos">
          <template v-for="campo in ['laboratorios', 'categorias', 'productos']" :key="campo">
            <li v-for="(id, i) in form.alcance[campo]" :key="id" class="badge neutro">
              {{ nombrePor.get(id) || '—' }}
              <button type="button" class="quitar-chip" :aria-label="`Quitar ${nombrePor.get(id)}`" @click="form.alcance[campo].splice(i, 1)">×</button>
            </li>
          </template>
        </ul>
        <div class="chips" role="group" aria-label="Población">
          <button v-for="x in opciones.poblaciones" :key="x.id" type="button" class="chip" :class="{ activo: form.alcance.poblaciones.includes(x.id) }"
                  :aria-pressed="form.alcance.poblaciones.includes(x.id)" @click="alternar(form.alcance.poblaciones, x.id)">{{ x.nombre }}</button>
        </div>
        <label class="check"><input v-model="form.incluye_controlados" type="checkbox"> Incluir controlados</label>
        <p v-if="form.incluye_controlados" class="aviso-texto">Los controlados normalmente no llevan promociones (RN-PRM-03).</p>
      </fieldset>

      <fieldset class="grupo">
        <legend>¿Cuándo?</legend>
        <div class="fila-campos">
          <div class="field">
            <label for="pr-desde">Desde</label>
            <input id="pr-desde" v-model="form.desde" class="input" type="date">
          </div>
          <div class="field">
            <label for="pr-hasta">Hasta</label>
            <input id="pr-hasta" v-model="form.hasta" class="input" type="date">
          </div>
          <div class="field">
            <label for="pr-hora-desde">Hora inicial</label>
            <input id="pr-hora-desde" v-model="form.hora_desde" class="input" type="time">
          </div>
          <div class="field">
            <label for="pr-hora-hasta">Hora final</label>
            <input id="pr-hora-hasta" v-model="form.hora_hasta" class="input" type="time">
          </div>
        </div>
        <div class="chips" role="group" aria-label="Días de la semana">
          <button v-for="[d, nombre] in DIAS" :key="d" type="button" class="chip" :class="{ activo: form.dias.includes(d) }" :aria-pressed="form.dias.includes(d)"
                  @click="alternar(form.dias, d)">{{ nombre }}</button>
        </div>
        <p class="muted nota">Sin días marcados aplica toda la semana; sin fechas, hasta que la termines.</p>
        <div v-if="opciones.sedes.length > 1" class="chips" role="group" aria-label="Sedes">
          <button v-for="s in opciones.sedes" :key="s.id" type="button" class="chip" :class="{ activo: form.sedes.includes(s.id) }"
                  :aria-pressed="form.sedes.includes(s.id)" @click="alternar(form.sedes, s.id)">{{ s.nombre }}</button>
        </div>
      </fieldset>

      <label class="check"><input v-model="form.acumulable" type="checkbox"> Acumulable con otras promociones</label>
      <p class="muted nota">Si no es acumulable, la caja aplica la mejor para el cliente entre las que cumplen (RN-PRM-01).</p>

      <div v-if="piso" class="piso" role="alert">
        <strong>{{ piso.total }} presentaci{{ piso.total === 1 ? 'ón queda' : 'ones quedan' }} por debajo del costo{{ piso.margen_minimo ? ` + ${piso.margen_minimo} % de margen` : '' }}.</strong>
        <ul>
          <li v-for="b in piso.productos" :key="`${b.producto}-${b.presentacion}`">
            {{ b.producto }} · {{ b.presentacion }}: {{ formatMoney(b.con_promocion) }} (costo {{ formatMoney(b.costo) }})
          </li>
        </ul>
        <p class="nota">Para guardarla así hace falta la autorización de un supervisor (RN-PRM-02).</p>
      </div>
      <p v-if="error" class="error-form">{{ error }}</p>

      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="emit('close')">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy || Boolean(error)">{{ piso ? 'Guardar con autorización' : promocion ? 'Guardar' : 'Crear promoción' }}</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.promo-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grupo {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 10px 12px 12px;
  border: 1px solid var(--borde);
  border-radius: 8px;
}

.grupo legend {
  padding: 0 4px;
  font-weight: 600;
}

.fila-campos {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr));
  gap: 10px;
}

.corto {
  max-width: 12rem;
}

.nota {
  margin: 0;
  font-size: 13px;
}

.escalon {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.mini {
  width: 5rem;
}

.elegidos {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.quitar-chip {
  margin-left: 4px;
  padding: 0 2px;
  border: 0;
  background: none;
  color: inherit;
  cursor: pointer;
}

.aviso-texto {
  margin: 0;
  color: var(--aviso-texto);
  font-size: 13px;
}

.piso {
  padding: 10px 12px;
  border: 1px solid var(--aviso-borde);
  border-radius: 8px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.piso ul {
  margin: 6px 0;
  padding-left: 18px;
}
</style>
