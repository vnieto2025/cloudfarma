<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, descargar, leerBase64, post, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'

// Configuración → Puesta en marcha (F4-01 bloque 8, ADR-047): qué falta para vender (cada paso se revisa contra los datos)
// y la migración del sistema anterior en un solo Excel: revisar no guarda nada; cargar es todo en una transacción
const auth = useAuthStore()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const marcha = ref(null)
const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const archivo = ref('')
const progreso = ref(null)
const revision = ref(null)
const conErrores = ref(false)
let vivo = true

const pendientes = computed(() => marcha.value?.pasos.filter((p) => p.obligatorio && !p.listo) || [])
const hojas = computed(() => revision.value?.hojas.filter((h) => h.clave !== 'totales' || h.con_error) || []) // los totales no se cargan: solo se comparan
const descuadres = computed(() => revision.value?.cuadre.filter((c) => !c.cuadra).length || 0)

async function cargar() {
  const r = await quiet(() => postData('/puesta_en_marcha/estado'))
  if (r) marcha.value = r
}

async function marcar(paso, noAplica) {
  const r = await attempt(() => postData('/puesta_en_marcha/marcar', { clave: paso.clave, no_aplica: noAplica }))
  if (r) marcha.value = r
}

async function iniciar() {
  const r = await attempt(() => postData('/puesta_en_marcha/iniciar'), { success: 'La droguería quedó en marcha.' })
  if (r) marcha.value = r
}

// La API responde 202 y el trabajo sigue en segundo plano: se consulta su avance
async function procesar(ruta, cuerpo) {
  const respuesta = await post(ruta, cuerpo)
  if (respuesta.code !== 202) return respuesta.data
  progreso.value = { texto: respuesta.message, valor: 0 }
  try {
    while (vivo) {
      await new Promise((r) => setTimeout(r, 700))
      const estado = await postData('/migracion/estado', { importacion_id: respuesta.data.importacion_id })
      progreso.value.valor = estado.progreso || 0
      if (!estado.trabajo) {
        if (estado.resultado.code >= 400) throw new ApiError(estado.resultado.message, estado.resultado.code)
        return estado.resultado.data
      }
    }
    return undefined
  } finally {
    progreso.value = null
  }
}

async function elegir(evento) {
  const elegido = evento.target.files?.[0]
  evento.target.value = ''
  if (!elegido) return
  revision.value = null
  conErrores.value = false
  archivo.value = elegido.name
  const r = await attempt(async () => procesar('/migracion/revisar', { archivo: await leerBase64(elegido), nombre_archivo: elegido.name, sede_id: sedeId.value }))
  if (r) revision.value = r
}

async function aplicar() {
  const r = await attempt(() => procesar('/migracion/aplicar', { importacion_id: revision.value.importacion_id, con_errores: conErrores.value }),
    { success: (d) => (d ? `Se cargaron ${d.nuevas} filas.` : 'La carga sigue en el servidor.') })
  if (!r) return
  revision.value = r
  await cargar()
}

function valor(c, cifra) {
  return c.tipo === 'dinero' ? formatMoney(cifra) : Number(cifra).toLocaleString('es-CO')
}

function fechaInicio(f) {
  return new Date(`${f}T12:00:00`).toLocaleDateString('es-CO', { day: 'numeric', month: 'long', year: 'numeric' })
}

onMounted(cargar)
onBeforeUnmount(() => { vivo = false })
</script>

<template>
  <div class="puesta">
    <section class="tarjeta" aria-labelledby="t-lista">
      <header class="cabecera">
        <div>
          <h2 id="t-lista">Qué falta para vender</h2>
          <p v-if="marcha" class="muted">{{ marcha.listos }} de {{ marcha.total }} pasos listos. Cada uno se revisa con los datos de la droguería.</p>
        </div>
        <span v-if="marcha?.inicio" class="badge verde">En marcha desde el {{ fechaInicio(marcha.inicio) }}</span>
        <button v-else-if="marcha" class="btn" type="button" :disabled="busy || pendientes.length > 0" @click="iniciar">Empezar a vender</button>
      </header>
      <p v-if="!marcha" class="muted">Cargando…</p>
      <ul v-else class="pasos">
        <li v-for="p in marcha.pasos" :key="p.clave">
          <span class="badge" :class="p.listo ? 'verde' : p.obligatorio ? 'rojo' : ''">{{ p.listo ? 'Listo' : p.no_aplica ? 'No aplica' : p.obligatorio ? 'Falta' : 'Opcional' }}</span>
          <div>
            <RouterLink v-if="router.hasRoute(p.ruta)" :to="{ name: p.ruta, query: p.consulta }">{{ p.titulo }}</RouterLink>
            <strong v-else>{{ p.titulo }}</strong>
            <p class="muted">{{ p.detalle }}</p>
          </div>
          <button v-if="!p.obligatorio && !p.listo" class="btn btn-secundario btn-sm" type="button" :disabled="busy"
                  :aria-label="`${p.no_aplica ? 'Volver a pedir' : 'No aplica'}: ${p.titulo}`" @click="marcar(p, !p.no_aplica)">
            {{ p.no_aplica ? 'Volver a pedir' : 'No aplica' }}</button>
        </li>
      </ul>
    </section>

    <section class="tarjeta" aria-labelledby="t-migracion">
      <h2 id="t-migracion">Traer los datos del sistema anterior</h2>
      <p class="muted">Un solo Excel con proveedores, clientes, productos, inventario por lote, saldos por cobrar y por pagar, y bancos. Llena solo las
        hojas que necesites. Primero se revisa todo sin guardar nada; si corriges el archivo y lo subes otra vez, lo que ya entró no se repite.</p>
      <div class="acciones">
        <label v-if="auth.usuario?.sedes?.length > 1" class="sede">Sede de las existencias y saldos
          <select v-model="sedeId" class="input" :disabled="busy" @change="revision = null">
            <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
          </select>
        </label>
        <button class="btn btn-secundario" type="button" @click="quiet(() => descargar('/migracion/plantilla'))">Descargar plantilla</button>
        <label class="btn subir" :class="{ apagado: busy }">Subir y revisar<input type="file" accept=".xlsx" class="visually-hidden" :disabled="busy" @change="elegir"></label>
      </div>

      <div v-if="progreso" class="progreso" role="status">
        <span>{{ progreso.texto }} {{ progreso.valor }} %</span>
        <progress :value="progreso.valor" max="100" aria-label="Avance" />
      </div>

      <div v-if="revision" class="resultado">
        <h3 role="status">{{ revision.aplicada ? 'Datos cargados' : 'Revisión' }} · {{ archivo }} · {{ revision.sede }}</h3>
        <p v-if="revision.hojas_ignoradas.length" class="muted">No se leyeron estas hojas: {{ revision.hojas_ignoradas.join(', ') }}.</p>
        <div v-if="hojas.length" class="tabla-envoltura">
          <table class="tabla">
            <caption class="visually-hidden">Filas por hoja</caption>
            <thead><tr><th>Hoja</th><th class="num">Filas</th><th class="num">{{ revision.aplicada ? 'Cargadas' : 'Por cargar' }}</th>
              <th class="num">Ya estaban</th><th class="num">Con error</th><th class="num">Avisos</th></tr></thead>
            <tbody>
              <tr v-for="h in hojas" :key="h.clave">
                <td>{{ h.nombre }}</td><td class="num">{{ h.filas }}</td><td class="num">{{ h.nuevas }}</td><td class="num">{{ h.omitidas }}</td>
                <td class="num"><span :class="{ 'badge rojo': h.con_error }">{{ h.con_error }}</span></td><td class="num">{{ h.avisos }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <template v-if="revision.cuadre.length">
          <h3>Cuadre de saldos</h3>
          <div class="tabla-envoltura">
            <table class="tabla">
              <caption class="visually-hidden">Cuadre de saldos</caption>
              <thead><tr><th>Dato</th><th class="num">Esperado</th><th class="num">{{ revision.aplicada ? 'Cargado' : 'Quedaría' }}</th><th class="num">Diferencia</th><th>Comparado con</th></tr></thead>
              <tbody>
                <tr v-for="c in revision.cuadre" :key="c.clave">
                  <td>{{ c.nombre }}</td><td class="num">{{ valor(c, c.esperado) }}</td><td class="num">{{ valor(c, c.cargado) }}</td>
                  <td class="num"><span class="badge" :class="c.cuadra ? 'verde' : 'rojo'">{{ c.cuadra ? 'Cuadra' : valor(c, c.diferencia) }}</span></td>
                  <td>{{ c.contra }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <template v-if="revision.detalle.length">
          <div class="cabecera">
            <h3>Qué corregir</h3>
            <button class="btn btn-secundario btn-sm" type="button" @click="quiet(() => descargar('/migracion/errores', { importacion_id: revision.importacion_id }))">Descargar en Excel</button>
          </div>
          <div class="tabla-envoltura detalle" tabindex="0" role="region" aria-label="Errores y avisos">
            <table class="tabla">
              <thead><tr><th>Hoja</th><th class="num">Fila</th><th>Columna</th><th>Motivo</th></tr></thead>
              <tbody>
                <tr v-for="(d, i) in revision.detalle" :key="i">
                  <td>{{ d.hoja }}</td><td class="num">{{ d.fila }}</td><td>{{ d.columna || '—' }}</td>
                  <td><span class="badge" :class="d.tipo === 'Error' ? 'rojo' : 'ambar'">{{ d.tipo }}</span> {{ d.motivo }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="revision.detalle_total > revision.detalle.length" class="muted">Se ven {{ revision.detalle.length }} de {{ revision.detalle_total }}. El Excel los trae todos.</p>
        </template>

        <template v-if="!revision.aplicada && revision.nuevas">
          <p v-if="descuadres" class="error-form" role="alert">Hay {{ descuadres }} {{ descuadres === 1 ? 'saldo que no cuadra' : 'saldos que no cuadran' }}. Revísalo antes de cargar.</p>
          <label v-if="revision.con_error" class="check"><input v-model="conErrores" type="checkbox"> Cargar solo las filas correctas; las {{ revision.con_error }} con error quedan por fuera</label>
          <div class="form-actions">
            <button class="btn" type="button" :disabled="busy || (revision.con_error > 0 && !conErrores)" :aria-busy="busy" @click="aplicar">Cargar {{ revision.nuevas }} filas</button>
          </div>
        </template>
        <p v-else-if="!revision.aplicada" class="muted">No hay filas nuevas por cargar.</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.puesta,
.resultado {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tarjeta > p {
  margin: 4px 0 0;
}

.cabecera {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.cabecera p,
.resultado p,
h3 {
  margin: 0;
}

h3 {
  font-size: 15px;
}

.pasos {
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}

.pasos li {
  display: grid;
  grid-template-columns: 84px 1fr auto;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--divisor);
}

.pasos li > .badge {
  justify-self: start;
}

.pasos a {
  font-weight: 600;
}

.pasos p {
  margin: 2px 0 0;
  font-size: 13px;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 10px;
  margin: 14px 0;
}

.sede {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}

.subir {
  cursor: pointer;
}

.subir:focus-within {
  outline: 2px solid var(--marca);
  outline-offset: 2px;
}

.subir.apagado {
  opacity: 0.6;
  cursor: progress;
}

.progreso {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.progreso progress {
  width: 100%;
  height: 10px;
  accent-color: var(--marca);
}

.num {
  text-align: right;
}

.detalle {
  max-height: 24rem;
  overflow-y: auto;
}

@media (max-width: 600px) {
  .pasos li {
    grid-template-columns: 84px 1fr;
  }

  .pasos li > button {
    grid-column: 2;
    justify-self: start;
  }
}
</style>
