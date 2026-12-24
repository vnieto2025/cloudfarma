<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { descargar, postData } from '@/services/api'
import { nuevaClave } from '@/utils/format'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'

// Medicamentos controlados (11-10, boceto 20, F4-01 bloques 1 y 2): dispensaciones con el paciente y el registro del médico
// enmascarados, libro de movimientos por grupo con su cierre por periodo, saldos contra el conteo físico (RN-CTR-05) y directorio
// de médicos prescriptores. Ver la fórmula completa o su foto es ver un dato sensible: solo con ver.datos_sensibles, y cada
// consulta queda en la auditoría.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, run, attempt, quiet } = useAction()

const PESTANAS = [['dispensaciones', 'Dispensaciones'], ['libro', 'Libro de movimientos'], ['saldos', 'Saldos por producto'], ['medicos', 'Médicos prescriptores']]
const ESTADOS_PERIODO = { en_curso: 'en curso', por_cerrar: 'por cerrar', cerrado: 'cerrado', sin_libro: 'sin libro' }
const ESTADOS_SALDO = { coincide: ['verde', 'Coincide'], diferencia: ['rojo', 'Diferencia'], conteo_vencido: ['ambar', 'Conteo vencido'], sin_conteo: ['', 'Sin conteo'] }
const ESTADOS_MEDICO = [['activos', 'Activos'], ['inactivos', 'Inactivos'], ['todos', 'Todos']]

const pestana = computed(() => (PESTANAS.some(([p]) => p === route.query.t) ? route.query.t : 'dispensaciones'))
const sedeId = ref(auth.usuario?.sedes?.[0]?.id || null)
const q = ref('')
const grupo = ref(route.query.grupo || 'controlados')
const desde = ref('')
const hasta = ref('')
const resumen = ref(null)
const lista = ref(null)
const medicos = ref(null)
const estadoMedico = ref('activos')
const medicoForm = ref(null)
const detalle = ref(null) // { fila, formulas, foto }
const exportando = ref(null) // { tipo: dispensaciones | libro, formato, completo, motivo }
const libro = ref(null)
const periodo = ref('') // desde del periodo del libro ('' = el abierto)
const libroProducto = ref('')
const saldos = ref(null)
const panel = ref(null) // libro del producto elegido en Dispensaciones (boceto 20)
const panelProducto = ref(null)
const cerrando = ref(null) // { periodo, nota }

const puedeEditar = computed(() => auth.can('controlados.editar'))
const puedeExportar = computed(() => auth.can('controlados.exportar'))
const puedeRegistrarEntrada = computed(() => auth.can('compras.registrar'))
const puedeContar = computed(() => auth.can('inventario.contar'))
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

function conSigno(n, unidad) {
  return n > 0 ? `+${unidades(n, unidad)}` : n < 0 ? `−${unidades(-n, unidad)}` : unidades(0, unidad)
}

function diaCorto(valor) {
  return new Date(valor).toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }).replace('.', '')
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

async function cargarLibro() {
  libro.value = await quiet(() => postData('/controlado/libro', { sede_id: sedeId.value, grupo: grupo.value,
    ...(periodo.value ? { desde: periodo.value } : {}), ...(libroProducto.value ? { producto_id: libroProducto.value } : {}) }))
}

async function cargarSaldos() {
  saldos.value = await quiet(() => postData('/controlado/saldos', { sede_id: sedeId.value, grupo: grupo.value }))
}

async function cargarPanel() {
  if (!panelProducto.value) {
    panel.value = null
    return
  }
  const r = await quiet(() => postData('/controlado/libro', { sede_id: sedeId.value, grupo: grupo.value, producto_id: panelProducto.value, detalle: false }))
  panel.value = r ? { periodo: r.periodo, producto: r.productos[0] || null } : null
}

const CARGAS = { dispensaciones: () => cargarLista(), libro: () => cargarLibro(), saldos: () => cargarSaldos(), medicos: () => cargarMedicos() }

async function cargar() {
  await Promise.all([cargarResumen(), CARGAS[pestana.value]()])
}

function irA(p) {
  router.replace({ query: { ...route.query, t: p } })
}

let espera
watch(q, () => {
  clearTimeout(espera)
  espera = setTimeout(() => (pestana.value === 'medicos' ? cargarMedicos() : cargarLista()), 300)
})
watch([desde, hasta], cargarLista)
watch(grupo, () => {
  periodo.value = ''
  libroProducto.value = ''
  panelProducto.value = null
  CARGAS[pestana.value]()
})
watch([periodo, libroProducto], cargarLibro)
watch(estadoMedico, cargarMedicos)
watch(pestana, () => { q.value = ''; cargar() })
// El panel muestra el libro del primer producto de la lista, o del que se elija
watch(lista, (l) => {
  const productos = (l?.dispensaciones || []).map((d) => d.producto_id)
  if (!productos.includes(panelProducto.value)) panelProducto.value = productos[0] || null
})
watch(panelProducto, cargarPanel)

function verLibro(productoId = null) {
  libroProducto.value = productoId || ''
  irA('libro')
}

// ---------- Detalle de la fórmula (dato sensible) ----------

async function verFormula(fila) {
  if (!veSensibles.value) return
  const formulas = await attempt(() => postData('/formula/de_venta', { venta_id: fila.venta_id }))
  if (!formulas?.length) return
  detalle.value = { fila, formula: formulas.find((f) => f.id === fila.formula_id) || formulas.find((f) => f.lineas.some((l) => l.producto_id === fila.producto_id)) || formulas[0], foto: null }
}

// Cada línea del libro enlaza a su documento de origen
function enlaceDocumento(m) {
  if (m.documento_tipo === 'compra' && auth.can('compras.ver')) return { name: 'compras', query: { c: m.documento_id } }
  return null
}

function abreFormula(m) {
  return m.documento_tipo === 'venta' && veSensibles.value && m.documento.startsWith('Fórmula')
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

// ---------- Cierre del libro y conteo ----------

async function cerrarPeriodo() {
  const c = cerrando.value
  const r = await attempt(() => postData('/controlado/cerrar_libro', { sede_id: sedeId.value, grupo: grupo.value, desde: c.periodo.desde,
    ...(c.nota.trim() ? { nota: c.nota.trim() } : {}) }, { headers: { 'Idempotency-Key': c.clave } }), { success: (d) => `Libro de ${c.periodo.etiqueta.toLowerCase()} cerrado: ${plural(d.productos, 'producto', 'productos')}.` })
  if (r === undefined) return
  cerrando.value = null
  periodo.value = c.periodo.desde
  await cargarLibro()
}

async function contar(u) {
  const r = await attempt(() => postData('/conteo/abrir', { ubicacion_id: u.id }))
  if (r) router.push({ name: 'conteo', params: { id: r.conteo_id } })
}

async function registrarEntrada() {
  // Una entrada de controlados es una compra: se abre el borrador y la ubicación se valida al recibir (RN-CTR-02)
  const b = await attempt(() => postData('/compra/guardar', { sede_id: sedeId.value, datos: { fecha_factura: new Date().toLocaleDateString('en-CA'), forma_pago: 'contado', lineas: [] } }))
  if (b) router.push({ name: 'compras', query: { b: b.id } })
}

// ---------- Exportar ----------

function abrirExportar() {
  exportando.value = { tipo: pestana.value === 'libro' ? 'libro' : 'dispensaciones', formato: pestana.value === 'libro' ? 'pdf' : 'xlsx', completo: false, motivo: '' }
}

async function exportar() {
  const e = exportando.value
  try {
    if (e.tipo === 'libro') {
      await run(() => descargar('/controlado/exportar_libro', { sede_id: sedeId.value, grupo: grupo.value, formato: e.formato,
        ...(periodo.value || libro.value?.periodo ? { desde: periodo.value || libro.value.periodo.desde } : {}),
        ...(libroProducto.value ? { producto_id: libroProducto.value } : {}) }), { success: 'Libro exportado.' })
    } else {
      await run(() => descargar('/controlado/exportar', { ...filtros(), formato: e.formato,
        ...(e.completo ? { completo: true, motivo: e.motivo.trim() } : {}) }), { success: 'Dispensaciones exportadas.' })
    }
    exportando.value = null
  } catch {
    // el aviso ya se mostró; el diálogo queda abierto con lo escrito
  }
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Farmacia" titulo="Medicamentos controlados" subtitulo="Registro de cada dispensación, libro de movimientos y médicos prescriptores">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button v-if="puedeExportar && (pestana === 'dispensaciones' || pestana === 'libro')" class="btn btn-secundario" type="button"
              @click="abrirExportar">{{ pestana === 'libro' ? 'Exportar libro' : 'Exportar' }}</button>
      <button v-if="puedeRegistrarEntrada" class="btn" type="button" :disabled="busy" @click="registrarEntrada">Registrar entrada</button>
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
      <KpiCard etiqueta="Diferencias en conteo" :valor="String(resumen.conteo.productos)" :tono="resumen.conteo.productos ? 'rojo' : 'verde'"
               :detalle="resumen.conteo.ultimo_conteo ? `Último conteo ${diaCorto(resumen.conteo.ultimo_conteo)}` : 'Sin conteos aún'" />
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
                  <button class="enlace producto" type="button" :aria-pressed="panelProducto === d.producto_id" :aria-label="`Ver el libro de ${d.producto}`"
                          @click="panelProducto = d.producto_id">{{ d.producto }}</button>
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
        <template v-if="panel?.producto">
          <h2 id="t-panel">Libro · {{ panel.producto.producto }}</h2>
          <p class="etiqueta-seccion">{{ panel.periodo.etiqueta }}</p>
          <ul class="lista-datos">
            <li><span>Saldo inicial</span><strong>{{ unidades(panel.producto.inicial, panel.producto.unidad) }}</strong></li>
            <li><span>Entradas</span><strong>{{ conSigno(panel.producto.entradas, panel.producto.unidad) }}</strong></li>
            <li><span>Dispensaciones</span><strong>{{ conSigno(-panel.producto.dispensaciones, panel.producto.unidad) }}</strong></li>
            <li v-if="panel.producto.salidas > panel.producto.dispensaciones"><span>Otras salidas</span>
              <strong>{{ conSigno(panel.producto.dispensaciones - panel.producto.salidas, panel.producto.unidad) }}</strong></li>
            <li><span>Saldo en sistema</span><strong>{{ unidades(panel.producto.final, panel.producto.unidad) }}</strong></li>
            <li><span>{{ panel.producto.conteo ? `Conteo físico ${diaCorto(panel.producto.conteo.fecha)}` : 'Conteo físico' }}</span>
              <span v-if="!panel.producto.conteo" class="badge">Sin conteo</span>
              <span v-else-if="panel.producto.conteo.diferencia" class="badge rojo">Diferencia {{ conSigno(panel.producto.conteo.diferencia, panel.producto.unidad) }}</span>
              <span v-else class="badge verde">Coincide</span></li>
          </ul>
        </template>
        <h2 v-else id="t-panel">Control especial</h2>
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
          <button v-if="puedeEditar" class="btn btn-secundario" type="button" @click="abrirMedico()">Agregar médico</button>
          <button class="btn" type="button" @click="verLibro(panel?.producto?.producto_id)">Ver libro completo</button>
        </div>
      </aside>
    </div>

    <!-- ===== Libro de movimientos ===== -->
    <section v-else-if="pestana === 'libro'" class="tarjeta tarjeta-tabla" aria-label="Libro de movimientos">
      <div class="sub-filtros">
        <label class="campo-corto">Libro
          <select v-model="grupo" class="input" aria-label="Libro">
            <option v-for="g in resumen?.grupos || [{ clave: 'controlados', nombre: 'Controlados' }]" :key="g.clave" :value="g.clave">{{ g.nombre }}</option>
          </select>
        </label>
        <label class="campo-corto">Periodo
          <select v-model="periodo" class="input" aria-label="Periodo">
            <option value="">{{ libro?.periodos.find((p) => p.estado !== 'cerrado')?.etiqueta || 'Actual' }} · abierto</option>
            <option v-for="p in (libro?.periodos || []).filter((x) => x.estado !== 'en_curso')" :key="p.desde" :value="p.desde">{{ p.etiqueta }} · {{ ESTADOS_PERIODO[p.estado] }}</option>
          </select>
        </label>
        <label class="campo-corto">Medicamento
          <select v-model="libroProducto" class="input" aria-label="Medicamento">
            <option value="">Todos</option>
            <option v-for="p in libro?.todos || libro?.productos || []" :key="p.producto_id" :value="p.producto_id">{{ p.producto }}</option>
          </select>
        </label>
      </div>
      <div v-if="libro" class="estado-periodo" :class="libro.periodo.estado" role="status">
        <template v-if="libro.periodo.estado === 'cerrado'">
          <strong>{{ libro.periodo.etiqueta }}: cerrado</strong>
          <span>el {{ diaCorto(libro.periodo.cierre.cerrado_en) }} por {{ libro.periodo.cierre.cerrado_por }} · huella {{ libro.periodo.cierre.huella.slice(0, 12) }}</span>
          <span v-if="libro.integro === false" class="rojo">El kardex ya no coincide con lo cerrado: revisa la auditoría.</span>
          <span v-if="libro.periodo.cierre.nota" class="muted">«{{ libro.periodo.cierre.nota }}»</span>
        </template>
        <template v-else-if="libro.periodo.estado === 'por_cerrar'">
          <strong>{{ libro.periodo.etiqueta }}: terminó y está por cerrar</strong>
          <span>Al cerrarlo, los saldos quedan firmados y no cambian; lo que llegue después con fecha de este periodo entra en el siguiente, con nota.</span>
          <button v-if="puedeEditar && libro.periodo.puede_cerrar" class="btn" type="button"
                  @click="cerrando = { periodo: libro.periodo, nota: '', clave: nuevaClave() }">Cerrar {{ libro.periodo.etiqueta.toLowerCase() }}</button>
          <span v-else-if="!libro.periodo.puede_cerrar" class="muted">Cierra primero los periodos anteriores.</span>
        </template>
        <template v-else-if="libro.periodo.estado === 'en_curso'">
          <strong>{{ libro.periodo.etiqueta }}: en curso</strong>
          <span>Se cierra cuando termine el periodo{{ libro.periodos.some((p) => p.estado === 'por_cerrar') ? '. Hay periodos anteriores por cerrar: elígelos en «Periodo».' : '.' }}</span>
        </template>
        <template v-else>
          <strong>{{ libro.periodo.etiqueta }}</strong><span>Anterior al primer cierre del libro.</span>
        </template>
      </div>
      <div v-if="libro?.productos.length" class="libro">
        <article v-for="p in libro.productos" :key="p.producto_id" class="libro-producto" :aria-label="`Libro de ${p.producto}`">
          <header>
            <h3>{{ p.producto }}</h3>
            <ul class="saldos-producto">
              <li>Saldo inicial <strong>{{ unidades(p.inicial, p.unidad) }}</strong></li>
              <li>Entradas <strong>{{ conSigno(p.entradas, p.unidad) }}</strong></li>
              <li>Salidas <strong>{{ conSigno(-p.salidas, p.unidad) }}</strong></li>
              <li>Saldo <strong>{{ unidades(p.final, p.unidad) }}</strong></li>
            </ul>
            <RouterLink v-if="auth.can('inventario.ver')" class="enlace" :to="{ name: 'kardex', params: { id: p.producto_id } }">Kardex</RouterLink>
          </header>
          <div class="tabla-envoltura">
            <table class="tabla">
              <thead>
                <tr><th>Fecha</th><th>Concepto</th><th>Documento</th><th>Detalle</th><th>Lote</th><th class="num">Entrada</th><th class="num">Salida</th><th class="num">Saldo</th><th>Registró</th></tr>
              </thead>
              <tbody>
                <tr v-for="m in p.movimientos" :key="m.id">
                  <td class="nowrap">{{ fecha(m.fecha).dia }}<small class="sub">{{ fecha(m.fecha).hora }}</small></td>
                  <td>{{ m.concepto }}</td>
                  <td>
                    <RouterLink v-if="enlaceDocumento(m)" class="enlace" :to="enlaceDocumento(m)">{{ m.documento }}</RouterLink>
                    <button v-else-if="abreFormula(m)" class="enlace" type="button" @click="verFormula({ venta_id: m.documento_id, producto_id: p.producto_id })">{{ m.documento }}</button>
                    <span v-else>{{ m.documento || '—' }}</span>
                  </td>
                  <td>{{ m.detalle || '—' }}<small v-if="m.nota" class="sub ambar">{{ m.nota }}</small></td>
                  <td>{{ m.lote }}</td>
                  <td class="num">{{ m.entrada || '' }}</td>
                  <td class="num">{{ m.salida || '' }}</td>
                  <td class="num"><strong>{{ m.saldo }}</strong></td>
                  <td>{{ m.usuario || '—' }}</td>
                </tr>
                <tr v-if="!p.movimientos.length"><td colspan="9" class="muted">Sin movimientos en el periodo.</td></tr>
              </tbody>
            </table>
          </div>
        </article>
      </div>
      <p v-else class="vacio">{{ !libro ? 'Cargando…' : `No hay movimientos de ${grupoActual.nombre.toLowerCase()} en ${libro.periodo.etiqueta.toLowerCase()}.` }}</p>
    </section>

    <!-- ===== Saldos por producto ===== -->
    <section v-else-if="pestana === 'saldos'" class="tarjeta tarjeta-tabla" aria-label="Saldos por producto">
      <div class="sub-filtros">
        <label class="campo-corto">Libro
          <select v-model="grupo" class="input" aria-label="Libro">
            <option v-for="g in resumen?.grupos || [{ clave: 'controlados', nombre: 'Controlados' }]" :key="g.clave" :value="g.clave">{{ g.nombre }}</option>
          </select>
        </label>
        <p v-if="saldos" class="muted nota">Conteo físico cada {{ saldos.conteo_dias }} días ·
          {{ saldos.ultimo_cierre ? `último cierre del libro: ${saldos.ultimo_cierre.etiqueta.toLowerCase()}` : 'el libro aún no tiene cierres' }}</p>
        <div v-if="puedeContar && saldos?.ubicaciones_control.length" class="acciones derecha">
          <button v-for="u in saldos.ubicaciones_control" :key="u.id" class="btn btn-secundario" type="button" :disabled="busy" @click="contar(u)">Contar {{ u.nombre }}</button>
        </div>
      </div>
      <div class="tabla-envoltura">
        <table v-if="saldos?.productos.length" class="tabla">
          <thead>
            <tr><th>Medicamento</th><th class="num">Saldo en sistema</th><th>Último conteo</th><th class="num">Contado</th><th class="num">Diferencia</th><th>Estado</th><th><span class="visually-hidden">Libro</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="p in saldos.productos" :key="p.producto_id">
              <td><strong>{{ p.producto }}</strong><small v-if="p.fuera_de_control" class="sub rojo">{{ unidades(p.fuera_de_control, p.unidad) }} fuera de control especial</small></td>
              <td class="num">{{ unidades(p.sistema, p.unidad) }}</td>
              <td>{{ p.conteo ? `${diaCorto(p.conteo.fecha)} · ${p.conteo.ubicacion}` : '—' }}<small v-if="p.conteo?.motivo" class="sub">«{{ p.conteo.motivo }}»</small></td>
              <td class="num">{{ p.conteo ? p.conteo.contado : '—' }}</td>
              <td class="num" :class="{ rojo: p.conteo?.diferencia }">{{ p.conteo ? (p.conteo.diferencia > 0 ? `+${p.conteo.diferencia}` : p.conteo.diferencia) : '—' }}</td>
              <td><span class="badge" :class="ESTADOS_SALDO[p.estado][0]">{{ ESTADOS_SALDO[p.estado][1] }}</span>
                <small v-if="p.estado === 'conteo_vencido'" class="sub">Hace {{ p.dias_conteo }} días</small></td>
              <td><button class="enlace" type="button" :aria-label="`Libro de ${p.producto}`" @click="verLibro(p.producto_id)">Libro</button></td>
            </tr>
          </tbody>
        </table>
        <p v-else class="vacio">{{ !saldos ? 'Cargando…' : `No hay productos en el libro de ${grupoActual.nombre.toLowerCase()}.` }}</p>
      </div>
    </section>

    <!-- ===== Médicos ===== -->
    <section v-else class="tarjeta tarjeta-tabla" aria-label="Médicos prescriptores">
      <div class="sub-filtros">
        <div class="chips" role="group" aria-label="Estado">
          <button v-for="[valor, nombre] in ESTADOS_MEDICO" :key="valor" class="chip" :class="{ activo: estadoMedico === valor }" type="button"
                  :aria-pressed="estadoMedico === valor" @click="estadoMedico = valor">{{ nombre }}</button>
        </div>
        <button v-if="puedeEditar" class="btn derecha" type="button" @click="abrirMedico()">+ Agregar médico</button>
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
    <AppModal :open="Boolean(exportando)" :title="exportando?.tipo === 'libro' ? 'Exportar libro' : 'Exportar dispensaciones'" width="28rem" @close="exportando = null">
      <form v-if="exportando" class="form-dialogo" @submit.prevent="exportar">
        <p v-if="exportando.tipo === 'libro'">Libro de {{ grupoActual.nombre.toLowerCase() }} de {{ libro?.periodo.etiqueta.toLowerCase() }}{{ libroProducto ? ', solo el medicamento elegido' : '' }}.
          El formato (título, columnas y firma) se cambia en Configuración → Empresa mientras se verifica el oficial.</p>
        <p v-else>{{ grupoActual.nombre }} del periodo elegido, con los mismos filtros de la tabla.</p>
        <div class="chips" role="radiogroup" aria-label="Formato">
          <button v-for="[f, nombre] in [['xlsx', 'Excel'], ['pdf', 'PDF']]" :key="f" type="button" role="radio" class="chip"
                  :class="{ activo: exportando.formato === f }" :aria-checked="exportando.formato === f" @click="exportando.formato = f">{{ nombre }}</button>
        </div>
        <template v-if="veSensibles && exportando.tipo !== 'libro'">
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

    <!-- ===== Cerrar periodo del libro ===== -->
    <AppModal :open="Boolean(cerrando)" :title="`Cerrar ${cerrando?.periodo.etiqueta.toLowerCase() || ''}`" width="30rem" @close="cerrando = null">
      <form v-if="cerrando" class="form-dialogo" @submit.prevent="cerrarPeriodo">
        <p>Se guardan los saldos de cada medicamento del libro de {{ grupoActual.nombre.toLowerCase() }} con una huella del contenido.
          Un periodo cerrado ya no cambia: lo que se registre después con fecha de este periodo entra en el siguiente, con nota.</p>
        <div class="field">
          <label for="cierre-nota">Nota (opcional)</label>
          <input id="cierre-nota" v-model="cerrando.nota" class="input" maxlength="300" placeholder="Por ejemplo: revisado contra el conteo del 30">
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="cerrando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Cerrar periodo</button>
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

.derecha {
  margin-left: auto;
}

.enlace.producto {
  padding: 0;
  color: var(--texto);
  font-weight: 600;
  text-align: left;
}

.enlace.producto[aria-pressed='true'] {
  color: var(--verde);
}

.estado-periodo {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  margin: 14px 16px 0;
  padding: 12px 14px;
  border-radius: var(--radio-campo);
  background: var(--fondo);
  font-size: 14px;
}

.estado-periodo.cerrado {
  background: var(--verde-fondo);
}

.estado-periodo.por_cerrar {
  background: var(--ambar-fondo);
}

.estado-periodo .btn {
  margin-left: auto;
}

.libro {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 16px 0 4px;
}

.libro-producto header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px 18px;
  padding: 0 16px 8px;
}

.libro-producto h3 {
  margin: 0;
  font: 600 16px var(--fuente-titulo);
}

.saldos-producto {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--texto-secundario);
  font-size: 13px;
}

.saldos-producto strong {
  color: var(--texto);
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
