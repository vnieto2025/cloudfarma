<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { postData, descargar } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora } from '@/utils/format'
import { imprimirCierre } from '@/utils/tiquete'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import CierreTurnoDialog from '@/components/CierreTurnoDialog.vue'

// Turnos y arqueos (modulos/11-07, boceto 17): indicadores, tabla de turnos y cierres, panel del cierre con el cuadre por
// método y el contador de billetes. El cajero ve solo los suyos; quien administra turnos o ve reportes, los de la sede.
const auth = useAuthStore()
const { quiet, attempt } = useAction()

const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const datos = ref(null)
const indicadores = ref(null)
const elegido = ref(null)
const detalle = ref(null)
const ventas = ref(null)
const cerrando = ref(false)
// El tablero abre Turnos con ?solo_diferencia=1 (descuadres repetidos)
const soloDiferencia = ref(Boolean(useRoute().query.solo_diferencia))
const anulando = ref(null) // { motivo, codigo }
const recerrando = ref(null) // id del turno por cerrar
const puedeAnularCierre = computed(() => auth.can('caja.anular_cierre'))

const turnos = computed(() => (datos.value?.turnos || []).filter((t) => !soloDiferencia.value || t.diferencia))
const miTurnoAbierto = computed(() => (datos.value?.turnos || []).some((t) => t.estado === 'abierto' && t.cajero === auth.usuario?.nombre))
const sede = computed(() => datos.value?.sede?.nombre || '')

function fecha(valor) {
  return new Date(valor).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', timeZone: 'America/Bogota' }).replace('.', '')
}

function hora(valor) {
  return new Date(valor).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Bogota' })
}

function diferenciaTexto(d) {
  if (d == null) return null
  if (d === 0) return 'Cuadrado'
  return `${d > 0 ? '+' : '−'}${formatMoney(Math.abs(d))}`
}

function tono(d) {
  return d == null ? 'neutro' : d === 0 ? 'verde' : d < 0 ? 'rojo' : 'ambar'
}

async function cargar() {
  const cuerpo = { sede_id: sedeId.value }
  const [lista, ind] = await Promise.all([quiet(() => postData('/turno/list', cuerpo)), quiet(() => postData('/turno/indicadores', cuerpo))])
  datos.value = lista
  indicadores.value = ind
  const primero = elegido.value && lista?.turnos.find((t) => t.id === elegido.value.id) || lista?.turnos.find((t) => t.estado === 'cerrado') || lista?.turnos[0]
  if (primero) await elegir(primero)
}

async function elegir(t) {
  elegido.value = t
  detalle.value = await quiet(() => postData('/turno/resumen', { turno_id: t.id }))
}

async function verVentas() {
  ventas.value = await quiet(() => postData('/turno/ventas', { turno_id: elegido.value.id }))
}

async function exportar() {
  await attempt(() => descargar('/turno/exportar', { sede_id: sedeId.value, ...(soloDiferencia.value ? { solo_diferencia: true } : {}) }),
    { success: 'Turnos exportados.' })
}

async function alCerrar() {
  await cargar()
}

// RN-TUR-06: el cierre no se edita; el administrador lo anula con motivo y su código de verificación en dos pasos
async function anularCierre() {
  const a = anulando.value
  const r = await attempt(() => postData('/turno/anular_cierre', { turno_id: detalle.value.id, motivo: a.motivo.trim(), codigo: a.codigo.trim() }),
                          { success: 'Cierre anulado: el turno quedó por cerrar.' })
  if (!r) return
  anulando.value = null
  detalle.value = r
  await cargar()
}

const billetesDe = computed(() => {
  const efectivo = detalle.value?.metodos.find((m) => m.tipo === 'efectivo')
  if (!efectivo?.billetes) return []
  return Object.entries(efectivo.billetes).map(([d, n]) => ({ denominacion: Number(d), cantidad: n }))
    .sort((a, b) => b.denominacion - a.denominacion)
})

onMounted(cargar)
</script>

<template>
  <div>
    <PageHeader contexto="Dinero" titulo="Turnos y arqueos" :subtitulo="`Turnos abiertos y cierres de caja de ${sede}`">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button type="button" class="btn btn-secundario" @click="exportar">Exportar</button>
      <button v-if="miTurnoAbierto" type="button" class="btn" @click="cerrando = true">Cerrar mi turno</button>
    </PageHeader>

    <section v-if="indicadores" class="kpis" aria-label="Indicadores">
      <KpiCard etiqueta="Cajas abiertas" :valor="`${indicadores.cajas_abiertas} de ${indicadores.cajas}`"
               :detalle="indicadores.abiertas_detalle.join(' · ') || 'Ninguna abierta'" />
      <KpiCard etiqueta="Efectivo esperado ahora" :valor="indicadores.efectivo_esperado == null ? 'Arqueo ciego' : formatMoney(indicadores.efectivo_esperado)"
               detalle="Incluye bases" />
      <KpiCard etiqueta="Descuadre del mes" :valor="diferenciaTexto(indicadores.descuadre_mes) || '$0'"
               :detalle="`${indicadores.cierres_con_diferencia} de ${indicadores.cierres_mes} cierres con diferencia`"
               :tono="indicadores.cierres_con_diferencia ? 'rojo' : 'verde'" />
      <KpiCard v-if="indicadores.repetidos" :etiqueta="`${indicadores.repetidos.caja} · ${indicadores.repetidos.franja.toLowerCase()}`"
               :valor="`${indicadores.repetidos.seguidos} seguidos`" detalle="Faltantes repetidos" tono="ambar" />
      <KpiCard v-else etiqueta="Faltantes repetidos" valor="Ninguno" detalle="Sin faltantes seguidos en una caja" tono="verde" />
    </section>

    <div class="cuerpo">
      <section class="tarjeta tabla-turnos" aria-label="Turnos y cierres">
        <div class="filtros">
          <label class="check"><input v-model="soloDiferencia" type="checkbox"> Solo con diferencia</label>
        </div>
        <table v-if="turnos.length" class="tabla">
          <thead>
            <tr><th>Fecha · turno</th><th>Caja</th><th>Cajero</th><th class="der">Base</th><th class="der">Ventas</th><th class="der">Efectivo esperado</th>
              <th class="der">Contado</th><th>Diferencia</th></tr>
          </thead>
          <tbody>
            <tr v-for="t in turnos" :key="t.id" :class="{ activa: elegido?.id === t.id }" tabindex="0" @click="elegir(t)" @keydown.enter="elegir(t)">
              <td><strong>{{ fecha(t.abierto_en) }}</strong><small class="muted">{{ t.franja }}</small></td>
              <td>{{ t.caja }}</td>
              <td>{{ (t.cajero || '').split(' ')[0] }}</td>
              <td class="der">{{ formatMoney(t.base) }}</td>
              <td class="der">{{ formatMoney(t.ventas) }}</td>
              <td class="der">{{ t.efectivo_esperado == null ? 'Ciego' : formatMoney(t.efectivo_esperado) }}</td>
              <td class="der">{{ t.efectivo_contado == null ? '—' : formatMoney(t.efectivo_contado) }}</td>
              <td>
                <span v-if="t.estado === 'abierto'" class="badge azul">Abierto</span>
                <span v-else-if="t.estado === 'por_cerrar'" class="badge ambar">Por cerrar</span>
                <span v-else class="badge" :class="tono(t.diferencia)">{{ diferenciaTexto(t.diferencia) }}</span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted vacio">{{ datos ? 'No hay turnos para mostrar.' : 'Cargando…' }}</p>
      </section>

      <aside v-if="detalle" class="tarjeta panel" aria-label="Detalle del cierre">
        <h2>{{ detalle.estado === 'abierto' ? 'Turno abierto' : detalle.estado === 'por_cerrar' ? 'Por cerrar' : 'Cierre' }} · {{ detalle.caja }} · {{ fecha(detalle.abierto_en) }} {{ elegido?.franja?.toLowerCase() }}</h2>
        <p class="muted">{{ detalle.cajero }} · {{ hora(detalle.abierto_en) }}<template v-if="detalle.cerrado_en"> a {{ hora(detalle.cerrado_en) }}</template></p>
        <p class="etiqueta-seccion">Por método de pago</p>
        <ul class="metodos">
          <li v-for="m in detalle.metodos.filter((x) => x.contado != null || x.esperado)" :key="m.metodo_pago_id">
            <span>{{ m.nombre }}<template v-if="m.esperado != null"> · esperado {{ formatMoney(m.esperado) }}</template></span>
            <span v-if="m.diferencia != null" class="badge" :class="tono(m.diferencia)">
              {{ m.diferencia ? `Contado ${formatMoney(m.contado)}` : 'Cuadrado' }}
            </span>
            <span v-else class="muted">Sin cerrar</span>
          </li>
        </ul>
        <template v-if="billetesDe.length">
          <p class="etiqueta-seccion">Contador de billetes</p>
          <ul class="billetes">
            <li v-for="b in billetesDe" :key="b.denominacion">
              <span>{{ b.denominacion === 1 ? 'Monedas y billetes menores' : formatMoney(b.denominacion) }}</span>
              <span v-if="b.denominacion !== 1" class="muted">× {{ b.cantidad }}</span>
              <strong>{{ formatMoney(b.denominacion * b.cantidad) }}</strong>
            </li>
          </ul>
        </template>
        <p v-if="detalle.nota || detalle.metodos.some((m) => m.ciego)" class="nota">
          <template v-if="detalle.metodos.some((m) => m.ciego && m.contado != null)">Arqueo ciego: el cajero contó sin ver el valor esperado. </template>
          <template v-if="detalle.nota">Nota del cajero: «{{ detalle.nota }}».</template>
        </p>
        <template v-if="detalle.anulaciones?.length">
          <p class="etiqueta-seccion">Cierres anulados</p>
          <ul class="anulaciones">
            <li v-for="a in detalle.anulaciones" :key="a.id">
              <span>Cierre del {{ formatFechaHora(a.cerrado_en) }} anulado por {{ a.por }} el {{ formatFechaHora(a.anulado_en) }}</span>
              <small class="muted">«{{ a.motivo }}» · {{ a.arqueo.map((x) => `${x.metodo} contado ${formatMoney(x.contado)}`).join(' · ') }}</small>
            </li>
          </ul>
        </template>
        <p v-if="detalle.estado === 'por_cerrar'" class="nota">El cierre se anuló: este turno ya no vende. Vuelve a contar y ciérralo.</p>
        <div class="acciones">
          <button v-if="detalle.estado === 'cerrado'" type="button" class="btn btn-secundario" @click="imprimirCierre(detalle)">Imprimir</button>
          <button v-if="detalle.estado === 'cerrado' && puedeAnularCierre" type="button" class="btn btn-secundario"
                  @click="anulando = { motivo: '', codigo: '' }">Anular cierre</button>
          <button v-if="detalle.estado === 'por_cerrar'" type="button" class="btn" @click="recerrando = detalle.id">Volver a cerrar</button>
          <button type="button" class="btn" @click="verVentas">Ver ventas del turno</button>
        </div>
      </aside>
    </div>

    <AppModal :open="Boolean(ventas)" :title="`Ventas del turno · ${detalle?.caja || ''}`" width="44rem" @close="ventas = null">
      <p v-if="!ventas?.length" class="muted">El turno no tiene ventas.</p>
      <table v-else class="tabla">
        <thead><tr><th>Hora</th><th>Documento</th><th>Pago</th><th class="der">Total</th></tr></thead>
        <tbody>
          <tr v-for="v in ventas" :key="v.id">
            <td>{{ hora(v.hora) }}</td><td>{{ v.documento }}<span v-if="v.estado !== 'finalizada'" class="badge xs ambar">{{ v.estado }}</span></td>
            <td>{{ v.metodos.join(', ') }}</td><td class="der">{{ formatMoney(v.total) }}</td>
          </tr>
        </tbody>
      </table>
    </AppModal>

    <CierreTurnoDialog :open="cerrando" @cerrar="cerrando = false" @cerrado="alCerrar" />
    <CierreTurnoDialog :open="Boolean(recerrando)" :turno-id="recerrando" @cerrar="recerrando = null" @cerrado="alCerrar" />

    <AppModal :open="Boolean(anulando)" title="Anular cierre del turno" width="30rem" @close="anulando = null">
      <form v-if="anulando" class="form-anular" @submit.prevent="anularCierre">
        <p>El cierre no se borra: queda en el historial con tu motivo y el turno vuelve a <strong>por cerrar</strong> para contarlo de nuevo.</p>
        <div class="field">
          <label for="anular-cierre-motivo">Motivo</label>
          <textarea id="anular-cierre-motivo" v-model="anulando.motivo" class="input" rows="3" maxlength="300" />
        </div>
        <div class="field">
          <label for="anular-cierre-codigo">Código de verificación en dos pasos</label>
          <input id="anular-cierre-codigo" v-model="anulando.codigo" class="input" inputmode="numeric" autocomplete="one-time-code" maxlength="8">
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="anulando = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="anulando.motivo.trim().length < 5 || anulando.codigo.trim().length < 6">Anular cierre</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.form-anular {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-anular p {
  margin: 0;
}

.form-anular .input {
  width: 100%;
}

.anulaciones {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
}

.anulaciones small {
  display: block;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}

.cuerpo {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: 16px;
  align-items: start;
}

.tabla-turnos {
  padding: 0;
  overflow: hidden;
}

.filtros {
  display: flex;
  justify-content: flex-end;
  padding: 10px 14px;
  border-bottom: 1px solid var(--divisor);
}

.tabla {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.tabla th {
  padding: 10px 12px;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  border-bottom: 1px solid var(--borde);
}

.tabla td {
  padding: 12px;
  border-bottom: 1px solid var(--divisor);
}

.tabla td small {
  display: block;
}

.tabla .der {
  text-align: right;
}

.tabla tbody tr {
  cursor: pointer;
}

.tabla tbody tr.activa {
  background: #EEF6F3;
  box-shadow: inset 3px 0 0 var(--marca);
}

.vacio {
  padding: 24px;
}

.panel h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.panel .etiqueta-seccion {
  margin: 14px 0 6px;
}

.metodos,
.billetes {
  margin: 0;
  padding: 0;
  list-style: none;
}

.metodos li,
.billetes li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--divisor);
  font-size: 14px;
}

.billetes li span:first-child {
  flex: 1;
}

.nota {
  margin: 14px 0 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
  font-size: 13px;
}

.acciones {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

@media (max-width: 1200px) {
  .cuerpo {
    grid-template-columns: 1fr;
  }

  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
