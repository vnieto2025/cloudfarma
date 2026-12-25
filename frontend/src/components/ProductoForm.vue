<script setup>
import { computed, ref, onMounted } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Crear o editar un producto (F1-03 §2). Primero el código de barras: si está en el catálogo maestro se precargan
// sus datos y solo falta el precio (RN-PRO-02). Guardar nunca crea existencias (RN-PRO-01).
const props = defineProps({
  ficha: { type: Object, default: null }, // producto a editar; null = nuevo
  opciones: { type: Object, required: true },
  codigoInicial: { type: String, default: '' }, // código leído en la caja que no estaba en el catálogo
})
const emit = defineEmits(['cerrar', 'guardado', 'abrir'])
const auth = useAuthStore()
const { busy, attempt } = useAction()

const puedePrecio = computed(() => auth.permisos['catalogo.precios'] === 'directo')
const paso = ref(props.ficha ? 'formulario' : 'codigo')
const codigo = ref('')
const encontrado = ref(null)
const nuevaCategoria = ref(null)

function vacio() {
  return {
    nombre: '', tipo: 'producto', categoria_id: '', laboratorio_nombre: '', marca: '', forma_farmaceutica: '', via: '', liberacion: '',
    tipo_venta: 'libre', poblacion_objetivo: '', refrigerado: false, uso_cronico: false, temp_min: '', temp_max: '', maneja_lote: true, fraccionable: false,
    unidad_minima: 'unidad', minimo: '', maximo: '', impuesto_id: '', precio_incluye_impuesto: true, registro_invima: '',
    registro_invima_vence: '', info_cliente: '', libro_grupo: '', producto_maestro_id: null, principios: [], rapido: false, cum: '',
    presentaciones: [{ nombre: 'Unidad', factor: 1, es_venta: true, es_compra: false, precio: '', precio_maximo: '', codigosTexto: '', cerrada: false,
                       cum_reporte: false, generar_interno: false }],
  }
}

function desdeFicha(f) {
  const compra = f.presentacion_compra?.factor || 1
  return {
    ...vacio(), ...f, laboratorio_nombre: f.laboratorio || '', categoria_id: f.categoria_id || '', impuesto_id: f.impuesto_id || '',
    liberacion: f.liberacion || '', poblacion_objetivo: f.poblacion_objetivo || '', forma_farmaceutica: f.forma_farmaceutica || '',
    temp_min: f.temp_min ?? '', temp_max: f.temp_max ?? '', registro_invima_vence: f.registro_invima_vence || '', libro_grupo: f.libro_grupo || '',
    minimo: f.minimo_u != null ? f.minimo_u / compra : '', maximo: f.maximo_u != null ? f.maximo_u / compra : '',
    principios: f.principios.map((p) => ({ ...p, valor: String(Number(p.valor)) })),
    cum: f.cum || '',
    presentaciones: f.presentaciones.map((p) => ({ ...p, precio: p.precio ?? '', precio_maximo: p.precio_maximo ?? '', codigosTexto: p.codigos.map((c) => c.codigo).join(', '),
                                                   generar_interno: false })),
  }
}

const form = ref(props.ficha ? desdeFicha(props.ficha) : vacio())
const grupo = computed(() => props.opciones.categorias.find((c) => c.id === form.value.categoria_id)?.grupo)
const medicamento = computed(() => form.value.tipo === 'producto' && (['etico', 'popular'].includes(grupo.value) || form.value.tipo_venta !== 'libre'))

async function buscarCodigo() {
  const texto = codigo.value.trim()
  if (!texto) {
    paso.value = 'formulario'
    return
  }
  const r = await attempt(() => postData('/producto/resolver_codigo', { codigo: texto }))
  if (!r) return
  encontrado.value = r
  if (r.origen === 'propio') return
  const f = vacio()
  f.presentaciones[0].codigosTexto = r.codigo
  if (r.origen === 'maestro') {
    const m = r.maestro
    Object.assign(f, {
      nombre: m.nombre, forma_farmaceutica: m.forma_farmaceutica || '', laboratorio_nombre: m.laboratorio || '', via: m.via || '',
      liberacion: m.liberacion || '', tipo_venta: m.tipo_venta || 'libre', registro_invima: m.registro_invima || '', cum: m.cum || '',
      producto_maestro_id: m.id, principios: (m.principios || []).map((p) => ({ nombre: p.nombre, valor: String(p.valor), unidad: p.unidad })),
    })
  }
  form.value = f
  paso.value = 'formulario'
}

onMounted(() => {
  if (!props.ficha && props.codigoInicial) {
    codigo.value = props.codigoInicial
    buscarCodigo()
  }
})

function agregarPresentacion() {
  const mayor = Math.max(...form.value.presentaciones.map((p) => Number(p.factor) || 1))
  form.value.presentaciones.push({ nombre: '', factor: mayor * 10, es_venta: true, es_compra: false, precio: '', precio_maximo: '', codigosTexto: '',
                                   cerrada: false, cum_reporte: false, generar_interno: false })
}

function marcarCerrada(indice) {
  form.value.presentaciones.forEach((p, i) => { p.cerrada = i === indice })
}

// SISMED (F4-01 tarea 4.1): la presentación comercial a la que corresponde el CUM
function marcarReporte(indice) {
  form.value.presentaciones.forEach((p, i) => { p.cum_reporte = i === indice })
}

// RG-11: el sistema sugiere (no impone) el precio de una presentación a partir de otra que ya tenga precio
function sugerido(presentacion) {
  const base = form.value.presentaciones.find((p) => p !== presentacion && Number(p.precio) > 0 && Number(p.factor) > 0)
  if (!base || !Number(presentacion.factor)) return null
  return Math.round((Number(base.precio) / Number(base.factor)) * Number(presentacion.factor) / 50) * 50
}

async function crearCategoria() {
  const r = await attempt(() => postData('/catalogo/guardar_categoria', { nombre: nuevaCategoria.value.nombre, grupo: nuevaCategoria.value.grupo }))
  if (!r) return
  props.opciones.categorias.push(r)
  form.value.categoria_id = r.id
  nuevaCategoria.value = null
}

async function guardar() {
  const f = form.value
  const cuerpo = {
    ...(f.id ? { producto_id: f.id } : {}),
    nombre: f.nombre, tipo: f.tipo, categoria_id: f.categoria_id || null, laboratorio_nombre: f.laboratorio_nombre || null,
    marca: f.marca || null, forma_farmaceutica: f.forma_farmaceutica || null, via: f.via || null, liberacion: f.liberacion || null,
    tipo_venta: f.tipo_venta, poblacion_objetivo: f.poblacion_objetivo || null, refrigerado: f.refrigerado, uso_cronico: f.uso_cronico,
    temp_min: f.refrigerado ? f.temp_min : null, temp_max: f.refrigerado ? f.temp_max : null, maneja_lote: f.maneja_lote,
    fraccionable: f.fraccionable, unidad_minima: f.unidad_minima || 'unidad', minimo: f.minimo === '' ? null : Number(f.minimo),
    maximo: f.maximo === '' ? null : Number(f.maximo), impuesto_id: f.impuesto_id || null, precio_incluye_impuesto: f.precio_incluye_impuesto,
    registro_invima: f.registro_invima || null, registro_invima_vence: f.registro_invima_vence || null, info_cliente: f.info_cliente || null,
    libro_grupo: f.libro_grupo || null, producto_maestro_id: f.producto_maestro_id || null, rapido: f.rapido === true, cum: f.cum || null,
    principios: f.principios.filter((p) => p.nombre).map((p) => ({ nombre: p.nombre, valor: String(p.valor).replace(',', '.'), unidad: p.unidad })),
    presentaciones: f.presentaciones.map((p) => ({
      ...(p.id ? { id: p.id } : {}), nombre: p.nombre, factor: Number(p.factor), es_venta: p.es_venta, es_compra: p.es_compra,
      precio: p.precio === '' || p.precio == null ? null : Number(p.precio), cerrada: p.cerrada, generar_interno: p.generar_interno,
      precio_maximo: p.precio_maximo === '' || p.precio_maximo == null ? null : Number(p.precio_maximo), cum_reporte: p.cum_reporte === true,
      codigos: String(p.codigosTexto || '').split(/[,\s]+/).filter(Boolean).map((codigo, i) => ({ codigo, principal: i === 0 })),
    })),
  }
  const r = await attempt(() => postData('/producto/save', cuerpo), { success: f.id ? 'Producto actualizado.' : 'Producto creado.' })
  if (r) emit('guardado', r)
}
</script>

<template>
  <AppModal :open="true" :title="ficha ? `Editar ${ficha.nombre}` : 'Nuevo producto'" width="58rem" @close="emit('cerrar')">
    <form v-if="paso === 'codigo'" class="codigo" @submit.prevent="buscarCodigo">
      <p class="muted">Escanea el código de barras del empaque o escríbelo. Si está en el catálogo maestro, sus datos se llenan solos.</p>
      <div class="field">
        <label for="pf-codigo">Código de barras</label>
        <input id="pf-codigo" v-model="codigo" class="input grande" autocomplete="off" autofocus placeholder="7702…">
      </div>
      <div v-if="encontrado?.origen === 'propio'" class="aviso" role="alert">
        <span>Ese código ya es de <strong>{{ encontrado.producto }}</strong> · {{ encontrado.presentacion.nombre }}.</span>
        <button class="btn btn-sm" type="button" @click="emit('abrir', encontrado.producto_id)">Ver producto</button>
      </div>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="paso = 'formulario'">No tiene código</button>
        <button class="btn" type="submit" :disabled="busy">Continuar</button>
      </div>
    </form>

    <form v-else class="formulario" @submit.prevent="guardar">
      <p v-if="form.producto_maestro_id" class="aviso-info">
        Datos tomados del catálogo maestro{{ encontrado?.maestro && !encontrado.maestro.verificado ? ' (sin verificar: revísalos)' : '' }}. Revisa y pon el precio.
      </p>

      <fieldset>
        <legend>Identificación</legend>
        <div class="form-grid">
          <div class="field ancho"><label for="pf-nombre">Nombre</label>
            <input id="pf-nombre" v-model="form.nombre" class="input" required minlength="3" maxlength="120" placeholder="Ibuprofeno 400 mg tableta"></div>
          <div class="field"><label for="pf-tipo">Tipo</label>
            <select id="pf-tipo" v-model="form.tipo" class="input">
              <option value="producto">Producto</option><option value="servicio">Servicio (sin inventario)</option>
            </select></div>
          <div class="field">
            <label for="pf-categoria">Categoría</label>
            <div class="con-boton">
              <select id="pf-categoria" v-model="form.categoria_id" class="input">
                <option value="">Sin categoría</option>
                <option v-for="c in opciones.categorias" :key="c.id" :value="c.id">{{ c.nombre }}</option>
              </select>
              <button class="btn btn-secundario btn-sm" type="button" aria-label="Nueva categoría" @click="nuevaCategoria = { nombre: '', grupo: 'otro' }">+</button>
            </div>
          </div>
          <div class="field"><label for="pf-lab">Laboratorio</label>
            <input id="pf-lab" v-model="form.laboratorio_nombre" class="input" list="pf-labs" maxlength="80" placeholder="Escribe o elige">
            <datalist id="pf-labs"><option v-for="l in opciones.laboratorios" :key="l.id" :value="l.nombre" /></datalist></div>
          <div class="field"><label for="pf-marca">Marca</label><input id="pf-marca" v-model="form.marca" class="input" maxlength="60"></div>
        </div>
        <div v-if="nuevaCategoria" class="inline">
          <input v-model="nuevaCategoria.nombre" class="input" aria-label="Nombre de la categoría nueva" placeholder="Nombre de la categoría">
          <select v-model="nuevaCategoria.grupo" class="input" aria-label="Grupo de la categoría nueva">
            <option v-for="g in opciones.grupos" :key="g" :value="g">{{ g.replace('_', ' ') }}</option>
          </select>
          <button class="btn btn-sm" type="button" :disabled="busy" @click="crearCategoria">Crear</button>
          <button class="btn btn-secundario btn-sm" type="button" @click="nuevaCategoria = null">Cancelar</button>
        </div>
      </fieldset>

      <fieldset v-if="form.tipo === 'producto'">
        <legend>Farmacéutico {{ medicamento ? '(medicamento: principio activo, forma e INVIMA obligatorios)' : '' }}</legend>
        <div v-for="(p, i) in form.principios" :key="i" class="principio">
          <input v-model="p.nombre" class="input" :aria-label="`Principio activo ${i + 1}`" placeholder="Principio activo" required>
          <input v-model="p.valor" class="input corto" :aria-label="`Concentración ${i + 1}`" inputmode="decimal" placeholder="400" required>
          <select v-model="p.unidad" class="input corto" :aria-label="`Unidad ${i + 1}`">
            <option v-for="u in opciones.unidades" :key="u" :value="u">{{ u }}</option>
          </select>
          <button class="btn btn-secundario btn-sm" type="button" :aria-label="`Quitar principio ${i + 1}`" @click="form.principios.splice(i, 1)">Quitar</button>
        </div>
        <button class="enlace" type="button" @click="form.principios.push({ nombre: '', valor: '', unidad: 'mg' })">+ Agregar principio activo</button>
        <div class="form-grid separado">
          <div class="field"><label for="pf-forma">Forma farmacéutica</label>
            <select id="pf-forma" v-model="form.forma_farmaceutica" class="input" :required="medicamento">
              <option value="">—</option><option v-for="f in opciones.formas" :key="f" :value="f">{{ f }}</option>
            </select></div>
          <div class="field"><label for="pf-liberacion">Liberación</label>
            <select id="pf-liberacion" v-model="form.liberacion" class="input">
              <option value="">Inmediata</option><option value="prolongada">Prolongada</option><option value="retardada">Retardada</option>
            </select></div>
          <div class="field"><label for="pf-venta">Tipo de venta</label>
            <select id="pf-venta" v-model="form.tipo_venta" class="input">
              <option value="libre">Venta libre</option><option value="formula">Con fórmula</option><option value="controlado">Controlado</option>
            </select></div>
          <div class="field"><label for="pf-invima">Registro INVIMA</label>
            <input id="pf-invima" v-model="form.registro_invima" class="input" maxlength="40" :required="medicamento"></div>
          <div class="field"><label for="pf-invima-vence">Vence el registro</label>
            <input id="pf-invima-vence" v-model="form.registro_invima_vence" class="input" type="date"></div>
          <div class="field"><label for="pf-cum">Código CUM</label>
            <input id="pf-cum" v-model="form.cum" class="input" maxlength="20" placeholder="Expediente-consecutivo, ej. 19900427-1"></div>
          <div class="field"><label for="pf-libro">Libro de movimientos</label>
            <input id="pf-libro" v-model="form.libro_grupo" class="input" maxlength="40" list="pf-libros"
                   :placeholder="form.tipo_venta === 'controlado' ? 'Controlados (automático)' : 'Ninguno · por ejemplo, Antibióticos'">
            <datalist id="pf-libros"><option v-for="l in opciones.libros || []" :key="l" :value="l" /></datalist></div>
          <div class="field"><label for="pf-poblacion">Población</label>
            <select id="pf-poblacion" v-model="form.poblacion_objetivo" class="input">
              <option value="">General</option><option value="pediatrico">Pediátrico</option><option value="adulto">Adulto</option><option value="geriatrico">Geriátrico</option>
            </select></div>
        </div>
      </fieldset>

      <fieldset v-if="form.tipo === 'producto'">
        <legend>Inventario y conservación</legend>
        <div class="checks">
          <label class="check"><input v-model="form.fraccionable" type="checkbox"> Se vende fraccionado (cajas abiertas)</label>
          <label class="check"><input v-model="form.maneja_lote" type="checkbox"> Maneja lote y vencimiento</label>
          <label class="check"><input v-model="form.refrigerado" type="checkbox"> Refrigerado</label>
          <label class="check" title="La caja avisa si el lote en liquidación vence antes de lo que dura un tratamiento (RN-PRM-06)">
            <input v-model="form.uso_cronico" type="checkbox"> Uso crónico</label>
        </div>
        <div class="form-grid separado">
          <div class="field"><label for="pf-unidad">Unidad mínima</label>
            <input id="pf-unidad" v-model="form.unidad_minima" class="input" maxlength="20" placeholder="tableta, cápsula, sobre…"></div>
          <div class="field"><label for="pf-min">Mínimo (en presentación de compra)</label>
            <input id="pf-min" v-model="form.minimo" class="input" type="number" min="0"></div>
          <div class="field"><label for="pf-max">Máximo (en presentación de compra)</label>
            <input id="pf-max" v-model="form.maximo" class="input" type="number" min="0"></div>
          <template v-if="form.refrigerado">
            <div class="field"><label for="pf-tmin">Temperatura mínima (°C)</label><input id="pf-tmin" v-model="form.temp_min" class="input" inputmode="decimal" required></div>
            <div class="field"><label for="pf-tmax">Temperatura máxima (°C)</label><input id="pf-tmax" v-model="form.temp_max" class="input" inputmode="decimal" required></div>
          </template>
        </div>
      </fieldset>

      <fieldset>
        <legend>Presentaciones y precios</legend>
        <p v-if="!puedePrecio" class="muted">Tu rol no cambia precios: las presentaciones nuevas quedan sin precio hasta que alguien los ponga.</p>
        <div class="tabla-envoltura">
          <table class="tabla presentaciones">
            <thead><tr><th>Nombre</th><th>Unidades</th><th>Venta</th><th>Compra</th><th v-if="form.fraccionable">Cerrada</th><th v-if="form.cum">Del CUM</th><th>Precio</th><th>Precio máx. regulado</th><th>Códigos de barras</th><th /></tr></thead>
            <tbody>
              <tr v-for="(p, i) in form.presentaciones" :key="p.id || i">
                <td><input v-model="p.nombre" class="input" :aria-label="`Nombre de la presentación ${i + 1}`" required placeholder="Caja x50"></td>
                <td><input v-model="p.factor" class="input corto" type="number" min="1" :aria-label="`Unidades de la presentación ${i + 1}`" required></td>
                <td><input v-model="p.es_venta" type="checkbox" :aria-label="`Presentación ${i + 1} de venta`"></td>
                <td><input v-model="p.es_compra" type="checkbox" :aria-label="`Presentación ${i + 1} de compra`"></td>
                <td v-if="form.fraccionable"><input type="radio" name="cerrada" :checked="p.cerrada" :aria-label="`Presentación ${i + 1} es la caja cerrada`" @change="marcarCerrada(i)"></td>
                <td v-if="form.cum"><input type="radio" name="cum-reporte" :checked="p.cum_reporte" :aria-label="`Presentación ${i + 1} es la del CUM`" @change="marcarReporte(i)"></td>
                <td>
                  <input v-model="p.precio" class="input precio" type="number" min="0" step="50" :disabled="!puedePrecio" :aria-label="`Precio de la presentación ${i + 1}`"
                         :class="{ invalido: p.precio_maximo && Number(p.precio) > Number(p.precio_maximo) }">
                  <button v-if="puedePrecio && !p.precio && sugerido(p)" class="enlace sugerido" type="button" @click="p.precio = sugerido(p)">
                    Sugerido {{ formatMoney(sugerido(p)) }}</button>
                  <small v-if="p.precio_maximo && Number(p.precio) > Number(p.precio_maximo)" class="rojo-texto pequeno">Supera el máximo regulado</small>
                </td>
                <td><input v-model="p.precio_maximo" class="input precio" type="number" min="1" step="1" :disabled="!puedePrecio" placeholder="Sin regulación"
                           :aria-label="`Precio máximo regulado de la presentación ${i + 1}`"></td>
                <td>
                  <input v-model="p.codigosTexto" class="input" :aria-label="`Códigos de la presentación ${i + 1}`" placeholder="Separados por coma">
                  <label v-if="!p.codigosTexto" class="check pequeno"><input v-model="p.generar_interno" type="checkbox"> Generar código interno</label>
                </td>
                <td><button v-if="form.presentaciones.length > 1" class="btn btn-secundario btn-sm" type="button" :aria-label="`Quitar presentación ${i + 1}`"
                            @click="form.presentaciones.splice(i, 1)">Quitar</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <button v-if="form.tipo === 'producto'" class="enlace" type="button" @click="agregarPresentacion">+ Agregar presentación</button>
        <div class="form-grid separado">
          <div class="field"><label for="pf-impuesto">Impuesto</label>
            <select id="pf-impuesto" v-model="form.impuesto_id" class="input">
              <option value="">Sin impuesto asignado</option>
              <option v-for="imp in opciones.impuestos.filter((x) => x.activo)" :key="imp.id" :value="imp.id">{{ imp.nombre }}</option>
            </select></div>
          <label class="check"><input v-model="form.precio_incluye_impuesto" type="checkbox"> El precio incluye el impuesto</label>
        </div>
      </fieldset>

      <fieldset>
        <legend>Información para el cliente</legend>
        <textarea v-model="form.info_cliente" class="input area" aria-label="Información para el cliente" maxlength="2000"
                  placeholder="Indicaciones del empaque, advertencias…" />
        <label class="check separado"><input v-model="form.rapido" type="checkbox"> Mostrar en ★ Rápidos de la caja</label>
      </fieldset>

      <div class="form-actions pie">
        <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy" :aria-busy="busy">{{ ficha ? 'Guardar cambios' : 'Crear producto' }}</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.codigo,
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.grande {
  min-height: 48px;
  font: 600 20px var(--fuente-titulo);
  letter-spacing: 0.08em;
}

fieldset {
  margin: 0;
  padding: 14px 0 0;
  border: 0;
  border-top: 1px solid var(--divisor);
}

legend {
  padding: 0 0 8px;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.6px;
  text-transform: uppercase;
}

.ancho {
  grid-column: 1 / -1;
}

.con-boton,
.inline,
.principio {
  display: flex;
  gap: 8px;
  align-items: center;
}

.con-boton .input {
  flex: 1;
}

.inline,
.principio {
  margin-top: 10px;
}

.principio .input:first-child {
  flex: 1;
}

.corto {
  width: 6.5rem;
}

.separado {
  margin-top: 12px;
}

.checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}

.presentaciones td {
  padding: 6px 8px;
}

.presentaciones .input {
  min-height: 36px;
  width: 100%;
}

.presentaciones .corto,
.invalido {
  border-color: var(--rojo-texto);
}

.rojo-texto {
  display: block;
  color: var(--rojo-texto);
}

.presentaciones .precio {
  width: 7rem;
}

.sugerido {
  display: block;
  margin-top: 2px;
  font-size: 12px;
}

.pequeno {
  margin-top: 4px;
  font-size: 12px;
}

.area {
  width: 100%;
  min-height: 4.5rem;
  padding: 10px 12px;
  resize: vertical;
}

.aviso-info {
  margin: 0;
  padding: 10px 14px;
  border-radius: var(--radio-campo);
  background: var(--verde-fondo);
  color: var(--verde);
  font-size: 13px;
}

.pie {
  position: sticky;
  bottom: -20px;
  margin: 0 -20px -20px;
  padding: 12px 20px;
  border-top: 1px solid var(--divisor);
  background: var(--superficie);
}
</style>
