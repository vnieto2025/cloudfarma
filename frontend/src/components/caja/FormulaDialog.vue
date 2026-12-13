<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { postData } from '@/services/api'
import { TIPOS_DOCUMENTO } from '@/utils/clientes'
import { nuevaClave } from '@/utils/format'

// Fórmula médica y controlados (boceto 06, F2-01 §4). Una fórmula puede cubrir varias líneas. Dato sensible (RG-18): lo
// escrito aquí vive solo en memoria hasta finalizar la venta; la foto se sube cifrada a una carpeta temporal.
const props = defineProps({
  open: { type: Boolean, default: false },
  inicial: { type: String, default: null }, // key de la línea con la que se abrió
  desdeCobro: { type: Boolean, default: false },
})
const emit = defineEmits(['cerrar', 'guardada'])
const caja = useCajaStore()

const dialogo = ref(null)
const documentoInput = ref(null)
const archivoInput = ref(null)
const camaraInput = ref(null)
const form = ref(null)
const marcadas = ref({}) // key → { marcada, formulada, recetario }
const buscarMedico = ref('')
const medicos = ref([])
const nuevoMedico = ref(false)
const subiendo = ref(false)
const error = ref('')
const desdeCliente = ref(false)

const parametros = computed(() => caja.contexto?.parametros.formula || { antiguedad_dias: 30, foto: 'controlados', rx_obligatoria: true })
const hoy = new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })

// Líneas Rx/controladas libres o de esta misma fórmula, y las de venta libre (deshabilitadas, como en el boceto)
const lineasVenta = computed(() => caja.detalle.map((l) => {
  const otra = caja.formulaDe(l.key)
  const rx = ['formula', 'controlado'].includes(l.producto.tipo_venta)
  return { ...l, rx, otra: otra && otra.id !== form.value?.id ? otra : null, unidades: l.cantidad * l.presentacion.factor }
}))
const elegidas = computed(() => lineasVenta.value.filter((l) => l.rx && marcadas.value[l.key]?.marcada))
const controladas = computed(() => elegidas.value.filter((l) => l.producto.tipo_venta === 'controlado'))

const faltan = computed(() => {
  if (!form.value) return []
  const f = form.value
  const lista = []
  if (!elegidas.value.length) lista.push('líneas')
  if (!f.paciente.documento.trim()) lista.push('documento del paciente')
  if (!f.paciente.nombre.trim()) lista.push('nombre del paciente')
  if (!f.medico.id && !(nuevoMedico.value && f.medico.nombre.trim() && f.medico.registro_profesional.trim())) lista.push('médico')
  if (!f.fecha) lista.push('fecha de expedición')
  const fotoObligatoria = parametros.value.foto === 'siempre' || (parametros.value.foto === 'controlados' && controladas.value.length)
  if (fotoObligatoria && !f.foto) lista.push('foto')
  for (const l of elegidas.value) {
    const d = marcadas.value[l.key]
    if (!(Number(d.formulada) >= l.unidades)) lista.push(`cantidad formulada de ${l.producto.nombre}`)
    if (l.producto.tipo_venta === 'controlado' && !String(d.recetario || '').trim()) lista.push('recetario oficial')
  }
  return lista
})

const errorFecha = computed(() => {
  const f = form.value?.fecha
  if (!f) return ''
  if (f > hoy) return 'La fecha no puede ser futura.'
  const dias = parametros.value.antiguedad_dias
  if (dias && (new Date(hoy) - new Date(f)) / 86400000 > dias) return `La fórmula tiene más de ${dias} días.`
  return ''
})

watch(() => props.open, async (abierto) => {
  if (!dialogo.value) return
  if (abierto) {
    error.value = ''
    medicos.value = []
    buscarMedico.value = ''
    const existente = props.inicial ? caja.formulaDe(props.inicial) : null
    if (existente) {
      form.value = JSON.parse(JSON.stringify(existente))
      marcadas.value = Object.fromEntries(Object.entries(existente.lineas).map(([k, d]) => [k, { marcada: true, ...d }]))
      nuevoMedico.value = !existente.medico.id
      desdeCliente.value = false
    } else {
      const c = caja.cliente
      desdeCliente.value = Boolean(c && c.tipo_persona !== 'juridica')
      form.value = {
        id: nuevaClave(),
        paciente: desdeCliente.value
          ? { tipo_documento: c.tipo_documento, documento: c.documento, nombre: c.nombre, telefono: c.telefono || '' }
          : { tipo_documento: 'CC', documento: '', nombre: '', telefono: '' },
        medico: { id: null, nombre: '', registro_profesional: '', especialidad: '' },
        numero: '', fecha: '', entidad: '', foto: null, lineas: {},
      }
      nuevoMedico.value = false
      // Se marcan las líneas pendientes (todas, si se abrió al cobrar)
      marcadas.value = Object.fromEntries(caja.sinFormula.map((l) => [l.key, {
        marcada: props.desdeCobro || l.key === props.inicial || !props.inicial, formulada: l.cantidad * l.presentacion.factor, recetario: '',
      }]))
    }
    if (!dialogo.value.open) dialogo.value.showModal()
    await nextTick()
    documentoInput.value?.focus()
  } else if (dialogo.value.open) {
    dialogo.value.close()
  }
})

function alternar(l) {
  if (!l.rx || l.otra) return
  const d = marcadas.value[l.key] || { marcada: false, formulada: l.unidades, recetario: '' }
  marcadas.value = { ...marcadas.value, [l.key]: { ...d, marcada: !d.marcada } }
}

let pendiente = null
watch(buscarMedico, (texto) => {
  clearTimeout(pendiente)
  if (texto.trim().length < 2 || form.value?.medico.id) return
  pendiente = setTimeout(async () => {
    try { medicos.value = await postData('/medico/buscar', { texto: texto.trim() }) } catch { medicos.value = [] }
  }, 250)
})

function elegirMedico(m) {
  form.value.medico = { ...m }
  nuevoMedico.value = false
  medicos.value = []
  buscarMedico.value = m.nombre
}

function cambiarMedico() {
  form.value.medico = { id: null, nombre: '', registro_profesional: '', especialidad: '' }
  buscarMedico.value = ''
}

function abrirNuevoMedico() {
  nuevoMedico.value = true
  form.value.medico = { id: null, nombre: buscarMedico.value.trim(), registro_profesional: '', especialidad: '' }
  medicos.value = []
}

function leerArchivo(archivo) {
  return new Promise((resolver, rechazar) => {
    const lector = new FileReader()
    lector.onload = () => resolver(lector.result)
    lector.onerror = rechazar
    lector.readAsDataURL(archivo)
  })
}

async function subir(evento) {
  const archivo = evento.target.files?.[0]
  evento.target.value = ''
  if (!archivo) return
  error.value = ''
  subiendo.value = true
  try {
    const r = await postData('/formula/subir_foto', { archivo: await leerArchivo(archivo) })
    form.value.foto = { token: r.token, nombre: archivo.name, tamano: r.tamano }
  } catch (e) {
    error.value = e.message
  } finally {
    subiendo.value = false
  }
}

function tamano(bytes) {
  return bytes > 1048576 ? `${(bytes / 1048576).toFixed(1).replace('.', ',')} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

// "50 unidades", "1 tableta": la unidad mínima de la ficha en singular o plural
function unidad(l, cantidad = 2) {
  const u = l.producto.unidad_minima || 'unidad'
  if (Number(cantidad) === 1) return u
  return /[aeiou]$/i.test(u) ? `${u}s` : `${u}es`
}

function guardar() {
  if (faltan.value.length || errorFecha.value) return
  const f = form.value
  const lineas = Object.fromEntries(elegidas.value.map((l) => {
    const d = marcadas.value[l.key]
    return [l.key, { formulada: Number(d.formulada), ...(l.producto.tipo_venta === 'controlado' ? { recetario: String(d.recetario).trim() } : {}) }]
  }))
  caja.guardarFormula({
    ...f, lineas,
    paciente: { ...f.paciente, documento: f.paciente.documento.replace(/[.\s-]/g, ''), nombre: f.paciente.nombre.trim() },
    medico: f.medico.id ? f.medico : { nombre: f.medico.nombre.trim(), registro_profesional: f.medico.registro_profesional.trim(), especialidad: f.medico.especialidad?.trim() || null },
  })
  emit('guardada')
}

function onKeydown(e) {
  if (e.key !== 'Enter') return
  const t = e.target
  if (t.tagName === 'BUTTON' || t.type === 'checkbox' || t.tagName === 'SELECT') return
  e.preventDefault()
  guardar()
}
</script>

<template>
  <dialog ref="dialogo" class="ventana" aria-labelledby="formula-titulo" @cancel.prevent="emit('cerrar')" @keydown="onKeydown">
    <template v-if="open && form">
      <header class="cab">
        <div>
          <h2 id="formula-titulo">Fórmula médica y controlados</h2>
          <small class="muted">{{ desdeCobro ? 'Se abre antes de cobrar porque hay productos que la requieren' : 'Datos de la fórmula para las líneas que la requieren' }}</small>
        </div>
        <span class="badge morado">Dato sensible · acceso auditado</span>
        <button type="button" class="btn btn-secundario btn-sm cerrar" @click="emit('cerrar')">Cerrar <kbd>Esc</kbd></button>
      </header>

      <div class="cuerpo">
        <div class="col">
          <section class="caja-blanca">
            <p class="etiqueta-seccion">Líneas que cubre esta fórmula</p>
            <ul class="lineas">
              <li v-for="l in lineasVenta" :key="l.key" :class="{ libre: !l.rx || l.otra }">
                <label>
                  <input type="checkbox" :checked="Boolean(marcadas[l.key]?.marcada)" :disabled="!l.rx || Boolean(l.otra)" @change="alternar(l)">
                  <span class="texto">
                    <strong>{{ l.producto.nombre }} · {{ l.presentacion.nombre }}</strong>
                    <small class="muted">Dispensa: {{ l.unidades }} {{ unidad(l, l.unidades) }}<template v-if="marcadas[l.key]?.marcada"> · Fórmula: {{ marcadas[l.key].formulada }} {{ unidad(l, marcadas[l.key].formulada) }}</template><template v-if="l.otra"> · en otra fórmula</template></small>
                  </span>
                  <span class="badge xs" :class="l.producto.tipo_venta === 'controlado' ? 'morado' : l.rx ? 'azul' : 'neutro'">
                    {{ l.producto.tipo_venta === 'controlado' ? 'Controlado' : l.rx ? 'Rx' : 'Venta libre' }}
                  </span>
                </label>
                <div v-if="marcadas[l.key]?.marcada && l.producto.tipo_venta === 'formula'" class="formulada">
                  <label :for="`formulada-${l.key}`">Cantidad formulada ({{ unidad(l) }})</label>
                  <input :id="`formulada-${l.key}`" v-model.number="marcadas[l.key].formulada" class="input" type="number" :min="l.unidades">
                </div>
              </li>
            </ul>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">Foto de la fórmula</p>
            <div class="foto" :class="{ con: form.foto }">
              <template v-if="form.foto"><strong>{{ form.foto.nombre }}</strong><small class="muted">Lista · {{ tamano(form.foto.tamano) }}</small></template>
              <template v-else-if="subiendo">Subiendo…</template>
              <template v-else><span class="muted">Sin foto</span></template>
            </div>
            <div class="botones-foto">
              <button type="button" class="btn btn-secundario" :disabled="subiendo" @click="camaraInput.click()">Tomar foto</button>
              <button type="button" class="btn btn-secundario" :disabled="subiendo" @click="archivoInput.click()">Subir archivo</button>
            </div>
            <input ref="camaraInput" class="oculto" type="file" accept="image/*" capture="environment" aria-label="Tomar foto de la fórmula" @change="subir">
            <input ref="archivoInput" class="oculto" type="file" accept="image/jpeg,image/png,image/webp" aria-label="Archivo de la fórmula" @change="subir">
            <p class="nota muted">{{ parametros.foto === 'nunca' ? 'Opcional.' : parametros.foto === 'siempre' ? 'Obligatoria.' : 'Obligatoria para controlados.' }} No aparece en el comprobante del cliente.</p>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">Fórmula</p>
            <div class="rejilla tres">
              <div class="campo"><label for="formula-numero">Número de fórmula</label><input id="formula-numero" v-model="form.numero" class="input"></div>
              <div class="campo">
                <label for="formula-fecha">Fecha de expedición <b>*</b></label>
                <input id="formula-fecha" v-model="form.fecha" class="input" type="date" :max="hoy" :class="{ rojo: !form.fecha || errorFecha }">
              </div>
              <div class="campo"><label for="formula-entidad">Entidad / EPS</label><input id="formula-entidad" v-model="form.entidad" class="input"></div>
            </div>
            <p v-if="errorFecha" class="error-campo">{{ errorFecha }}</p>
          </section>
        </div>

        <div class="col">
          <section class="caja-blanca">
            <p class="etiqueta-seccion">Paciente</p>
            <div class="rejilla paciente">
              <div class="campo">
                <label for="paciente-tipo">Tipo</label>
                <select id="paciente-tipo" v-model="form.paciente.tipo_documento" class="input">
                  <option v-for="t in TIPOS_DOCUMENTO.filter((x) => x[0] !== 'NIT' && x[0] !== 'NIE')" :key="t[0]" :value="t[0]">{{ t[0] }}</option>
                </select>
              </div>
              <div class="campo">
                <label for="paciente-documento">Documento <b>*</b></label>
                <input id="paciente-documento" ref="documentoInput" v-model="form.paciente.documento" class="input" :class="{ rojo: !form.paciente.documento.trim() }" inputmode="numeric">
              </div>
              <div class="campo"><label for="paciente-telefono">Teléfono</label><input id="paciente-telefono" v-model="form.paciente.telefono" class="input" inputmode="tel"></div>
            </div>
            <div class="campo">
              <label for="paciente-nombre">Nombre completo <b>*</b></label>
              <input id="paciente-nombre" v-model="form.paciente.nombre" class="input" :class="{ rojo: !form.paciente.nombre.trim() }">
            </div>
            <p v-if="desdeCliente" class="nota verde">Cliente de la venta: datos traídos de su ficha.</p>
          </section>

          <section class="caja-blanca">
            <div class="titulo-medico">
              <p class="etiqueta-seccion">Médico</p>
              <button v-if="!form.medico.id && !nuevoMedico" type="button" class="enlace" @click="abrirNuevoMedico">+ Nuevo médico</button>
            </div>
            <template v-if="form.medico.id">
              <div class="medico-elegido">
                <div><strong>{{ form.medico.nombre }}</strong><small class="muted">Registro profesional {{ form.medico.registro_profesional }}<template v-if="form.medico.especialidad"> · {{ form.medico.especialidad }}</template><template v-if="form.medico.formulas"> · {{ form.medico.formulas }} fórmulas previas</template></small></div>
                <span class="badge verde xs">Del directorio</span>
                <button type="button" class="enlace" @click="cambiarMedico">Cambiar</button>
              </div>
            </template>
            <template v-else-if="nuevoMedico">
              <div class="rejilla">
                <div class="campo"><label for="medico-nombre">Nombre del médico <b>*</b></label><input id="medico-nombre" v-model="form.medico.nombre" class="input" :class="{ rojo: !form.medico.nombre.trim() }"></div>
                <div class="campo"><label for="medico-registro">Registro profesional <b>*</b></label><input id="medico-registro" v-model="form.medico.registro_profesional" class="input" :class="{ rojo: !form.medico.registro_profesional.trim() }"></div>
                <div class="campo"><label for="medico-especialidad">Especialidad</label><input id="medico-especialidad" v-model="form.medico.especialidad" class="input"></div>
              </div>
              <button type="button" class="enlace" @click="nuevoMedico = false">Buscar en el directorio</button>
            </template>
            <template v-else>
              <div class="campo">
                <label for="medico-buscar">Buscar por nombre o registro</label>
                <input id="medico-buscar" v-model="buscarMedico" class="input rojo" autocomplete="off">
              </div>
              <ul v-if="medicos.length" class="medicos">
                <li v-for="m in medicos" :key="m.id">
                  <button type="button" @click="elegirMedico(m)"><strong>{{ m.nombre }}</strong><small class="muted">Registro {{ m.registro_profesional }}<template v-if="m.especialidad"> · {{ m.especialidad }}</template> · {{ m.formulas }} fórmulas previas</small></button>
                </li>
              </ul>
              <p v-else-if="buscarMedico.trim().length >= 2" class="nota muted">No está en el directorio: use «+ Nuevo médico».</p>
            </template>
          </section>

          <section v-for="l in controladas" :key="l.key" class="caja-blanca">
            <p class="etiqueta-seccion">Medicamento controlado · {{ l.producto.nombre }}</p>
            <div class="rejilla tres">
              <div class="campo">
                <label :for="`recetario-${l.key}`">Recetario oficial N.º <b>*</b></label>
                <input :id="`recetario-${l.key}`" v-model="marcadas[l.key].recetario" class="input" :class="{ rojo: !String(marcadas[l.key].recetario || '').trim() }" placeholder="Escriba el número">
              </div>
              <div class="campo">
                <label :for="`formulada-c-${l.key}`">Cantidad formulada <b>*</b></label>
                <input :id="`formulada-c-${l.key}`" v-model.number="marcadas[l.key].formulada" class="input" type="number" :min="l.unidades">
              </div>
              <div class="campo">
                <label :for="`dispensada-${l.key}`">Cantidad dispensada</label>
                <input :id="`dispensada-${l.key}`" :value="`${l.unidades} ${unidad(l, l.unidades)}`" class="input" readonly>
              </div>
            </div>
            <p class="aviso">Campos según la norma vigente de medicamentos de control especial (por verificar con el regente). El cobro sigue bloqueado hasta completarlos.</p>
          </section>
          <p v-if="error" class="error-campo" role="alert">{{ error }}</p>
        </div>
      </div>

      <footer class="pie">
        <span v-if="faltan.length" class="badge rojo" :title="faltan.join(', ')">Falta{{ faltan.length > 1 ? 'n' : '' }} {{ faltan.length }} campo{{ faltan.length > 1 ? 's' : '' }} obligatorio{{ faltan.length > 1 ? 's' : '' }}</span>
        <span class="espacio" />
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar <kbd>Esc</kbd></button>
        <button type="button" class="btn principal" :disabled="faltan.length > 0 || Boolean(errorFecha) || subiendo" @click="guardar">
          {{ desdeCobro ? 'Guardar y continuar al cobro' : 'Guardar fórmula' }}
        </button>
      </footer>
    </template>
  </dialog>
</template>

<style scoped>
.ventana {
  width: min(1100px, calc(100vw - 2rem));
  max-height: calc(100dvh - 2rem);
  padding: 0;
  border: none;
  border-radius: 18px;
  background: var(--superficie);
  color: var(--texto);
  box-shadow: 0 24px 60px rgba(15, 42, 36, 0.3);
}

.ventana::backdrop {
  background: rgba(15, 42, 36, 0.55);
}

.cab {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 22px;
  border-bottom: 1px solid var(--divisor);
}

.cab h2 {
  margin: 0;
  font: 600 20px var(--fuente-titulo);
}

.cab small {
  display: block;
}

.cerrar {
  margin-left: auto;
}

.cuerpo {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  padding: 16px 22px;
  background: #F4F7F6;
  overflow-y: auto;
  max-height: calc(100dvh - 190px);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.caja-blanca {
  padding: 14px 16px;
  border: 1px solid var(--borde);
  border-radius: 14px;
  background: var(--superficie);
}

.caja-blanca .etiqueta-seccion {
  margin-bottom: 10px;
}

.lineas {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.lineas li {
  padding: 10px 12px;
  border: 1px solid var(--borde);
  border-radius: 10px;
}

.lineas li.libre {
  background: #F6F8F7;
  opacity: 0.7;
}

.lineas label {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}

.lineas .texto {
  flex: 1;
}

.lineas small {
  display: block;
}

.formulada {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 8px 0 0 28px;
  font-size: 13px;
}

.formulada .input {
  width: 90px;
  min-height: 32px;
}

.foto {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 110px;
  border: 2px dashed var(--borde-campo);
  border-radius: 12px;
  background: repeating-linear-gradient(135deg, #F6F8F7 0 10px, #EEF3F1 10px 20px);
}

.foto.con {
  border-color: var(--marca);
}

.botones-foto {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: 10px;
}

.oculto {
  display: none;
}

.nota {
  margin: 8px 0 0;
  font-size: 12px;
}

.nota.verde {
  color: var(--verde);
}

.rejilla {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 12px;
}

.rejilla.tres {
  grid-template-columns: 1fr 1fr 1fr;
}

.rejilla.paciente {
  grid-template-columns: 90px 1fr 1fr;
}

.campo {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-bottom: 6px;
}

.campo label {
  color: var(--texto-secundario);
  font-size: 13px;
}

.campo b {
  color: var(--rojo-texto);
}

.campo {
  min-width: 0;
}

.campo .input {
  width: 100%;
  min-width: 0;
  min-height: 38px;
}

.input.rojo {
  border-color: var(--rojo-texto);
  background: var(--rojo-fondo);
}

.error-campo {
  margin: 4px 0 0;
  color: var(--rojo-texto);
  font-size: 13px;
  font-weight: 600;
}

.titulo-medico {
  display: flex;
  justify-content: space-between;
}

.enlace {
  border: 0;
  background: none;
  color: var(--marca);
  font: 600 13px var(--fuente);
  text-decoration: underline;
  cursor: pointer;
}

.medico-elegido {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--verde);
  border-radius: 10px;
  background: var(--verde-fondo);
}

.medico-elegido > div {
  flex: 1;
}

.medico-elegido small,
.medicos small {
  display: block;
}

.medicos {
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
}

.medicos button {
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-bottom: 1px solid var(--divisor);
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.medicos button:hover {
  background: var(--seleccion);
}

.aviso {
  margin: 6px 0 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
  font-size: 13px;
}

.pie {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 22px;
  border-top: 1px solid var(--divisor);
}

.espacio {
  flex: 1;
}

.principal {
  min-height: 48px;
  padding: 0 24px;
  font-size: 16px;
}
</style>
