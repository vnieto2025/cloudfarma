<script setup>
import { computed, onMounted, ref } from 'vue'
import { descargar, postData } from '@/services/api'
import { formatMoney, fechaCorta, nuevaClave } from '@/utils/format'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'

// Reporte SISMED (11-12, boceto 22, F4-01 bloque 4): los archivos de ventas y compras de medicamentos del periodo se arman con lo
// ya registrado (RN-SIS-01). Las validaciones dicen qué no entra y dónde se corrige; un documento se excluye a mano con motivo
// (RN-SIS-03). La estructura, la periodicidad y quién reporta están por verificar: el formato es una plantilla en Configuración.
const auth = useAuthStore()
const { busy, run, attempt, quiet } = useAction()

const ESTADOS = { correcto: ['verde', 'Correcto'], corregir: ['ambar', 'Corregir'], revisar: ['', 'Revisar'] }
const ESTADO_ARCHIVO = { pendiente: ['ambar', 'Pendiente'], generado: ['verde', 'Generado'], cambio: ['ambar', 'Cambió: generar de nuevo'] }

const desde = ref('')
const datos = ref(null)
const abierta = ref(null) // validación desplegada
const previa = ref(null)
const generando = ref(null) // { clave, confirmar }
const documentos = ref(null) // { tipo, q, lista }
const excluyendo = ref(null) // { documento, tipo, accion, motivo }

const puedeGenerar = computed(() => auth.can('sismed.generar'))
const periodo = computed(() => datos.value?.periodo)

async function cargar() {
  const r = await quiet(() => postData('/sismed/resumen', desde.value ? { desde: desde.value } : {}))
  if (r) {
    datos.value = r
    desde.value = String(r.periodo.desde).slice(0, 10)
  }
}

function rango(p) {
  const d = new Date(`${String(p.desde).slice(0, 10)}T12:00:00`)
  const h = new Date(`${String(p.hasta).slice(0, 10)}T12:00:00`)
  return `${d.getDate()} al ${h.getDate()} de ${h.toLocaleDateString('es-CO', { month: 'long' })}`
}

function enlace(v, f) {
  if (f.producto_id) return { name: 'productos', query: { p: f.producto_id } }
  if (f.documento_id && v.clave === 'sin_proveedor') return { name: 'compras', query: { c: f.documento_id } }
  return null
}

async function verPrevia(tipo = 'ventas') {
  const r = await attempt(() => postData('/sismed/vista_previa', { desde: desde.value, tipo }))
  if (r) previa.value = r
}

function celdas(linea) {
  return linea.split(previa.value.separador === '\t' ? '\t' : previa.value.separador)
}

async function generar(confirmar = false) {
  const g = generando.value || { clave: nuevaClave() }
  generando.value = g
  try {
    await run(() => postData('/sismed/generar', { desde: desde.value, ...(confirmar ? { con_observaciones: true } : {}) },
                             { headers: { 'Idempotency-Key': confirmar ? `${g.clave}-c` : g.clave } }),
              { success: `Archivos de ${periodo.value.etiqueta.toLowerCase()} generados.` })
    generando.value = null
    await cargar()
  } catch (error) {
    if (error.data?.codigo === 'hay_observaciones') generando.value = { ...g, confirmar: error.data.observaciones }
    else generando.value = null
  }
}

async function bajar(archivo) {
  await attempt(() => descargar('/sismed/descargar', { archivo_id: archivo.id }))
}

async function abrirDocumentos(tipo = 'venta', soloExcluidos = false) {
  documentos.value = { tipo, q: '', soloExcluidos, lista: null }
  await buscarDocumentos()
}

async function buscarDocumentos() {
  const d = documentos.value
  const r = await quiet(() => postData('/sismed/documentos', { desde: desde.value, tipo: d.tipo, ...(d.q ? { q: d.q } : {}),
                                                                ...(d.soloExcluidos ? { solo_excluidos: true } : {}) }))
  if (r) d.lista = r
}

async function excluir() {
  const x = excluyendo.value
  const ok = await attempt(() => postData('/sismed/excluir', { documento_tipo: x.tipo, documento_id: x.documento.documento_id, accion: x.accion,
                                                               motivo: x.motivo }),
                           { success: x.accion === 'excluir' ? 'Documento excluido del reporte.' : 'Documento incluido de nuevo.' })
  if (ok === undefined) return
  excluyendo.value = null
  await Promise.all([buscarDocumentos(), cargar()])
}

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Farmacia" titulo="Reporte SISMED" subtitulo="Archivos de ventas y compras de medicamentos para el reporte de precios">
      <button class="btn btn-secundario" type="button" :disabled="busy || !datos" @click="verPrevia()">Vista previa</button>
      <button v-if="puedeGenerar" class="btn" type="button" :disabled="busy || !periodo?.terminado" @click="generar()">Generar archivos</button>
    </PageHeader>

    <p class="aviso banner-norma" role="note">
      La estructura de los archivos, la periodicidad y quién debe reportar se confirmarán con la norma vigente (por verificar). El formato
      se ajusta en Configuración → Empresa sin cambiar el programa.
    </p>

    <template v-if="datos">
      <div class="filtros">
        <label class="campo-corto">Periodo
          <select v-model="desde" class="input" aria-label="Periodo" @change="cargar">
            <option v-for="p in datos.periodos" :key="String(p.desde)" :value="String(p.desde).slice(0, 10)">{{ p.etiqueta }}{{ p.terminado ? '' : ' (en curso)' }}</option>
          </select>
        </label>
      </div>

      <div class="kpis">
        <KpiCard etiqueta="Periodo seleccionado" :valor="periodo.etiqueta" :detalle="periodo.terminado ? rango(periodo) : 'En curso: se genera cuando termine'"
                 :tono="periodo.terminado ? '' : 'ambar'" />
        <KpiCard etiqueta="Registros de venta" :valor="datos.indicadores.lineas_venta.toLocaleString('es-CO')"
                 :detalle="`Medicamentos · ${datos.indicadores.ventas.toLocaleString('es-CO')} ventas`" />
        <KpiCard etiqueta="Registros de compra" :valor="datos.indicadores.lineas_compra.toLocaleString('es-CO')"
                 :detalle="`Medicamentos · ${datos.indicadores.compras.toLocaleString('es-CO')} facturas`" />
        <KpiCard etiqueta="Con observaciones" :valor="String(datos.indicadores.observaciones)" :tono="datos.indicadores.observaciones ? 'ambar' : 'verde'"
                 :detalle="datos.indicadores.observaciones ? 'Revisar antes de generar' : 'Todo listo para generar'" />
      </div>

      <div class="dos-columnas">
        <section class="tarjeta tarjeta-tabla" aria-labelledby="t-valid">
          <h2 id="t-valid" class="titulo-tabla">Validaciones antes de generar</h2>
          <div class="tabla-envoltura">
            <table class="tabla">
              <thead><tr><th>Validación</th><th>Detalle</th><th class="num">Registros</th><th>Estado</th><th>Acción</th></tr></thead>
              <tbody>
                <template v-for="v in datos.validaciones" :key="v.clave">
                  <tr>
                    <td class="fuerte">{{ v.nombre }}</td>
                    <td>{{ v.detalle }}</td>
                    <td class="num">{{ v.registros }}</td>
                    <td><span class="badge" :class="ESTADOS[v.estado][0]">{{ ESTADOS[v.estado][1] }}</span></td>
                    <td>
                      <button v-if="v.clave === 'excluidas'" class="enlace" type="button" @click="abrirDocumentos('venta', v.registros > 0)">
                        {{ v.registros ? 'Ver documentos' : 'Excluir un documento' }}</button>
                      <button v-else-if="v.registros" class="enlace" type="button" :aria-expanded="abierta === v.clave"
                              @click="abierta = abierta === v.clave ? null : v.clave">{{ v.accion }}</button>
                      <span v-else class="muted">—</span>
                    </td>
                  </tr>
                  <tr v-if="abierta === v.clave" class="detalle">
                    <td colspan="5">
                      <ul class="filas-detalle">
                        <li v-for="(f, i) in v.filas" :key="i">
                          <RouterLink v-if="enlace(v, f)" :to="enlace(v, f)">{{ f.producto || f.documento }}</RouterLink>
                          <span v-else>{{ f.producto || f.documento }}</span>
                          <small v-if="f.maximo" class="muted">{{ f.presentacion }} · cobrado {{ formatMoney(f.precio) }}, máximo {{ formatMoney(f.maximo) }} · {{ f.documento }}</small>
                          <small v-else-if="f.proveedor" class="muted">{{ f.proveedor }}</small>
                        </li>
                      </ul>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <div class="pie-tabla">
            <button class="enlace" type="button" @click="abrirDocumentos('venta')">Excluir una venta</button>
            <button class="enlace" type="button" @click="abrirDocumentos('compra')">Excluir una compra</button>
          </div>
        </section>

        <aside class="tarjeta" aria-labelledby="t-hist">
          <h2 id="t-hist">Historial de reportes</h2>
          <ul v-if="datos.historial.length" class="filas">
            <li v-for="h in datos.historial.slice(0, 8)" :key="h.id">
              <span>{{ h.etiqueta }} · {{ h.tipo === 'ventas' ? 'Ventas' : 'Compras' }}<small class="sub">{{ h.registros }} registros · huella {{ h.huella.slice(0, 10) }}</small></span>
              <button class="badge verde boton-badge" type="button" :aria-label="`Descargar ${h.nombre}`" @click="bajar(h)">
                Generado {{ fechaCorta(h.creado_en) }} · {{ h.usuario.split(' ')[0] }}</button>
            </li>
          </ul>
          <p v-else class="vacio">Aún no se ha generado ningún reporte.</p>
          <p class="etiqueta-seccion separado">Archivos de {{ periodo.etiqueta.toLowerCase() }}</p>
          <ul class="filas">
            <li v-for="a in datos.archivos" :key="a.tipo">
              <span>{{ a.nombre }}<small class="sub">{{ a.registros }} registros</small></span>
              <button v-if="a.ultimo" class="badge boton-badge" :class="ESTADO_ARCHIVO[a.estado][0]" type="button" @click="bajar(a.ultimo)">
                {{ ESTADO_ARCHIVO[a.estado][1] }}</button>
              <span v-else class="badge" :class="ESTADO_ARCHIVO[a.estado][0]">{{ ESTADO_ARCHIVO[a.estado][1] }}</span>
            </li>
          </ul>
          <p class="nota muted">CloudFarma arma los archivos con las ventas y compras ya registradas; nadie tiene que digitarlos de nuevo.</p>
        </aside>
      </div>
    </template>
    <p v-else class="muted">Cargando…</p>

    <!-- ===== Vista previa ===== -->
    <AppModal :open="Boolean(previa)" :title="previa ? `Vista previa · ${previa.nombre}` : 'Vista previa'" width="64rem" @close="previa = null">
      <div v-if="previa" class="form-dialogo">
        <div class="chips" role="tablist" aria-label="Archivo">
          <button v-for="t in ['ventas', 'compras']" :key="t" class="chip" :class="{ activo: previa.tipo === t }" type="button" role="tab"
                  :aria-selected="previa.tipo === t" @click="verPrevia(t)">{{ t === 'ventas' ? 'Ventas' : 'Compras' }}</button>
        </div>
        <p class="muted pequeno">{{ previa.registros }} registros · huella {{ previa.huella.slice(0, 16) }}. Se muestran los primeros 50.</p>
        <div class="tabla-envoltura">
          <table v-if="previa.lineas.length > 1" class="tabla">
            <thead><tr><th v-for="c in celdas(previa.lineas[0])" :key="c">{{ c }}</th></tr></thead>
            <tbody><tr v-for="(l, i) in previa.lineas.slice(1)" :key="i"><td v-for="(c, j) in celdas(l)" :key="j">{{ c }}</td></tr></tbody>
          </table>
          <p v-else class="vacio">Sin registros en el periodo.</p>
        </div>
      </div>
    </AppModal>

    <!-- ===== Confirmar con observaciones ===== -->
    <AppModal :open="Boolean(generando?.confirmar)" title="Generar con observaciones" width="30rem" @close="generando = null">
      <div v-if="generando?.confirmar" class="form-dialogo">
        <p>Hay {{ generando.confirmar }} observaciones. Lo que no tiene CUM, presentación del CUM o proveedor válido no entra en los archivos.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="generando = null">Corregir primero</button>
          <button class="btn" type="button" :disabled="busy" @click="generar(true)">Generar así</button>
        </div>
      </div>
    </AppModal>

    <!-- ===== Documentos para excluir ===== -->
    <AppModal :open="Boolean(documentos)" :title="documentos?.tipo === 'compra' ? 'Compras del periodo' : 'Ventas del periodo'" width="48rem" @close="documentos = null">
      <div v-if="documentos" class="form-dialogo">
        <div class="buscar">
          <input v-model="documentos.q" class="input" type="search" aria-label="Buscar documento" placeholder="Número o medicamento" @keyup.enter="buscarDocumentos">
          <label class="check"><input v-model="documentos.soloExcluidos" type="checkbox" @change="buscarDocumentos"> Solo excluidos</label>
          <button class="btn btn-secundario btn-sm" type="button" @click="buscarDocumentos">Buscar</button>
        </div>
        <div class="tabla-envoltura">
          <table v-if="documentos.lista?.documentos.length" class="tabla">
            <thead><tr><th>Documento</th><th>Fecha</th><th>Medicamentos</th><th class="num">Valor</th><th /></tr></thead>
            <tbody>
              <tr v-for="d in documentos.lista.documentos" :key="d.documento_id">
                <td>{{ d.documento }}<small v-if="d.proveedor" class="sub">{{ d.proveedor }}</small></td>
                <td class="nowrap">{{ fechaCorta(d.fecha) }}</td>
                <td>{{ d.productos.join(', ') }}<small v-if="d.exclusion" class="sub ambar-texto">Excluido: {{ d.exclusion.motivo }} ({{ d.exclusion.por }})</small></td>
                <td class="num">{{ formatMoney(d.valor) }}</td>
                <td>
                  <button v-if="puedeGenerar" class="btn btn-secundario btn-sm" type="button" :aria-label="`${d.exclusion ? 'Incluir' : 'Excluir'} ${d.documento}`"
                          @click="excluyendo = { documento: d, tipo: documentos.tipo, accion: d.exclusion ? 'incluir' : 'excluir', motivo: '' }">
                    {{ d.exclusion ? 'Incluir' : 'Excluir' }}</button>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-else-if="documentos.lista" class="vacio">Sin documentos con medicamentos en el periodo.</p>
        </div>
      </div>
    </AppModal>

    <AppModal :open="Boolean(excluyendo)" :title="excluyendo?.accion === 'incluir' ? 'Incluir en el reporte' : 'Excluir del reporte'" width="28rem" @close="excluyendo = null">
      <form v-if="excluyendo" class="form-dialogo" @submit.prevent="excluir">
        <p>{{ excluyendo.documento.documento }} · {{ formatMoney(excluyendo.documento.valor) }}. Queda con tu nombre y el motivo; se puede revertir.</p>
        <div class="field">
          <label for="excl-motivo">Motivo</label>
          <input id="excl-motivo" v-model="excluyendo.motivo" class="input" minlength="5" maxlength="200" required placeholder="Ej.: venta de prueba al instalar la caja">
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="excluyendo = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || excluyendo.motivo.trim().length < 5">{{ excluyendo.accion === 'incluir' ? 'Incluir' : 'Excluir' }}</button>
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
  margin-bottom: 16px;
}

.campo-corto {
  display: inline-flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--texto-secundario);
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.dos-columnas {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 16px;
  align-items: start;
}

h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.titulo-tabla {
  padding: 16px 18px 10px;
}

.fuerte {
  font-weight: 600;
}

.detalle td {
  background: var(--superficie-suave);
}

.filas-detalle {
  margin: 0;
  padding: 0;
  list-style: none;
}

.filas-detalle li {
  display: flex;
  gap: 8px;
  align-items: baseline;
  flex-wrap: wrap;
  padding: 4px 0;
}

.pie-tabla {
  display: flex;
  gap: 16px;
  padding: 12px 18px;
  border-top: 1px solid var(--divisor);
}

.filas {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.filas li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.boton-badge {
  border: 0;
  cursor: pointer;
}

.separado {
  margin-top: 18px;
}

.nota {
  margin: 14px 0 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--superficie-suave);
  font-size: 13px;
}

.vacio {
  margin: 10px 0 0;
  color: var(--texto-apagado);
  font-size: 14px;
}

.pequeno {
  margin: 0;
  font-size: 13px;
}

.form-dialogo {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.buscar {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}

.buscar .input {
  flex: 1;
  min-width: 200px;
}

.nowrap {
  white-space: nowrap;
}

.ambar-texto {
  color: var(--ambar);
}

@media (max-width: 1000px) {
  .dos-columnas {
    grid-template-columns: 1fr;
  }
}
</style>
