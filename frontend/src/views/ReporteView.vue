<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { descargar, postData } from '@/services/api'
import { formatMoney, formatFechaHora } from '@/utils/format'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import ProductoBuscador from '@/components/ProductoBuscador.vue'

// Un reporte del catálogo (F4-01 tarea 5.2): filtros que declara el reporte, indicadores, tabla con totales y exportación a Excel
// y PDF con las mismas filas. Las columnas de costo no llegan sin ver.costos; sin reportes.todos el usuario ve solo lo suyo.
const route = useRoute()
const { busy, attempt, quiet } = useAction()

const catalogo = ref(null)
const resultado = ref(null)
const f = ref(null)
const error = ref('')

const reporte = computed(() => catalogo.value?.reportes.find((r) => r.clave === route.params.clave) || null)
const grupo = computed(() => catalogo.value?.grupos.find((g) => g.clave === reporte.value?.grupo)?.nombre || '')
const tiene = (filtro) => reporte.value?.filtros.includes(filtro)
const favorito = computed(() => (catalogo.value?.favoritos || []).includes(route.params.clave))

function iso(fecha) {
  const d = new Date(fecha)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function hoy() {
  return new Date(`${String(catalogo.value.defecto.hasta).slice(0, 10)}T12:00:00`)
}

const ATAJOS = [
  ['Hoy', () => [hoy(), hoy()]],
  ['7 días', () => { const h = hoy(); const d = new Date(h); d.setDate(d.getDate() - 6); return [d, h] }],
  ['30 días', () => { const h = hoy(); const d = new Date(h); d.setDate(d.getDate() - 29); return [d, h] }],
  ['Este mes', () => { const h = hoy(); return [new Date(h.getFullYear(), h.getMonth(), 1), h] }],
  ['Mes pasado', () => { const h = hoy(); return [new Date(h.getFullYear(), h.getMonth() - 1, 1), new Date(h.getFullYear(), h.getMonth(), 0)] }],
]

function iniciar() {
  const r = reporte.value
  if (!r) return
  f.value = {
    desde: String(catalogo.value.defecto.desde).slice(0, 10), hasta: String(catalogo.value.defecto.hasta).slice(0, 10),
    sede_id: '', usuario_id: '', producto: null,
    agrupar: r.agrupar?.defecto, orden: r.orden?.defecto, dias: r.dias?.defecto, limite: r.limite?.defecto,
  }
}

function cuerpo() {
  const r = reporte.value
  const x = f.value
  return {
    clave: r.clave,
    ...(tiene('fechas') ? { desde: x.desde, hasta: x.hasta } : {}),
    ...(x.sede_id ? { sede_id: x.sede_id } : {}),
    ...(tiene('usuario') && x.usuario_id ? { usuario_id: x.usuario_id } : {}),
    ...(tiene('producto') && x.producto ? { producto_id: x.producto.id } : {}),
    ...(r.agrupar ? { agrupar: x.agrupar } : {}), ...(r.orden ? { orden: x.orden } : {}),
    ...(r.dias ? { dias: x.dias } : {}), ...(r.limite ? { limite: x.limite } : {}),
  }
}

async function ver() {
  error.value = ''
  const r = await attempt(() => postData('/reportes/ejecutar', cuerpo()))
  if (r) resultado.value = r
}

function atajo(fn) {
  const [d, h] = fn()
  f.value.desde = iso(d)
  f.value.hasta = iso(h)
  ver()
}

async function exportar(formato) {
  await attempt(() => descargar('/reportes/exportar', { ...cuerpo(), formato }))
}

async function estrella() {
  const res = await attempt(() => postData('/reportes/favorito', { clave: route.params.clave, favorito: !favorito.value }))
  if (res) catalogo.value.favoritos = res.favoritos
}

const NUMERICOS = new Set(['entero', 'decimal', 'dinero', 'porcentaje'])

function celda(valor, tipo) {
  if (valor === null || valor === undefined || valor === '') return '—'
  if (tipo === 'dinero') {
    if (!Number.isInteger(Number(valor))) {
      return `${valor < 0 ? '−' : ''}$${Math.abs(Number(valor)).toLocaleString('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    }
    return formatMoney(valor)
  }
  if (tipo === 'entero') return Number(valor).toLocaleString('es-CO')
  if (tipo === 'decimal') return Number(valor).toLocaleString('es-CO', { maximumFractionDigits: 2 })
  if (tipo === 'porcentaje') return `${Number(valor).toLocaleString('es-CO', { maximumFractionDigits: 1 })} %`
  if (tipo === 'fecha') {
    return new Date(`${String(valor).slice(0, 10)}T12:00:00`).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
  }
  if (tipo === 'fecha_hora') return formatFechaHora(valor)
  return valor
}

function valorResumen(item) {
  return celda(item.valor, item.tipo)
}

async function cargar() {
  resultado.value = null
  if (!catalogo.value) catalogo.value = await quiet(() => postData('/reportes/catalogo'))
  if (!catalogo.value) return
  iniciar()
  if (reporte.value && !reporte.value.ruta) await ver()
}

watch(() => route.params.clave, cargar)
onMounted(cargar)
</script>

<template>
  <div>
    <router-link class="volver enlace" :to="{ name: 'reportes' }">← Todos los reportes</router-link>
    <template v-if="catalogo && !reporte">
      <PageHeader contexto="Reportes" titulo="Reporte no disponible" />
      <p class="tarjeta vacio">Ese reporte no existe o tu rol no tiene el permiso para verlo.</p>
    </template>

    <template v-else-if="reporte && f">
      <PageHeader :contexto="`Reportes · ${grupo}`" :titulo="reporte.nombre" :subtitulo="resultado?.descripcion || reporte.descripcion">
        <button class="btn btn-secundario" type="button" :aria-pressed="favorito" @click="estrella">{{ favorito ? '★ En favoritos' : '☆ Favorito' }}</button>
        <template v-if="catalogo.puede_exportar">
          <button class="btn btn-secundario" type="button" :disabled="busy || !resultado" @click="exportar('pdf')">PDF</button>
          <button class="btn" type="button" :disabled="busy || !resultado" @click="exportar('xlsx')">Exportar a Excel</button>
        </template>
      </PageHeader>

      <form class="tarjeta filtros" aria-label="Filtros del reporte" @submit.prevent="ver">
        <div v-if="tiene('fechas')" class="atajos" role="group" aria-label="Rango rápido">
          <button v-for="[nombre, fn] in ATAJOS" :key="nombre" class="chip" type="button" @click="atajo(fn)">{{ nombre }}</button>
        </div>
        <div class="campos">
          <template v-if="tiene('fechas')">
            <label class="campo">Desde<input v-model="f.desde" class="input" type="date" required></label>
            <label class="campo">Hasta<input v-model="f.hasta" class="input" type="date" required></label>
          </template>
          <label v-if="catalogo.sedes.length > 1" class="campo">Sede
            <select v-model="f.sede_id" class="input">
              <option value="">Todas mis sedes</option>
              <option v-for="s in catalogo.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
            </select>
          </label>
          <label v-if="tiene('usuario') && catalogo.todos_los_usuarios" class="campo">Usuario
            <select v-model="f.usuario_id" class="input">
              <option value="">Todos</option>
              <option v-for="u in catalogo.usuarios" :key="u.id" :value="u.id">{{ u.nombre }}</option>
            </select>
          </label>
          <label v-if="reporte.agrupar" class="campo">Agrupar por
            <select v-model="f.agrupar" class="input">
              <option v-for="o in reporte.agrupar.opciones" :key="o.valor" :value="o.valor">{{ o.nombre }}</option>
            </select>
          </label>
          <label v-if="reporte.orden" class="campo">Orden
            <select v-model="f.orden" class="input">
              <option v-for="o in reporte.orden.opciones" :key="o.valor" :value="o.valor">{{ o.nombre }}</option>
            </select>
          </label>
          <label v-if="reporte.dias" class="campo">{{ reporte.clave === 'vencimientos' ? 'Vencen en' : 'Sin ventas en' }}
            <select v-model="f.dias" class="input">
              <option v-for="o in reporte.dias.opciones" :key="o.valor" :value="o.valor">{{ o.nombre }}</option>
            </select>
          </label>
          <label v-if="reporte.limite" class="campo">Mostrar
            <select v-model="f.limite" class="input">
              <option v-for="o in reporte.limite.opciones" :key="o.valor" :value="o.valor">Los primeros {{ o.nombre }}</option>
            </select>
          </label>
          <div v-if="tiene('producto')" class="campo producto">
            <div v-if="f.producto" class="elegido">
              <span class="etiqueta-campo">Producto</span>
              <span class="badge">{{ f.producto.nombre }}
                <button class="quitar" type="button" :aria-label="`Quitar el filtro ${f.producto.nombre}`" @click="f.producto = null; ver()">×</button>
              </span>
            </div>
            <ProductoBuscador v-else id="reporte-producto" etiqueta="Producto (opcional)" @elegido="(p) => { f.producto = p; ver() }" />
          </div>
          <button class="btn aplicar" type="submit" :disabled="busy">Ver reporte</button>
        </div>
        <p v-if="tiene('usuario') && !catalogo.todos_los_usuarios" class="muted pequeno">Ves solo tus propias ventas y turnos.</p>
      </form>

      <div v-if="resultado?.resumen?.length" class="kpis">
        <KpiCard v-for="item in resultado.resumen" :key="item.titulo" :etiqueta="item.titulo" :valor="valorResumen(item)" :detalle="item.nota || ''" />
      </div>

      <section v-if="resultado" class="tarjeta tarjeta-tabla" :aria-label="reporte.nombre">
        <p v-if="resultado.truncado" class="aviso">Se muestran las primeras {{ resultado.limite.toLocaleString('es-CO') }} filas. Acota los filtros para ver el resto.</p>
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead>
              <tr><th v-for="c in resultado.columnas" :key="c.clave" scope="col" :class="{ num: NUMERICOS.has(c.tipo) }">{{ c.titulo }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="(fila, i) in resultado.filas" :key="i">
                <td v-for="c in resultado.columnas" :key="c.clave" :class="{ num: NUMERICOS.has(c.tipo), negativo: NUMERICOS.has(c.tipo) && fila[c.clave] < 0 }">
                  {{ celda(fila[c.clave], c.tipo) }}
                </td>
              </tr>
              <tr v-if="!resultado.filas.length"><td :colspan="resultado.columnas.length" class="vacio">Sin datos para estos filtros.</td></tr>
            </tbody>
            <tfoot v-if="resultado.totales">
              <tr>
                <td v-for="(c, i) in resultado.columnas" :key="c.clave" :class="{ num: NUMERICOS.has(c.tipo) }">
                  {{ i === 0 ? 'Total' : (resultado.totales[c.clave] === null || resultado.totales[c.clave] === undefined ? '' : celda(resultado.totales[c.clave], c.tipo)) }}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="pie muted">{{ resultado.filas.length.toLocaleString('es-CO') }} {{ resultado.filas.length === 1 ? 'fila' : 'filas' }} · {{ resultado.milisegundos }} ms</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.volver {
  display: inline-block;
  margin-bottom: 8px;
  font-size: 14px;
}

.filtros {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 16px;
  padding: 14px 18px;
}

.atajos {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.campos {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
}

.campo {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 150px;
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.producto {
  flex: 1 1 260px;
}

.elegido {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.etiqueta-campo {
  font-size: 13px;
}

.quitar {
  margin-left: 6px;
  border: 0;
  background: none;
  font-size: 15px;
  cursor: pointer;
}

.pequeno {
  margin: 0;
  font-size: 13px;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.negativo {
  color: var(--rojo-texto);
}

tfoot td {
  border-top: 2px solid var(--borde-oscuro);
  font-weight: 700;
}

.vacio {
  padding: 18px;
  color: var(--texto-apagado);
}

.aviso {
  margin: 12px 18px 0;
}

.pie {
  margin: 0;
  padding: 10px 18px;
  border-top: 1px solid var(--divisor);
  font-size: 12px;
}

@media (max-width: 700px) {
  .campo {
    flex: 1 1 140px;
  }

  .aplicar {
    width: 100%;
  }
}
</style>
