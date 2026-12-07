<script setup>
import { ref, computed, onMounted } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { useToastStore } from '@/stores/toast'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Configuración → Facturación (F2-00 §13): modos, proveedor, numeraciones con uso y vencimiento, tope de no obligados (Básico),
// documentos con problema y reenvío. El cambio de modo pide motivo y el código de verificación en dos pasos (§9).
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()
const toast = useToastStore()

const datos = ref(null)
const documentos = ref([])
const cambio = ref(null)
const nueva = ref(null)
const proveedor = ref({ conector: 'simulado', clave_api: '', comportamiento: 'validado' })
const sedes = ref([])

const DESCRIPCION = {
  basico: 'Comprobante de venta interno. No va a la DIAN. Para negocios no obligados a facturar.',
  pos_electronico: 'Tiquete POS electrónico hasta 5 UVT; factura electrónica por encima o si el cliente la pide.',
  factura_electronica: 'Factura electrónica en toda venta (a consumidor final si el cliente no se identifica).',
}
const TIPOS = [['tiquete_pos', 'Tiquete POS electrónico'], ['factura', 'Factura electrónica de venta'], ['nota_ajuste_pos', 'Nota de ajuste del documento equivalente'],
  ['nota_credito', 'Nota crédito electrónica'], ['comprobante_interno', 'Comprobante de venta (interno)'], ['devolucion_interna', 'Comprobante de devolución (interno)']]
const ESTADOS = { pendiente: 'Pendiente', error_temporal: 'Reintentando', contingencia: 'Contingencia', rechazado: 'Rechazado', enviado: 'Enviado' }

const puedeModo = computed(() => auth.can('facturacion.cambiar_modo'))
const puedeProveedor = computed(() => auth.can('facturacion.configurar'))
const puedeNumeraciones = computed(() => auth.can('facturacion.numeraciones'))
const puedeReenviar = computed(() => auth.can('facturacion.reenviar'))
const modoActual = computed(() => datos.value?.modos.find((m) => m.codigo === datos.value.modo))
const alertas = computed(() => datos.value?.alertas)

async function cargar() {
  datos.value = await quiet(() => postData('/facturacion/config'))
  documentos.value = (await quiet(() => postData('/facturacion/documentos'))) || []
  if (datos.value?.conector) proveedor.value.conector = datos.value.conector
}

async function guardarProveedor() {
  const { conector, ...credenciales } = proveedor.value
  const r = await attempt(() => postData('/facturacion/conector', { conector, credenciales }), { success: 'Proveedor guardado. Ahora pruebe la conexión.' })
  if (r !== undefined) {
    proveedor.value.clave_api = ''
    await cargar()
  }
}

async function probar() {
  if (await attempt(() => postData('/facturacion/probar'), { success: 'Conexión con el proveedor correcta.' }) !== undefined) await cargar()
}

function abrirCambio(modo) {
  cambio.value = { modo, motivo: '', codigo: '', acepta: false }
}

async function confirmarCambio() {
  const c = cambio.value
  const r = await attempt(() => postData('/facturacion/modo', { modo: c.modo.codigo, motivo: c.motivo, codigo: c.codigo, acepta_declaracion: c.acepta || null }),
    { success: `Modo cambiado a ${c.modo.nombre}.` })
  if (r !== undefined) {
    cambio.value = null
    await cargar()
  }
}

async function declarar() {
  if (await attempt(() => postData('/facturacion/declaracion', { acepta: true }), { success: 'Declaración registrada.' }) !== undefined) await cargar()
}

async function abrirNueva() {
  if (!sedes.value.length) sedes.value = (await quiet(() => postData('/sede/list'))) || []
  const hoy = new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })
  nueva.value = { sede_id: sedes.value[0]?.id, caja_id: '', tipo: 'tiquete_pos', prefijo: '', desde: 1, hasta: '', resolucion_numero: '',
    resolucion_fecha: '', vigente_desde: hoy, vigente_hasta: '' }
}

const cajasSede = computed(() => sedes.value.find((s) => s.id === nueva.value?.sede_id)?.cajas || [])
const nuevaInterna = computed(() => ['comprobante_interno', 'devolucion_interna'].includes(nueva.value?.tipo))

async function guardarNumeracion() {
  const n = { ...nueva.value }
  for (const k of ['caja_id', 'hasta', 'resolucion_numero', 'resolucion_fecha', 'vigente_desde', 'vigente_hasta']) if (n[k] === '') n[k] = null
  const r = await attempt(() => postData('/facturacion/numeracion_save', n), { success: 'Numeración guardada.' })
  if (r !== undefined) {
    nueva.value = null
    await cargar()
  }
}

async function cambiarEstado(n) {
  if (await attempt(() => postData('/facturacion/numeracion_estado', { numeracion_id: n.id, activo: !n.activo }),
    { success: n.activo ? 'Numeración desactivada.' : 'Numeración activada.' }) !== undefined) await cargar()
}

const RESULTADOS = {
  validado: 'Documento validado.', contingencia: 'El proveedor sigue sin responder: queda en contingencia.',
  rechazado: 'El documento fue rechazado otra vez.', error_temporal: 'El proveedor respondió con un error temporal: se reintenta solo.',
}

async function reenviar(d) {
  const r = await attempt(() => postData('/facturacion/reenviar', { documento_id: d.id }))
  if (r === undefined) return
  toast.show(RESULTADOS[r.estado] || 'Documento en cola de envío.', r.estado === 'validado' ? 'success' : 'error', r.estado === 'validado' ? 3500 : 0)
  await cargar()
}

function nombreModo(codigo) {
  return datos.value?.modos.find((m) => m.codigo === codigo)?.nombre || codigo || '—'
}

function fecha(valor) {
  return valor ? new Date(valor).toLocaleString('es-CO', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'America/Bogota' }) : '—'
}

onMounted(cargar)
</script>

<template>
  <div v-if="datos" class="facturacion">
    <section v-if="alertas && (alertas.contingencia.documentos || alertas.rechazados || alertas.rangos.length)" class="tarjeta alertas" role="alert">
      <p v-if="alertas.contingencia.documentos" :class="{ fuerte: alertas.contingencia.alarma }">
        <strong>{{ alertas.contingencia.documentos }} documento{{ alertas.contingencia.documentos !== 1 ? 's' : '' }} sin transmitir.</strong>
        <template v-if="alertas.contingencia.horas_restantes != null"> Quedan {{ Math.max(0, alertas.contingencia.horas_restantes) }} h de las {{ alertas.contingencia.horas }} para enviar el más antiguo.</template>
      </p>
      <p v-if="alertas.rechazados"><strong>{{ alertas.rechazados }} rechazado{{ alertas.rechazados !== 1 ? 's' : '' }}:</strong> revise la bandeja de documentos.</p>
      <p v-for="r in alertas.rangos" :key="r.numeracion"><strong>{{ r.numeracion }}:</strong> {{ r.alerta }}</p>
    </section>

    <section class="tarjeta" aria-labelledby="t-modos">
      <h2 id="t-modos">Modo de operación</h2>
      <p class="muted">Aplica a toda la empresa desde la siguiente venta. Los documentos anteriores no cambian.</p>
      <div class="modos">
        <article v-for="m in datos.modos" :key="m.codigo" class="modo" :class="{ actual: m.codigo === datos.modo }">
          <header><strong>{{ m.nombre }}</strong><span v-if="m.codigo === datos.modo" class="badge verde">Modo actual</span></header>
          <p class="muted">{{ DESCRIPCION[m.codigo] }}</p>
          <ul v-if="m.requisitos.length" class="requisitos">
            <li v-for="r in m.requisitos" :key="r">{{ r }}</li>
          </ul>
          <button v-if="puedeModo && m.codigo !== datos.modo" type="button" class="btn btn-secundario btn-sm" :disabled="m.requisitos.length > 0"
                  @click="abrirCambio(m)">Cambiar a {{ m.nombre }}</button>
        </article>
      </div>
    </section>

    <section v-if="datos.modo === 'basico'" class="tarjeta" aria-labelledby="t-tope">
      <h2 id="t-tope">Tope de no obligados {{ datos.tope.anio }}</h2>
      <p class="muted">Ventas del año de todas las sedes contra {{ datos.tope.tope_uvt.toLocaleString('es-CO') }} UVT ({{ formatMoney(datos.tope.tope) }}).
        Quien no está obligado: persona natural, no responsable de IVA e ingresos bajo el tope. Valídelo con su contador.</p>
      <div class="barra" role="progressbar" aria-label="Uso del tope de no obligados" :aria-valuenow="Math.min(100, datos.tope.pct)" aria-valuemin="0" aria-valuemax="100">
        <span :class="datos.tope.nivel" :style="{ width: `${Math.min(100, datos.tope.pct)}%` }" />
      </div>
      <p><strong>{{ formatMoney(datos.tope.acumulado) }}</strong> · {{ datos.tope.pct }} %</p>
      <p v-if="datos.tope.nivel === 'superado'" class="aviso fuerte">Sus ventas del año superan el tope de no obligados. Consulte con su contador; probablemente debe facturar electrónicamente.</p>
      <p v-else-if="datos.tope.nivel === 'aviso'" class="aviso">Sus ventas del año pasan el 80 % del tope de no obligados.</p>
      <p class="muted">Declaración de régimen: {{ datos.tope.declaracion ? `año ${datos.tope.declaracion.anio}, ${fecha(datos.tope.declaracion.fecha)}` : 'sin registrar' }}</p>
      <button v-if="puedeModo && !datos.tope.declaracion_vigente" type="button" class="btn btn-secundario btn-sm" @click="declarar">
        Renovar la declaración de {{ datos.tope.anio }}
      </button>
    </section>

    <section class="tarjeta" aria-labelledby="t-proveedor">
      <h2 id="t-proveedor">Proveedor de facturación electrónica</h2>
      <p class="muted">
        <template v-if="datos.conector">{{ datos.conectores.find((x) => x.codigo === datos.conector)?.nombre }} ·
          {{ datos.conector_probado_en ? `conexión probada ${fecha(datos.conector_probado_en)}` : 'sin probar' }}</template>
        <template v-else>Sin proveedor. El proveedor real se elige más adelante; mientras tanto se usa el simulado.</template>
      </p>
      <form v-if="puedeProveedor" class="proveedor" @submit.prevent="guardarProveedor">
        <div class="field">
          <label for="f-conector">Proveedor</label>
          <select id="f-conector" v-model="proveedor.conector" class="input">
            <option v-for="c in datos.conectores" :key="c.codigo" :value="c.codigo">{{ c.nombre }}</option>
          </select>
        </div>
        <div class="field">
          <label for="f-clave">Clave de la API</label>
          <input id="f-clave" v-model="proveedor.clave_api" class="input" type="password" autocomplete="new-password"
                 :placeholder="datos.credenciales_configuradas ? 'Guardada (escriba otra para cambiarla)' : ''" required>
        </div>
        <div v-if="proveedor.conector === 'simulado'" class="field">
          <label for="f-comportamiento">Respuesta del simulado</label>
          <select id="f-comportamiento" v-model="proveedor.comportamiento" class="input">
            <option value="validado">Valida todo</option>
            <option value="rechazado">Rechaza</option>
            <option value="demora">Demora</option>
            <option value="caido">Caído</option>
          </select>
        </div>
        <div class="acciones">
          <button type="submit" class="btn" :disabled="busy">Guardar proveedor</button>
          <button type="button" class="btn btn-secundario" :disabled="busy || !datos.credenciales_configuradas" @click="probar">Probar conexión</button>
        </div>
      </form>
    </section>

    <section class="tarjeta" aria-labelledby="t-numeraciones">
      <div class="titulo-con-accion">
        <h2 id="t-numeraciones">Numeraciones</h2>
        <button v-if="puedeNumeraciones" type="button" class="btn btn-secundario btn-sm" @click="abrirNueva">+ Nueva numeración</button>
      </div>
      <table class="tabla">
        <thead><tr><th>Sede · caja</th><th>Documento</th><th>Rango</th><th>Uso</th><th>Vence</th><th>Estado</th><th /></tr></thead>
        <tbody>
          <tr v-for="n in datos.numeraciones" :key="n.id" :class="{ inactiva: !n.activo }">
            <td>{{ n.sede }}<small v-if="n.caja" class="muted"> · {{ n.caja }}</small></td>
            <td>{{ n.nombre }}<small v-if="n.resolucion_numero" class="muted">Res. {{ n.resolucion_numero }}</small></td>
            <td>{{ n.prefijo }} {{ n.desde }}–{{ n.hasta ?? '…' }}<small class="muted">siguiente {{ n.siguiente }}</small></td>
            <td>
              <div v-if="n.pct != null" class="uso" :aria-label="`Uso ${n.pct} %`"><span :class="{ ambar: n.pct >= 80, rojo: n.pct >= 95 }" :style="{ width: `${Math.min(100, n.pct)}%` }" /></div>
              <small>{{ n.usados.toLocaleString('es-CO') }} usados</small>
            </td>
            <td>{{ n.vigente_hasta || '—' }}</td>
            <td>
              <span v-if="n.alerta" class="badge" :class="/Agotado|Vencido|95/.test(n.alerta) ? 'rojo' : 'ambar'">{{ n.alerta }}</span>
              <span v-else class="badge" :class="n.activo ? 'verde' : 'neutro'">{{ n.activo ? 'Activa' : 'Inactiva' }}</span>
            </td>
            <td><button v-if="puedeNumeraciones" type="button" class="btn btn-secundario btn-sm" @click="cambiarEstado(n)">{{ n.activo ? 'Desactivar' : 'Activar' }}</button></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="tarjeta" aria-labelledby="t-documentos">
      <h2 id="t-documentos">Documentos con problema</h2>
      <p v-if="!documentos.length" class="muted">No hay documentos pendientes, rechazados ni en contingencia.</p>
      <table v-else class="tabla">
        <thead><tr><th>Creado</th><th>Documento</th><th>Estado</th><th>Qué pasa</th><th class="der">Total</th><th /></tr></thead>
        <tbody>
          <tr v-for="d in documentos" :key="d.id">
            <td>{{ fecha(d.creado_en) }}</td>
            <td>{{ d.nombre }}<small class="muted">{{ d.numero || 'sin número' }}</small></td>
            <td>
              <span class="badge" :class="d.estado === 'rechazado' ? 'rojo' : 'ambar'">{{ ESTADOS[d.estado] || d.estado }}</span>
              <small v-if="d.horas_restantes != null" class="muted">{{ Math.max(0, d.horas_restantes) }} h restantes</small>
            </td>
            <td class="mensaje">{{ d.mensaje || 'En cola de envío.' }}</td>
            <td class="der">{{ d.total != null ? formatMoney(d.total) : '—' }}</td>
            <td><button v-if="puedeReenviar" type="button" class="btn btn-secundario btn-sm" :disabled="busy" @click="reenviar(d)">Reenviar</button></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="datos.historial.length" class="tarjeta" aria-labelledby="t-historial">
      <h2 id="t-historial">Historial de modos</h2>
      <ul class="historial">
        <li v-for="h in datos.historial" :key="h.fecha">{{ fecha(h.fecha) }} · {{ h.usuario }}: {{ nombreModo(h.modo_anterior) }} → <strong>{{ nombreModo(h.modo_nuevo) }}</strong> · «{{ h.motivo }}»</li>
      </ul>
    </section>

    <AppModal :open="Boolean(cambio)" :title="`Cambiar a ${cambio?.modo.nombre || ''}`" width="34rem" @close="cambio = null">
      <form v-if="cambio" class="cambio" @submit.prevent="confirmarCambio">
        <p>Pasará de <strong>{{ modoActual?.nombre }}</strong> a <strong>{{ cambio.modo.nombre }}</strong> desde la siguiente venta. Los documentos anteriores no cambian.</p>
        <template v-if="cambio.modo.codigo === 'basico'">
          <p class="aviso">En Básico no se expide factura electrónica. Valide con su contador que no está obligado a facturar.</p>
          <label class="check"><input v-model="cambio.acepta" type="checkbox"> {{ datos.texto_declaracion }}</label>
        </template>
        <div class="field">
          <label for="c-motivo">Motivo</label>
          <input id="c-motivo" v-model="cambio.motivo" class="input" required minlength="5">
        </div>
        <div class="field">
          <label for="c-codigo">Código de verificación en dos pasos</label>
          <input id="c-codigo" v-model="cambio.codigo" class="input" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required>
        </div>
        <div class="acciones">
          <button type="button" class="btn btn-secundario" @click="cambio = null">Cancelar</button>
          <button type="submit" class="btn" :disabled="busy || (cambio.modo.codigo === 'basico' && !cambio.acepta)">Cambiar modo</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="Boolean(nueva)" title="Nueva numeración" width="38rem" @close="nueva = null">
      <form v-if="nueva" class="cambio" @submit.prevent="guardarNumeracion">
        <div class="dos">
          <div class="field">
            <label for="n-sede">Sede</label>
            <select id="n-sede" v-model="nueva.sede_id" class="input"><option v-for="s in sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option></select>
          </div>
          <div class="field">
            <label for="n-caja">Caja (opcional)</label>
            <select id="n-caja" v-model="nueva.caja_id" class="input"><option value="">Toda la sede</option><option v-for="c in cajasSede" :key="c.id" :value="c.id">{{ c.nombre }}</option></select>
          </div>
        </div>
        <div class="field">
          <label for="n-tipo">Documento</label>
          <select id="n-tipo" v-model="nueva.tipo" class="input"><option v-for="t in TIPOS" :key="t[0]" :value="t[0]">{{ t[1] }}</option></select>
        </div>
        <div class="tres">
          <div class="field"><label for="n-prefijo">Prefijo</label><input id="n-prefijo" v-model="nueva.prefijo" class="input" required maxlength="10"></div>
          <div class="field"><label for="n-desde">Desde</label><input id="n-desde" v-model.number="nueva.desde" class="input" type="number" min="1" required></div>
          <div class="field"><label for="n-hasta">Hasta</label><input id="n-hasta" v-model.number="nueva.hasta" class="input" type="number" min="1" :required="!nuevaInterna"></div>
        </div>
        <template v-if="!nuevaInterna">
          <div class="dos">
            <div class="field"><label for="n-res">Número de resolución DIAN</label><input id="n-res" v-model="nueva.resolucion_numero" class="input" required></div>
            <div class="field"><label for="n-resf">Fecha de la resolución</label><input id="n-resf" v-model="nueva.resolucion_fecha" class="input" type="date" required></div>
          </div>
          <div class="dos">
            <div class="field"><label for="n-vd">Vigente desde</label><input id="n-vd" v-model="nueva.vigente_desde" class="input" type="date"></div>
            <div class="field"><label for="n-vh">Vigente hasta</label><input id="n-vh" v-model="nueva.vigente_hasta" class="input" type="date" required></div>
          </div>
        </template>
        <div class="acciones">
          <button type="button" class="btn btn-secundario" @click="nueva = null">Cancelar</button>
          <button type="submit" class="btn" :disabled="busy">Guardar numeración</button>
        </div>
      </form>
    </AppModal>
  </div>
  <p v-else class="muted">Cargando…</p>
</template>

<style scoped>
.facturacion {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.alertas {
  border-color: var(--aviso-borde);
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.alertas p {
  margin: 0 0 4px;
}

.fuerte {
  color: var(--rojo-texto);
}

.modos {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 12px;
}

.modo {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  border: 1px solid var(--borde);
  border-radius: 12px;
}

.modo.actual {
  border: 2px solid var(--marca);
  background: var(--seleccion);
}

.modo header {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.modo p {
  margin: 0;
  font-size: 13px;
}

.modo .btn {
  align-self: flex-start;
  margin-top: auto;
}

.requisitos {
  margin: 0;
  padding-left: 18px;
  color: var(--aviso-texto);
  font-size: 13px;
}

.barra,
.uso {
  height: 8px;
  margin: 10px 0 6px;
  border-radius: 4px;
  background: var(--divisor);
  overflow: hidden;
}

.uso {
  width: 120px;
  height: 6px;
  margin: 0 0 2px;
}

.barra span,
.uso span {
  display: block;
  height: 100%;
  background: var(--marca);
}

.barra span.aviso,
.uso span.ambar {
  background: #C77700;
}

.barra span.superado,
.uso span.rojo {
  background: var(--rojo-texto);
}

.aviso {
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
  font-size: 13px;
}

.aviso.fuerte {
  background: var(--rojo-fondo);
  color: var(--rojo-texto);
  font-weight: 600;
}

.proveedor {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  align-items: end;
  margin-top: 10px;
}

.proveedor .acciones {
  grid-column: 1 / -1;
}

.acciones {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.titulo-con-accion {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.tabla {
  width: 100%;
  margin-top: 10px;
  border-collapse: collapse;
  font-size: 14px;
}

.tabla th {
  padding: 8px;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  border-bottom: 1px solid var(--borde);
}

.tabla td {
  padding: 8px;
  border-bottom: 1px solid var(--divisor);
  vertical-align: top;
}

.tabla td small {
  display: block;
}

.tabla .der {
  text-align: right;
}

.tabla tr.inactiva {
  opacity: 0.55;
}

.mensaje {
  max-width: 320px;
  font-size: 13px;
}

.historial {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 14px;
}

.cambio {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cambio p {
  margin: 0;
}

.dos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.tres {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 10px;
}

@media (max-width: 1100px) {
  .modos,
  .proveedor {
    grid-template-columns: 1fr;
  }
}
</style>
