<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { descargar, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'

// Medicamentos controlados (11-10, boceto 20, F4-01 bloque 1): dispensaciones con el paciente y el registro del médico
// enmascarados, directorio de médicos prescriptores y grupos de libro (RN-CTR-03). Ver la fórmula completa o su foto es ver un
// dato sensible: solo con ver.datos_sensibles, y cada consulta queda en la auditoría. El libro y los saldos llegan en el bloque 2.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, run, attempt, quiet } = useAction()

const PESTANAS = [['dispensaciones', 'Dispensaciones'], ['medicos', 'Médicos prescriptores']]
const ESTADOS_MEDICO = [['activos', 'Activos'], ['inactivos', 'Inactivos'], ['todos', 'Todos']]

const pestana = computed(() => (PESTANAS.some(([p]) => p === route.query.t) ? route.query.t : 'dispensaciones'))
const sedeId = ref(auth.usuario?.sedes?.[0]?.id || null)
const q = ref('')
const grupo = ref('controlados')
const desde = ref('')
const hasta = ref('')
const resumen = ref(null)
const lista = ref(null)
const medicos = ref(null)
const estadoMedico = ref('activos')
const medicoForm = ref(null)
const detalle = ref(null) // { fila, formulas, foto }
const exportando = ref(null) // { formato, completo, motivo }

const puedeEditar = computed(() => auth.can('controlados.editar'))
const puedeExportar = computed(() => auth.can('controlados.exportar'))
const veSensibles = computed(() => auth.can('ver.datos_sensibles'))
const grupoActual = computed(() => resumen.value?.grupos.find((g) => g.clave === grupo.value) || { nombre: 'Controlados' })
const mes = computed(() => {
  if (!resumen.value) return ''
  const [y, m] = String(resumen.value.mes).split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString('es-CO', { month: 'long' })
})

function fecha(valor) {
  const d = new Date(valor)
  return { dia: d.toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }).replace('.', ''),
           hora: d.toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' }) }
}

// «30 tabletas», «1 unidad», «30 unidades»
function unidades(n, unidad) {
  if (n === 1 || !unidad) return `${n} ${unidad || ''}`.trim()
  return `${n} ${/[aeiouáéíóú]$/i.test(unidad) ? `${unidad}s` : `${unidad}es`}`
}

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`
}

function filtros() {
  return { sede_id: sedeId.value, grupo: grupo.value, ...(q.value.trim() ? { q: q.value.trim() } : {}),
           ...(desde.value ? { desde: desde.value } : {}), ...(hasta.value ? { hasta: hasta.value } : {}) }
}

// ---------- Carga ----------

async function cargarResumen() {
  resumen.value = await quiet(() => postData('/controlado/resumen', { sede_id: sedeId.value }))
}

async function cargarLista() {
  lista.value = await quiet(() => postData('/controlado/list', filtros()))
}

async function cargarMedicos() {
  medicos.value = await quiet(() => postData('/controlado/medicos', { estado: estadoMedico.value, ...(q.value.trim() ? { q: q.value.trim() } : {}) }))
}

async function cargar() {
  await Promise.all([cargarResumen(), pestana.value === 'medicos' ? cargarMedicos() : cargarLista()])
}

function irA(p) {
  router.replace({ query: { ...route.query, t: p } })
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(() => (pestana.value === 'medicos' ? cargarMedicos() : cargarLista()), 300)
})
watch([grupo, desde, hasta], cargarLista)
watch(estadoMedico, cargarMedicos)
watch(pestana, () => { q.value = ''; cargar() })

// ---------- Detalle de la fórmula (dato sensible) ----------

async function verFormula(fila) {
  if (!veSensibles.value) return
  const formulas = await attempt(() => postData('/formula/de_venta', { venta_id: fila.venta_id }))
  if (!formulas) return
  detalle.value = { fila, formula: formulas.find((f) => f.id === fila.formula_id) || formulas[0], foto: null }
}

async function verFoto() {
  const r = await attempt(() => postData('/formula/foto', { formula_id: detalle.value.formula.id }))
  if (r) detalle.value.foto = r.imagen
}

// ---------- Médicos ----------

function abrirMedico(m = null) {
  medicoForm.value = m ? { medico_id: m.id, nombre: m.nombre, registro_profesional: m.registro_profesional, especialidad: m.especialidad || '', activo: m.activo }
    : { nombre: '', registro_profesional: '', especialidad: '', activo: true }
}

async function guardarMedico() {
  const f = medicoForm.value
  const cuerpo = { nombre: f.nombre.trim(), registro_profesional: f.registro_profesional.trim(), ...(f.especialidad.trim() ? { especialidad: f.especialidad.trim() } : {}),
                   ...(f.medico_id ? { medico_id: f.medico_id, activo: f.activo } : {}) }
  const r = await attempt(() => postData('/controlado/guardar_medico', cuerpo), { success: (d) => (d.activo ? 'Médico guardado.' : 'Médico inactivo: ya no aparece en la caja.') })
  if (!r) return
  medicoForm.value = null
  await Promise.all([cargarResumen(), pestana.value === 'medicos' ? cargarMedicos() : Promise.resolve()])
}

// ---------- Exportar ----------

async function exportar() {
  const e = exportando.value
  try {
    await run(() => descargar('/controlado/exportar', { ...filtros(), formato: e.formato,
      ...(e.completo ? { completo: true, motivo: e.motivo.trim() } : {}) }), { success: 'Dispensaciones exportadas.' })
    exportando.value = null
  } catch {
    // el aviso ya se mostró; el diálogo queda abierto con lo escrito
  }
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Farmacia" titulo="Medicamentos controlados" subtitulo="Registro de cada dispensación y médicos prescriptores">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button v-if="puedeExportar && pestana === 'dispensaciones'" class="btn btn-secundario" type="button"
              @click="exportando = { formato: 'xlsx', completo: false, motivo: '' }">Exportar</button>
      <button v-if="puedeEditar" class="btn" type="button" @click="abrirMedico()">+ Agregar médico</button>
    </PageHeader>

    <p class="aviso banner-norma" role="note">
      Los datos obligatorios, el formato del libro y los reportes se ajustarán a la norma vigente de medicamentos de control especial (por verificar).
    </p>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" :aria-label="pestana === 'medicos' ? 'Buscar médico' : 'Buscar dispensación'"
             :placeholder="pestana === 'medicos' ? 'Nombre, registro o especialidad' : 'Documento del paciente, médico, fórmula, lote o medicamento'">
      <div class="chips" role="tablist" aria-label="Controlados">
        <button v-for="[p, nombre] in PESTANAS" :key="p" class="chip" :class="{ activo: pestana === p }" type="button" role="tab"
                :aria-selected="pestana === p" @click="irA(p)">{{ nombre }}</button>
      </div>
    </div>

    <div v-if="resumen" class="kpis">
      <KpiCard etiqueta="Productos controlados" :valor="String(resumen.productos_controlados)"
               :tono="resumen.fuera_de_control.length ? 'rojo' : 'verde'"
               :detalle="resumen.fuera_de_control.length ? `${plural(resumen.fuera_de_control.length, 'fuera', 'fuera')} de control especial` : 'En ubicación de control especial'" />
      <KpiCard :etiqueta="`Dispensaciones de ${mes}`" :valor="String(resumen.dispensaciones_mes)" tono="verde"
               :detalle="resumen.formulas_mes ? `${plural(resumen.formulas_mes, 'fórmula', 'fórmulas')}, todas registradas en la venta` : 'Sin dispensaciones este mes'" />
      <KpiCard etiqueta="Fórmulas con foto" :valor="resumen.formulas_con_foto_pct === null ? '—' : `${resumen.formulas_con_foto_pct} %`"
               :tono="resumen.formulas_con_foto_pct === null || resumen.formulas_con_foto_pct === 100 ? 'verde' : 'ambar'" detalle="Adjunta en la venta" />
      <KpiCard etiqueta="Médicos en el directorio" :valor="String(resumen.medicos)"
               :detalle="resumen.medicos_mes ? `${plural(resumen.medicos_mes, 'agregado', 'agregados')} este mes` : 'Ninguno nuevo este mes'" />
    </div>

    <!-- ===== Dispensaciones ===== -->
    <div v-if="pestana === 'dispensaciones'" class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Dispensaciones">
        <div class="sub-filtros">
          <label class="campo-corto">Libro
            <select v-model="grupo" class="input" aria-label="Libro">
              <option v-for="g in resumen?.grupos || [{ clave: 'controlados', nombre: 'Controlados' }]" :key="g.clave" :value="g.clave">{{ g.nombre }}</option>
            </select>
          </label>
          <label class="campo-corto">Desde <input v-model="desde" class="input" type="date" aria-label="Desde"></label>
          <label class="campo-corto">Hasta <input v-model="hasta" class="input" type="date" aria-label="Hasta"></label>
        </div>
        <div class="tabla-envoltura">
          <table v-if="lista?.dispensaciones.length" class="tabla">
            <thead>
              <tr><th>Fecha</th><th>Medicamento · lote</th><th class="num">Cantidad</th><th>Paciente</th><th>Médico prescriptor</th><th>Fórmula</th><th>Dispensó</th></tr>
            </thead>
            <tbody>
              <tr v-for="d in lista.dispensaciones" :key="d.formula_linea_id" :class="{ anulado: d.venta_anulada }">
                <td class="nowrap">{{ fecha(d.fecha).dia }}<small class="sub">{{ fecha(d.fecha).hora }}</small></td>
                <td>
                  <strong>{{ d.producto }}</strong>
                  <small class="sub">{{ d.lotes.length ? `Lote ${d.lotes.join(', ')}` : 'Sin lote' }}</small>
                  <small v-if="d.venta_anulada" class="sub rojo">Venta anulada</small>
                  <small v-else-if="d.devueltas" class="sub ambar">Devueltas {{ d.devueltas }}</small>
                </td>
                <td class="num">{{ unidades(d.unidades, d.unidad) }}<small v-if="d.parcial" class="sub">de {{ d.formuladas }} formuladas</small></td>
                <td class="nowrap">{{ d.paciente }}</td>
                <td>{{ d.medico }}<small class="sub">Reg. {{ d.medico_registro }}</small></td>
                <td>
                  <button v-if="veSensibles" class="enlace" type="button" :aria-label="`Ver fórmula ${d.numero || ''} de ${d.producto}`"
                          @click="verFormula(d)">N.º {{ d.numero || 's. n.' }}</button>
                  <span v-else>N.º {{ d.numero || 's. n.' }}</span>
                  <small class="sub">{{ d.con_foto ? 'Foto adjunta' : 'Sin foto' }}</small>
                </td>
                <td>{{ d.dispenso }}</td>
              </tr>
            </tbody>
          </table>
          <p v-else class="vacio">{{ !lista ? 'Cargando…' : q ? 'Nada con esa búsqueda en el periodo.' : `No hay dispensaciones de ${grupoActual.nombre.toLowerCase()} en el periodo.` }}</p>
          <p v-if="lista?.total > lista?.dispensaciones.length" class="muted nota">Se muestran {{ lista.dispensaciones.length }} de {{ lista.total }}{{ lista.recortado ? ' o más' : '' }}. Acota el periodo o exporta.</p>
        </div>
      </section>

      <aside v-if="resumen" class="tarjeta panel" aria-labelledby="t-panel">
        <h2 id="t-panel">Control especial</h2>
        <template v-if="resumen.fuera_de_control.length">
          <p class="etiqueta-seccion">Fuera de su ubicación</p>
          <ul class="lista-datos">
            <li v-for="f in resumen.fuera_de_control" :key="f.producto_id"><span>{{ f.producto }}</span><strong class="rojo">{{ f.unidades }} u</strong></li>
          </ul>
          <p class="muted nota">Muévelos a una ubicación de control especial desde Lotes y vencimientos.</p>
        </template>
        <p v-else class="muted">Todos los controlados están en una ubicación de control especial.</p>

        <p class="etiqueta-seccion">Médicos prescriptores</p>
        <ul class="lista-datos">
          <li><span>Registrados en el directorio</span><strong>{{ resumen.medicos }}</strong></li>
          <li><span>Agregados este mes</span><strong>{{ resumen.medicos_mes }}</strong></li>
        </ul>

        <template v-if="resumen.grupos.length > 1">
          <p class="etiqueta-seccion">Libros activos</p>
          <ul class="lista-datos">
            <li v-for="g in resumen.grupos" :key="g.clave"><span>{{ g.nombre }}</span><strong>{{ plural(g.productos, 'producto', 'productos') }}</strong></li>
          </ul>
        </template>
        <p class="muted nota">Para llevar libro de otro grupo (por ejemplo, antibióticos), escribe el grupo en «Libro de movimientos» de cada producto.</p>

        <p class="sensible">Datos de pacientes y fórmulas: información sensible. Solo el regente y el administrador ven los documentos completos; cada consulta queda en la auditoría.</p>
        <div class="acciones">
          <button class="btn btn-secundario" type="button" @click="irA('medicos')">Ver médicos</button>
        </div>
      </aside>
    </div>

    <!-- ===== Médicos ===== -->
    <section v-else class="tarjeta tarjeta-tabla" aria-label="Médicos prescriptores">
      <div class="sub-filtros">
        <div class="chips" role="group" aria-label="Estado">
          <button v-for="[valor, nombre] in ESTADOS_MEDICO" :key="valor" class="chip" :class="{ activo: estadoMedico === valor }" type="button"
                  :aria-pressed="estadoMedico === valor" @click="estadoMedico = valor">{{ nombre }}</button>
        </div>
      </div>
      <div class="tabla-envoltura">
        <table v-if="medicos?.length" class="tabla">
          <thead>
            <tr><th>Médico</th><th>Registro profesional</th><th>Especialidad</th><th class="num">Fórmulas</th><th>Última fórmula</th><th>Estado</th><th><span class="visually-hidden">Acciones</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="m in medicos" :key="m.id" :class="{ anulado: !m.activo }">
              <td><strong>{{ m.nombre }}</strong></td>
              <td>{{ m.registro_profesional }}</td>
              <td>{{ m.especialidad || '—' }}</td>
              <td class="num">{{ m.formulas }}</td>
              <td>{{ m.ultima_formula ? fecha(m.ultima_formula).dia : '—' }}</td>
              <td><span class="badge" :class="m.activo ? 'verde' : 'rojo'">{{ m.activo ? 'Activo' : 'Inactivo' }}</span></td>
              <td><button v-if="puedeEditar" class="enlace" type="button" :aria-label="`Editar ${m.nombre}`" @click="abrirMedico(m)">Editar</button></td>
            </tr>
          </tbody>
        </table>
        <p v-else class="vacio">{{ !medicos ? 'Cargando…' : q ? 'Ningún médico con esa búsqueda.' : 'No hay médicos en esta lista. Se agregan solos al registrar una fórmula en la caja.' }}</p>
      </div>
    </section>

    <!-- ===== Médico ===== -->
    <AppModal :open="Boolean(medicoForm)" :title="medicoForm?.medico_id ? 'Editar médico' : 'Agregar médico'" width="28rem" @close="medicoForm = null">
      <form v-if="medicoForm" class="form-dialogo" @submit.prevent="guardarMedico">
        <div class="field">
          <label for="med-nombre">Nombre completo</label>
          <input id="med-nombre" v-model="medicoForm.nombre" class="input" maxlength="120" required>
        </div>
        <div class="field">
          <label for="med-registro">Registro profesional</label>
          <input id="med-registro" v-model="medicoForm.registro_profesional" class="input" maxlength="30" required>
        </div>
        <div class="field">
          <label for="med-especialidad">Especialidad</label>
          <input id="med-especialidad" v-model="medicoForm.especialidad" class="input" maxlength="60">
        </div>
        <label v-if="medicoForm.medico_id" class="check"><input v-model="medicoForm.activo" type="checkbox"> Activo</label>
        <p v-if="medicoForm.medico_id && !medicoForm.activo" class="muted nota">Inactivo: deja de aparecer en la caja y no respalda fórmulas nuevas. Sus dispensaciones anteriores se conservan.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="medicoForm = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || medicoForm.nombre.trim().length < 3 || medicoForm.registro_profesional.trim().length < 3">Guardar</button>
        </div>
      </form>
    </AppModal>

    <!-- ===== Fórmula (dato sensible) ===== -->
    <AppModal :open="Boolean(detalle)" title="Fórmula médica" width="34rem" @close="detalle = null">
      <div v-if="detalle?.formula" class="form-dialogo">
        <p class="sensible">Dato sensible: esta consulta quedó en la auditoría.</p>
        <ul class="lista-datos">
          <li><span>Paciente</span><strong>{{ detalle.formula.paciente.nombre || '—' }}</strong></li>
          <li><span>Documento</span><strong>{{ detalle.formula.paciente.tipo_documento }} {{ detalle.formula.paciente.documento }}</strong></li>
          <li v-if="detalle.formula.paciente.telefono"><span>Teléfono</span><strong>{{ detalle.formula.paciente.telefono }}</strong></li>
          <li><span>Médico</span><strong>{{ detalle.formula.medico?.nombre }} · Reg. {{ detalle.formula.medico?.registro_profesional }}</strong></li>
          <li><span>Fórmula</span><strong>N.º {{ detalle.formula.numero || 's. n.' }} del {{ detalle.formula.fecha_expedicion }}</strong></li>
          <li v-if="detalle.formula.entidad"><span>Entidad</span><strong>{{ detalle.formula.entidad }}</strong></li>
        </ul>
        <table class="tabla">
          <thead><tr><th>Medicamento</th><th class="num">Formulado</th><th class="num">Dispensado</th><th>Recetario</th></tr></thead>
          <tbody>
            <tr v-for="(l, i) in detalle.formula.lineas" :key="i">
              <td>{{ l.descripcion }}</td><td class="num">{{ l.formulada_unidades }}</td><td class="num">{{ l.dispensada_unidades }}</td><td>{{ l.recetario || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <img v-if="detalle.foto" :src="detalle.foto" class="foto" alt="Foto de la fórmula">
        <div class="form-actions">
          <button v-if="detalle.formula.con_foto && !detalle.foto" class="btn btn-secundario" type="button" :disabled="busy" @click="verFoto">Ver foto</button>
          <button class="btn" type="button" @click="detalle = null">Cerrar</button>
        </div>
      </div>
    </AppModal>

    <!-- ===== Exportar ===== -->
    <AppModal :open="Boolean(exportando)" title="Exportar dispensaciones" width="28rem" @close="exportando = null">
      <form v-if="exportando" class="form-dialogo" @submit.prevent="exportar">
        <p>{{ grupoActual.nombre }} del periodo elegido, con los mismos filtros de la tabla.</p>
        <div class="chips" role="radiogroup" aria-label="Formato">
          <button v-for="[f, nombre] in [['xlsx', 'Excel'], ['pdf', 'PDF']]" :key="f" type="button" role="radio" class="chip"
                  :class="{ activo: exportando.formato === f }" :aria-checked="exportando.formato === f" @click="exportando.formato = f">{{ nombre }}</button>
        </div>
        <template v-if="veSensibles">
          <label class="check"><input v-model="exportando.completo" type="checkbox"> Incluir los datos completos del paciente y del médico</label>
          <div v-if="exportando.completo" class="field">
            <label for="exp-motivo">¿Para qué los necesitas?</label>
            <textarea id="exp-motivo" v-model="exportando.motivo" class="input" rows="2" maxlength="200" placeholder="Por ejemplo: visita de la secretaría de salud" />
            <small class="muted">Queda en la auditoría como consulta de datos sensibles.</small>
          </div>
        </template>
        <p v-else class="muted nota">El paciente y el registro del médico salen enmascarados.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="exportando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || (exportando.completo && exportando.motivo.trim().length < 5)">Exportar</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.banner-norma {
  margin: 0 0 16px;
  border-color: var(--azul-fondo);
  background: var(--azul-fondo);
  color: var(--azul);
  font-size: 14px;
}

.filtros {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.buscador {
  width: min(100%, 380px);
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.sub-filtros {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  padding: 14px 16px 0;
}

.campo-corto {
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.sensible {
  margin: 4px 0 0;
  padding: 12px 14px;
  border-radius: var(--radio-campo);
  background: var(--fondo);
  color: var(--texto-secundario);
  font-size: 13px;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.form-dialogo {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-dialogo p {
  margin: 0;
}

.field .input {
  width: 100%;
}

.foto {
  max-width: 100%;
  border: 1px solid var(--borde);
  border-radius: var(--radio-campo);
}

.nota {
  margin: 0;
  font-size: 13px;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.rojo,
.sub.rojo {
  color: var(--rojo);
}

.sub.ambar {
  color: var(--ambar);
}

.anulado td {
  color: var(--texto-apagado);
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}
</style>
