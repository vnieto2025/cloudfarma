<script setup>
import { computed, onMounted, ref } from 'vue'
import { descargar, postData } from '@/services/api'
import { nuevaClave } from '@/utils/format'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'

// Temperatura y humedad (11-11, boceto 21, F4-01 bloque 3): planilla del mes por área, tomas de hoy, gráficos de 14 días y la
// configuración del registro. Las tomas no se editan: una equivocada se anula con motivo y se registra la correcta. Fuera de
// rango, la toma pide la causa y la acción (RN-TEM-02). Pensada también para el celular: el botón «Registrar toma» va arriba.
const auth = useAuthStore()
const { busy, run, attempt, quiet } = useAction()

const TIPOS = { ambiente: 'Ambiente', nevera: 'Nevera', otra: 'Otra' }

const sedeId = ref(auth.usuario?.sedes?.[0]?.id || null)
const mes = ref('')
const areaFiltro = ref('')
const datos = ref(null)
const toma = ref(null) // formulario de registro
const detalle = ref(null) // { fila, hora, celda }
const anulando = ref(null) // { toma, motivo }
const areaForm = ref(null)

const puedeRegistrar = computed(() => auth.can('temperatura.registrar'))
const puedeConfigurar = computed(() => auth.can('temperatura.configurar'))
const areasActivas = computed(() => (datos.value?.areas || []).filter((a) => a.activo))
const hoy = computed(() => datos.value?.hoy)

function horaLegible(hora) {
  const [h, m] = hora.split(':').map(Number)
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'a. m.' : 'p. m.'}`
}

function grados(n) {
  return n == null ? '' : `${Number(n).toFixed(1).replace('.', ',')} °C`
}

function diaCorto(valor) {
  return new Date(`${String(valor).slice(0, 10)}T12:00:00`).toLocaleDateString('es-CO', { weekday: 'short', day: 'numeric', month: 'short' }).replace(/\./g, '')
}

// Columnas de la planilla: las horas de las áreas que se muestran, con el nombre del primer horario que la usa
const columnas = computed(() => {
  const areas = areaFiltro.value ? (datos.value?.areas || []).filter((a) => a.id === areaFiltro.value) : areasActivas.value
  const nombres = new Map()
  for (const a of areas) for (const h of a.horarios) if (!nombres.has(h.hora)) nombres.set(h.hora, h.nombre)
  for (const f of datos.value?.filas || []) for (const h of Object.keys(f.celdas)) if (!nombres.has(h)) nombres.set(h, 'Toma')
  return [...nombres.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([hora, nombre]) => ({ hora, nombre }))
})

const kpiHoy = computed(() => {
  const h = hoy.value
  if (!h) return null
  let detalleHoy = 'Completas'
  if (h.pendientes.length) {
    const p = h.pendientes[0]
    detalleHoy = h.pendientes.length === 1 ? `Pendiente la de ${horaLegible(p.hora)} en ${p.area}` : `${h.pendientes.length} tomas pendientes`
  } else if (h.siguiente) detalleHoy = `Siguiente: ${h.siguiente.texto} · ${h.siguiente.area}`
  return { valor: `${h.hechas} de ${h.del_dia}`, detalle: detalleHoy, tono: h.pendientes.length ? 'ambar' : 'verde' }
})

async function cargar() {
  const r = await quiet(() => postData('/temperatura/planilla', { sede_id: sedeId.value, ...(mes.value ? { mes: mes.value } : {}),
                                                                    ...(areaFiltro.value ? { area_id: areaFiltro.value } : {}) }))
  if (r) {
    datos.value = r
    if (!mes.value) mes.value = r.mes
  }
}

// ---------- Gráficos (barras en SVG, sin librerías) ----------

const ALTO = 120
function escala(g) {
  const valores = g.dias.map((d) => d.valor).filter((v) => v != null)
  const bajo = Math.min(g.min, ...valores) - 2
  const alto = Math.max(g.max, ...valores) + 2
  return { bajo, alto, y: (v) => ALTO - ((v - bajo) / (alto - bajo)) * ALTO }
}

function barras(g) {
  const e = escala(g)
  const ancho = 100 / g.dias.length
  return {
    banda: { y: e.y(g.max), alto: e.y(g.min) - e.y(g.max) },
    barras: g.dias.map((d, i) => ({ ...d, x: i * ancho + ancho * 0.18, ancho: ancho * 0.64, centro: i * ancho + ancho / 2,
                                    y: d.valor == null ? ALTO : e.y(d.valor), dia: new Date(`${String(d.fecha).slice(0, 10)}T12:00:00`).getDate() })),
  }
}

function resumenGrafico(g) {
  const fuera = g.dias.filter((d) => d.fuera).length
  return `${g.area}: últimos 14 días, rango ${grados(g.min)} a ${grados(g.max)}. ${fuera ? `${fuera} ${fuera === 1 ? 'día' : 'días'} fuera de rango.` : 'Todos los días en rango.'}`
}

// ---------- Registrar toma ----------

function abrirToma(area = null, hora = null, fecha = null) {
  const a = area || areasActivas.value[0]
  if (!a) return
  const pendiente = hoy.value?.pendientes.find((p) => p.area_id === a.id)
  toma.value = { area_id: a.id, fecha: fecha || datos.value.fecha_hoy, momento: hora || pendiente?.hora || a.horarios[0].hora,
                 temperatura: '', humedad: '', novedad_causa: '', novedad_accion: '', pedirNovedad: false, clave: nuevaClave() }
}

const areaToma = computed(() => datos.value?.areas.find((a) => a.id === toma.value?.area_id))

function numero(texto) {
  const n = Number(String(texto).replace(',', '.'))
  return String(texto).trim() === '' || Number.isNaN(n) ? null : n
}

// Se avisa mientras se escribe; el servidor decide
const fueraDeRango = computed(() => {
  const a = areaToma.value
  if (!a || !toma.value) return false
  const t = numero(toma.value.temperatura)
  const h = numero(toma.value.humedad)
  return (t != null && (t < a.temperatura_min || t > a.temperatura_max)) ||
    (a.humedad_min != null && h != null && (h < a.humedad_min || h > a.humedad_max))
})

function cambiarArea() {
  const a = areaToma.value
  if (a && !a.horarios.some((h) => h.hora === toma.value.momento)) toma.value.momento = a.horarios[0].hora
}

async function registrar() {
  const t = toma.value
  const cuerpo = { area_id: t.area_id, fecha: t.fecha, momento: t.momento, temperatura: t.temperatura,
                   ...(areaToma.value?.humedad_min != null ? { humedad: t.humedad } : {}),
                   ...(fueraDeRango.value || t.pedirNovedad ? { novedad_causa: t.novedad_causa, novedad_accion: t.novedad_accion } : {}) }
  try {
    await run(() => postData('/temperatura/registrar', cuerpo, { headers: { 'Idempotency-Key': t.clave } }),
              { success: (r) => (r.fuera_de_rango ? 'Toma fuera de rango registrada con su novedad.' : 'Toma registrada.') })
    toma.value = null
    await cargar()
  } catch (error) {
    if (error.data?.codigo === 'falta_novedad') {
      t.pedirNovedad = true
      t.clave = nuevaClave()
    } else if (error.data?.codigo !== 'toma_repetida') t.clave = nuevaClave()
  }
}

// ---------- Detalle y anulación ----------

function abrirCelda(fila, hora) {
  const celda = fila.celdas[hora]
  if (!celda) return
  if (!celda.toma && celda.estado !== 'futura' && !celda.anuladas.length) {
    if (puedeRegistrar.value) abrirToma(datos.value.areas.find((a) => a.id === fila.area_id), hora, String(fila.fecha).slice(0, 10))
    return
  }
  detalle.value = { fila, hora, celda }
}

async function anular() {
  const a = anulando.value
  const ok = await attempt(() => postData('/temperatura/anular', { toma_id: a.toma.id, motivo: a.motivo }), { success: 'Toma anulada. Registra la correcta.' })
  if (ok === undefined) return
  const fila = detalle.value?.fila
  const hora = detalle.value?.hora
  anulando.value = null
  detalle.value = null
  await cargar()
  if (fila && puedeRegistrar.value) abrirToma(datos.value.areas.find((x) => x.id === fila.area_id), hora, String(fila.fecha).slice(0, 10))
}

// ---------- Áreas ----------

function abrirArea(a = null) {
  areaForm.value = a
    ? { area_id: a.id, nombre: a.nombre, tipo: a.tipo, temperatura_min: String(a.temperatura_min).replace('.', ','),
        temperatura_max: String(a.temperatura_max).replace('.', ','), humedad_min: a.humedad_min ?? '', humedad_max: a.humedad_max ?? '',
        horarios: a.horarios.map((h) => ({ ...h })), activo: a.activo }
    : { nombre: '', tipo: 'ambiente', temperatura_min: '', temperatura_max: '', humedad_min: '', humedad_max: '',
        horarios: [{ hora: '08:00', nombre: 'Mañana' }, { hora: '12:00', nombre: 'Mediodía' }, { hora: '16:00', nombre: 'Tarde' }], activo: true }
}

async function guardarArea() {
  const f = areaForm.value
  const cuerpo = { ...f, sede_id: sedeId.value, humedad_min: f.humedad_min === '' ? null : f.humedad_min, humedad_max: f.humedad_max === '' ? null : f.humedad_max }
  if (!cuerpo.area_id) delete cuerpo.area_id
  const ok = await attempt(() => postData('/temperatura/guardar_area', cuerpo), { success: 'Área guardada.' })
  if (ok === undefined) return
  areaForm.value = null
  await cargar()
}

async function sugeridas() {
  const ok = await attempt(() => postData('/temperatura/sugeridas', { sede_id: sedeId.value }), { success: 'Áreas creadas: revisa los rangos con el regente.' })
  if (ok !== undefined) await cargar()
}

async function exportar(formato) {
  await attempt(() => descargar('/temperatura/exportar', { sede_id: sedeId.value, formato, ...(mes.value ? { mes: mes.value } : {}),
                                                            ...(areaFiltro.value ? { area_id: areaFiltro.value } : {}) }))
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Farmacia" titulo="Temperatura y humedad" :subtitulo="datos ? `Planilla de ${datos.mes_nombre.toLowerCase()} · ${datos.sede.nombre}` : 'Planilla del mes'">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button v-if="datos?.areas.length" class="btn btn-secundario" type="button" :disabled="busy" @click="exportar('pdf')">Descargar planilla PDF</button>
      <button v-if="datos?.areas.length" class="btn btn-secundario" type="button" :disabled="busy" @click="exportar('xlsx')">Excel</button>
      <button v-if="puedeRegistrar && areasActivas.length" class="btn" type="button" @click="abrirToma()">Registrar toma</button>
    </PageHeader>

    <template v-if="datos">
      <section v-if="!datos.areas.length" class="tarjeta vacia">
        <h2>Aún no hay áreas de registro en {{ datos.sede.nombre }}</h2>
        <p class="muted">Cada área (ambiente, nevera...) tiene su rango y sus horarios de toma. Puedes empezar con las sugeridas: ambiente de
          15 a 30 °C y humedad de 35 a 70 %, y nevera de 2 a 8 °C. Revisa los rangos con el regente (por verificar).</p>
        <div v-if="puedeConfigurar" class="acciones">
          <button class="btn" type="button" :disabled="busy" @click="sugeridas">Crear áreas sugeridas</button>
          <button class="btn btn-secundario" type="button" @click="abrirArea()">Agregar un área</button>
        </div>
        <p v-else class="muted">Pídele a quien configura el registro que cree las áreas.</p>
      </section>

      <template v-else>
        <div class="kpis">
          <KpiCard etiqueta="Tomas de hoy" :valor="kpiHoy.valor" :detalle="kpiHoy.detalle" :tono="kpiHoy.tono" />
          <KpiCard etiqueta="Fuera de rango este mes" :valor="String(datos.indicadores.fuera_mes)" :tono="datos.indicadores.fuera_mes ? 'rojo' : 'verde'"
                   :detalle="datos.indicadores.fuera_mes ? 'Cada una con su causa y acción' : 'Todas las tomas en rango'" />
          <KpiCard v-if="hoy.nevera" :etiqueta="`${hoy.nevera.area} ahora`" :valor="hoy.nevera.texto || '—'" :tono="hoy.nevera.fuera ? 'rojo' : 'verde'"
                   :detalle="hoy.nevera.texto ? `Rango ${hoy.nevera.rango} · ${hoy.nevera.hora}` : 'Sin tomas aún'" />
          <KpiCard etiqueta="Cumplimiento del mes" :valor="datos.indicadores.cumplimiento == null ? '—' : `${datos.indicadores.cumplimiento} %`"
                   :tono="datos.indicadores.cumplimiento == null || datos.indicadores.cumplimiento >= 95 ? 'verde' : 'ambar'"
                   :detalle="`${datos.indicadores.hechas_mes} de ${datos.indicadores.esperadas_mes} tomas a su hora`" />
        </div>

        <div v-if="datos.graficos.length" class="graficos">
          <section v-for="g in datos.graficos" :key="g.area" class="tarjeta grafico" :aria-label="`${g.area}, últimos 14 días`">
            <div class="cabeza">
              <h2>{{ g.area }} · últimos 14 días</h2>
              <span class="muted pequeno">Rango {{ grados(g.min) }} a {{ grados(g.max) }}</span>
            </div>
            <svg class="barras" :viewBox="`0 -16 100 ${ALTO + 30}`" preserveAspectRatio="none" role="img" :aria-label="resumenGrafico(g)">
              <rect class="banda" x="0" :y="barras(g).banda.y" width="100" :height="barras(g).banda.alto" />
              <g v-for="b in barras(g).barras" :key="String(b.fecha)">
                <title>{{ diaCorto(b.fecha) }}: {{ b.valor == null ? 'sin tomas' : grados(b.valor) }}{{ b.fuera ? ' · fuera de rango' : '' }}</title>
                <rect v-if="b.valor != null" class="barra" :class="{ fuera: b.fuera }" :x="b.x" :y="b.y" :width="b.ancho" :height="ALTO - b.y" rx="0.8" />
              </g>
            </svg>
            <div class="etiquetas" aria-hidden="true">
              <span v-for="b in barras(g).barras" :key="String(b.fecha)" :class="{ fuera: b.fuera }">
                <strong>{{ b.valor == null ? '·' : String(b.valor).replace('.', ',') }}</strong>{{ b.dia }}
              </span>
            </div>
          </section>
        </div>

        <div class="dos-columnas">
          <section class="tarjeta tarjeta-tabla" aria-label="Planilla">
            <div class="sub-filtros">
              <label class="campo-corto">Mes <input v-model="mes" class="input" type="month" aria-label="Mes" @change="cargar"></label>
              <label class="campo-corto">Área
                <select v-model="areaFiltro" class="input" aria-label="Área" @change="cargar">
                  <option value="">Todas</option>
                  <option v-for="a in datos.areas" :key="a.id" :value="a.id">{{ a.nombre }}{{ a.activo ? '' : ' (inactiva)' }}</option>
                </select>
              </label>
            </div>
            <div class="tabla-envoltura">
              <table v-if="datos.filas.length" class="tabla planilla">
                <thead>
                  <tr>
                    <th>Fecha</th><th>Área</th>
                    <th v-for="c in columnas" :key="c.hora">{{ c.nombre }}<small class="sub">{{ horaLegible(c.hora) }}</small></th>
                    <th>Responsable</th><th>Novedad</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="f in datos.filas" :key="`${f.fecha}-${f.area_id}`">
                    <td class="nowrap">{{ diaCorto(f.fecha) }}</td>
                    <td>{{ f.area }}</td>
                    <td v-for="c in columnas" :key="c.hora" class="celda">
                      <template v-if="f.celdas[c.hora]">
                        <button v-if="f.celdas[c.hora].toma" class="valor" :class="{ fuera: f.celdas[c.hora].estado === 'fuera' }" type="button"
                                :aria-label="`${f.area} ${c.nombre}: ${f.celdas[c.hora].toma.temperatura_texto}. Ver detalle`" @click="abrirCelda(f, c.hora)">
                          {{ f.celdas[c.hora].toma.temperatura_texto }}<small v-if="f.celdas[c.hora].toma.humedad != null" class="sub">{{ f.celdas[c.hora].toma.humedad }} %</small>
                        </button>
                        <button v-else-if="f.celdas[c.hora].estado === 'pendiente'" class="badge ambar boton-badge" type="button" :disabled="!puedeRegistrar"
                                :aria-label="`Registrar la toma de ${c.nombre.toLowerCase()} en ${f.area}`" @click="abrirCelda(f, c.hora)">Pendiente</button>
                        <span v-else class="muted">—</span>
                        <button v-if="f.celdas[c.hora].anuladas.length" class="anulada" type="button" @click="detalle = { fila: f, hora: c.hora, celda: f.celdas[c.hora] }">
                          {{ f.celdas[c.hora].anuladas.length }} anulada{{ f.celdas[c.hora].anuladas.length === 1 ? '' : 's' }}</button>
                      </template>
                      <span v-else class="muted">—</span>
                    </td>
                    <td>{{ f.responsables.join(', ') }}</td>
                    <td class="novedad">{{ f.novedad }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-else class="vacio">Sin tomas en {{ datos.mes_nombre.toLowerCase() }}.</p>
            </div>
          </section>

          <aside class="tarjeta config" aria-labelledby="t-config">
            <div class="cabeza">
              <h2 id="t-config">Configuración del registro</h2>
              <button v-if="puedeConfigurar" class="enlace" type="button" @click="abrirArea()">Agregar área</button>
            </div>
            <ul class="areas">
              <li v-for="a in datos.areas" :key="a.id" :class="{ inactiva: !a.activo }">
                <div>
                  <strong>{{ a.nombre }}</strong> <span class="badge" :class="a.tipo === 'nevera' ? 'azul' : ''">{{ a.tipo_nombre }}</span>
                  <span v-if="!a.activo" class="badge">Inactiva</span>
                  <small class="sub">{{ a.rango }}</small>
                  <small class="sub">Tomas: {{ a.horarios.map((h) => horaLegible(h.hora)).join(', ') }}</small>
                </div>
                <button v-if="puedeConfigurar" class="btn btn-secundario btn-sm" type="button" :aria-label="`Editar ${a.nombre}`" @click="abrirArea(a)">Editar</button>
              </li>
            </ul>
            <h3 class="subtitulo">Alertas</h3>
            <p class="muted pequeno">Si una toma no se registra {{ datos.margen }} minutos después de su hora, el tablero avisa hasta que se registre.
              Una toma fuera de rango pide la causa y la acción tomada.</p>
            <h3 class="subtitulo">Sensores</h3>
            <p class="muted pequeno">Por ahora las tomas son manuales. Cada toma guarda su origen para sumar sensores automáticos más adelante.</p>
            <p class="muted pequeno nota">Los rangos sugeridos son un punto de partida: confírmalos con el regente y las indicaciones de cada fabricante (por verificar).</p>
          </aside>
        </div>
      </template>
    </template>
    <p v-else class="muted">Cargando…</p>

    <!-- ===== Registrar toma ===== -->
    <AppModal :open="Boolean(toma)" title="Registrar toma" width="30rem" @close="toma = null">
      <form v-if="toma" class="form-dialogo" @submit.prevent="registrar">
        <div class="form-grid">
          <div class="field">
            <label for="toma-area">Área</label>
            <select id="toma-area" v-model="toma.area_id" class="input" @change="cambiarArea">
              <option v-for="a in areasActivas" :key="a.id" :value="a.id">{{ a.nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="toma-hora">Toma</label>
            <select id="toma-hora" v-model="toma.momento" class="input">
              <option v-for="h in areaToma?.horarios || []" :key="h.hora" :value="h.hora">{{ h.nombre }} · {{ horaLegible(h.hora) }}</option>
            </select>
          </div>
          <div class="field">
            <label for="toma-fecha">Fecha</label>
            <input id="toma-fecha" v-model="toma.fecha" class="input" type="date" :max="datos.fecha_hoy" required>
          </div>
          <div class="field">
            <label for="toma-temp">Temperatura (°C)</label>
            <input id="toma-temp" v-model="toma.temperatura" class="input" inputmode="decimal" autocomplete="off" required placeholder="Ej.: 4,5">
          </div>
          <div v-if="areaToma?.humedad_min != null" class="field">
            <label for="toma-hum">Humedad (%)</label>
            <input id="toma-hum" v-model="toma.humedad" class="input" inputmode="numeric" autocomplete="off" required placeholder="Ej.: 55">
          </div>
        </div>
        <p class="muted pequeno">Rango de {{ areaToma?.nombre }}: {{ areaToma?.rango }}</p>
        <template v-if="fueraDeRango || toma.pedirNovedad">
          <p class="error-form" role="alert">Fuera de rango: registra qué pasó y qué se hizo.</p>
          <div class="field">
            <label for="toma-causa">Causa</label>
            <textarea id="toma-causa" v-model="toma.novedad_causa" class="input" rows="2" maxlength="300" required placeholder="Ej.: la puerta de la nevera quedó abierta" />
          </div>
          <div class="field">
            <label for="toma-accion">Acción tomada</label>
            <textarea id="toma-accion" v-model="toma.novedad_accion" class="input" rows="2" maxlength="300" required placeholder="Ej.: se cerró y se volvió a medir a los 30 minutos" />
          </div>
        </template>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="toma = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Registrar</button>
        </div>
      </form>
    </AppModal>

    <!-- ===== Detalle de una toma ===== -->
    <AppModal :open="Boolean(detalle)" :title="detalle ? `${detalle.fila.area} · ${diaCorto(detalle.fila.fecha)} · ${horaLegible(detalle.hora)}` : 'Toma'"
              width="30rem" @close="detalle = null">
      <div v-if="detalle" class="form-dialogo">
        <dl v-if="detalle.celda.toma" class="lista-datos">
          <dt>Temperatura</dt><dd>{{ detalle.celda.toma.temperatura_texto }}</dd>
          <template v-if="detalle.celda.toma.humedad != null"><dt>Humedad</dt><dd>{{ detalle.celda.toma.humedad }} %</dd></template>
          <dt>Rango vigente</dt><dd>{{ detalle.celda.toma.rango }}</dd>
          <dt>Registró</dt><dd>{{ detalle.celda.toma.usuario }}</dd>
          <template v-if="detalle.celda.toma.fuera_de_rango">
            <dt>Causa</dt><dd>{{ detalle.celda.toma.novedad_causa }}</dd>
            <dt>Acción</dt><dd>{{ detalle.celda.toma.novedad_accion }}</dd>
          </template>
        </dl>
        <div v-for="a in detalle.celda.anuladas" :key="a.id" class="anulacion">
          <strong>Anulada: {{ a.temperatura_texto }}</strong>
          <small class="sub">Registró {{ a.usuario }} · anuló {{ a.anulada.por }}: {{ a.anulada.motivo }}</small>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="detalle = null">Cerrar</button>
          <button v-if="puedeRegistrar && detalle.celda.toma" class="btn" type="button" @click="anulando = { toma: detalle.celda.toma, motivo: '' }">Anular toma</button>
        </div>
      </div>
    </AppModal>

    <AppModal :open="Boolean(anulando)" title="Anular toma" width="28rem" @close="anulando = null">
      <form v-if="anulando" class="form-dialogo" @submit.prevent="anular">
        <p>La toma no se borra: queda en la planilla como anulada, con el motivo. Después registra la correcta.</p>
        <div class="field">
          <label for="anular-motivo">Motivo</label>
          <input id="anular-motivo" v-model="anulando.motivo" class="input" minlength="5" maxlength="200" required placeholder="Ej.: se anotó en el área equivocada">
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anulando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || anulando.motivo.trim().length < 5">Anular</button>
        </div>
      </form>
    </AppModal>

    <!-- ===== Área ===== -->
    <AppModal :open="Boolean(areaForm)" :title="areaForm?.area_id ? `Editar ${areaForm.nombre}` : 'Nueva área'" width="34rem" @close="areaForm = null">
      <form v-if="areaForm" class="form-dialogo" @submit.prevent="guardarArea">
        <div class="form-grid">
          <div class="field">
            <label for="area-nombre">Nombre</label>
            <input id="area-nombre" v-model="areaForm.nombre" class="input" maxlength="40" required>
          </div>
          <div class="field">
            <label for="area-tipo">Tipo</label>
            <select id="area-tipo" v-model="areaForm.tipo" class="input">
              <option v-for="(nombre, clave) in TIPOS" :key="clave" :value="clave">{{ nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="area-tmin">Temperatura mínima (°C)</label>
            <input id="area-tmin" v-model="areaForm.temperatura_min" class="input" inputmode="decimal" required>
          </div>
          <div class="field">
            <label for="area-tmax">Temperatura máxima (°C)</label>
            <input id="area-tmax" v-model="areaForm.temperatura_max" class="input" inputmode="decimal" required>
          </div>
          <div class="field">
            <label for="area-hmin">Humedad mínima (%)</label>
            <input id="area-hmin" v-model="areaForm.humedad_min" class="input" inputmode="numeric" placeholder="Opcional">
          </div>
          <div class="field">
            <label for="area-hmax">Humedad máxima (%)</label>
            <input id="area-hmax" v-model="areaForm.humedad_max" class="input" inputmode="numeric" placeholder="Opcional">
          </div>
        </div>
        <fieldset class="horarios">
          <legend>Horarios de las tomas</legend>
          <div v-for="(h, i) in areaForm.horarios" :key="i" class="horario">
            <input v-model="h.nombre" class="input" maxlength="30" required :aria-label="`Nombre de la toma ${i + 1}`">
            <input v-model="h.hora" class="input" type="time" required :aria-label="`Hora de la toma ${i + 1}`">
            <button class="btn btn-secundario btn-sm" type="button" :disabled="areaForm.horarios.length === 1" :aria-label="`Quitar la toma ${i + 1}`"
                    @click="areaForm.horarios.splice(i, 1)">Quitar</button>
          </div>
          <button v-if="areaForm.horarios.length < 6" class="enlace" type="button" @click="areaForm.horarios.push({ hora: '18:00', nombre: 'Noche' })">Agregar toma</button>
        </fieldset>
        <label v-if="areaForm.area_id" class="check"><input v-model="areaForm.activo" type="checkbox"> Área activa</label>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="areaForm = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.graficos {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.cabeza {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

h2 {
  margin: 0;
  font: 600 16px var(--fuente-titulo);
}

.pequeno {
  margin: 6px 0 0;
  font-size: 13px;
}

.barras {
  display: block;
  width: 100%;
  height: 150px;
  margin-top: 10px;
}

.banda {
  fill: var(--verde-fondo);
}

.barra {
  fill: var(--marca);
}

.barra.fuera {
  fill: var(--rojo-texto);
}

.etiquetas {
  display: grid;
  grid-template-columns: repeat(14, 1fr);
  font-size: 10px;
  color: var(--texto-apagado);
  text-align: center;
}

.etiquetas strong {
  display: block;
  color: var(--texto);
  font-size: 10px;
  font-weight: 600;
}

.etiquetas .fuera strong {
  color: var(--rojo-texto);
}

.dos-columnas {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 16px;
  align-items: start;
}

.sub-filtros {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  padding: 14px 18px;
}

.campo-corto {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--texto-secundario);
}

.planilla th .sub,
.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 11px;
  font-weight: 400;
}

.nowrap {
  white-space: nowrap;
}

.celda .valor {
  padding: 0;
  border: 0;
  background: none;
  color: var(--texto);
  font: 600 13px var(--fuente);
  text-align: left;
  cursor: pointer;
}

.celda .valor.fuera {
  color: var(--rojo-texto);
}

.boton-badge {
  border: 0;
  cursor: pointer;
}

.anulada {
  display: block;
  padding: 0;
  border: 0;
  background: none;
  color: var(--texto-apagado);
  font-size: 11px;
  text-decoration: line-through;
  cursor: pointer;
}

.novedad {
  min-width: 180px;
  font-size: 12px;
}

.config .areas {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.config .areas li {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.config .inactiva {
  opacity: 0.6;
}

.subtitulo {
  margin: 16px 0 0;
  font-size: 14px;
  font-weight: 600;
}

.nota {
  padding-top: 8px;
  border-top: 1px solid var(--divisor);
}

.vacia .acciones {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 12px;
}

.form-dialogo {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.horarios {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 12px;
  border: 1px solid var(--borde);
  border-radius: var(--radio-campo);
}

.horarios legend {
  padding: 0 4px;
  font-size: 13px;
  font-weight: 600;
}

.horario {
  display: grid;
  grid-template-columns: 1fr 120px auto;
  gap: 8px;
}

.anulacion {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--superficie-suave);
  font-size: 13px;
}

@media (max-width: 900px) {
  .dos-columnas {
    grid-template-columns: 1fr;
  }
}
</style>
