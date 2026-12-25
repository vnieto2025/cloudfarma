<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore, terminalGuardada, guardarTerminal } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatFechaHora } from '@/utils/format'
import { crearLlave, llaveDelEquipo } from '@/utils/llaves'
import AppModal from '@/components/AppModal.vue'

// Configuración → Terminales (F1-02 §6). El equipo se empareja con un código de 8 caracteres que vence en 10 minutos;
// recibe un token que guarda este navegador y presenta en cada ingreso
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const terminales = ref([])
const cajas = ref([])
const nueva = ref(null)
const codigo = ref(null)
const revocar = ref(null)
const codigoEquipo = ref('')
const esteEquipo = ref(terminalGuardada())

const TIPOS = { pc: 'Computador', tablet: 'Tablet', celular: 'Celular' }
const ESTADOS = { activa: ['Activa', 'verde'], pendiente: ['Pendiente', 'ambar'], revocada: ['Revocada', 'rojo'] }
const ordenadas = computed(() => terminales.value)

async function load() {
  terminales.value = (await quiet(() => postData('/terminal/list'))) || []
  const sedes = (await quiet(() => postData('/sede/list'))) || []
  cajas.value = sedes.flatMap((s) => s.cajas.filter((c) => c.activo).map((c) => ({ ...c, sede: s.nombre })))
}

async function crear() {
  const r = await attempt(() => postData('/terminal/create', {
    nombre: nueva.value.nombre, tipo: nueva.value.tipo, caja_id: nueva.value.caja_id || null,
  }))
  if (!r) return
  codigo.value = { nombre: nueva.value.nombre, ...r }
  nueva.value = null
  await load()
}

async function generar(t) {
  const r = await attempt(() => postData('/terminal/generar_codigo', { terminal_id: t.id }))
  if (!r) return
  codigo.value = { nombre: t.nombre, ...r }
  await load()
}

// Con la llave del equipo (Windows Hello, huella) no queda nada que se pueda copiar a otro computador
const equipoConLlave = ref(false)
const usarLlaveEquipo = ref(false)

async function emparejarConLlave() {
  const { reto_id, opciones } = await postData('/terminal/llave/opciones', { codigo: codigoEquipo.value })
  return postData('/terminal/llave/emparejar', { codigo: codigoEquipo.value, reto_id, credencial: await crearLlave(opciones) })
}

async function emparejar() {
  const r = await attempt(() => (usarLlaveEquipo.value ? emparejarConLlave() : postData('/terminal/emparejar', { codigo: codigoEquipo.value })), { success: (d) => `Este equipo quedó emparejado como «${d.nombre}».` })
  if (!r) return
  guardarTerminal({ terminal_id: r.terminal_id, nombre: r.nombre, ...(r.token ? { token: r.token } : { metodo: r.metodo }) })
  esteEquipo.value = terminalGuardada()
  codigoEquipo.value = ''
  await auth.recargar()
  await load()
}

function olvidar() {
  guardarTerminal(null)
  esteEquipo.value = null
}

async function confirmarRevocar() {
  const r = await attempt(() => postData('/terminal/revocar', { terminal_id: revocar.value.id, motivo: revocar.value.motivo }), { success: 'Terminal revocada.' })
  if (r === undefined) return
  if (esteEquipo.value?.terminal_id === revocar.value.id) olvidar()
  revocar.value = null
  await load()
}

async function verificar() {
  if (await attempt(async () => {
    if (!(await auth.verificarTerminal())) throw new Error('No se verificó el equipo. Intenta de nuevo.')
    return true
  }, { success: 'Equipo verificado.' })) await load()
}

onMounted(async () => {
  equipoConLlave.value = await llaveDelEquipo()
  await load()
})
</script>

<template>
  <div class="dos-tercios">
    <section class="tarjeta tarjeta-tabla" aria-labelledby="t-terminales">
      <div class="cabeza">
        <h2 id="t-terminales">Terminales</h2>
        <button class="btn btn-sm" type="button" @click="nueva = { nombre: '', tipo: 'pc', caja_id: cajas[0]?.id || '' }">+ Nueva terminal</button>
      </div>
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead><tr><th>Terminal</th><th>Caja</th><th>Estado</th><th>Último uso</th><th><span class="visually-hidden">Acciones</span></th></tr></thead>
          <tbody>
            <tr v-for="t in ordenadas" :key="t.id">
              <td><strong>{{ t.nombre }}</strong><small class="sub">{{ TIPOS[t.tipo] }} · {{ t.metodo === 'token' ? 'token de dispositivo' : 'llave de acceso' }}</small></td>
              <td>{{ t.caja || '—' }}</td>
              <td><span class="badge" :class="ESTADOS[t.estado][1]">{{ ESTADOS[t.estado][0] }}</span></td>
              <td>{{ formatFechaHora(t.ultimo_uso) }}</td>
              <td class="acciones">
                <button v-if="t.estado === 'pendiente'" class="btn btn-secundario btn-sm" type="button" :disabled="busy" @click="generar(t)">Generar código</button>
                <button v-if="t.estado !== 'revocada'" class="btn btn-secundario btn-sm" type="button"
                        :aria-label="`Revocar ${t.nombre}`" @click="revocar = { ...t, motivo: '' }">Revocar</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!terminales.length" class="vacio">Aún no hay terminales. Crea una por cada computador o tablet de caja.</p>
      </div>
    </section>

    <aside class="tarjeta panel" aria-labelledby="t-equipo">
      <h2 id="t-equipo">Este equipo</h2>
      <template v-if="esteEquipo">
        <p>Este navegador está emparejado como <strong>{{ esteEquipo.nombre }}</strong>.</p>
        <p class="muted">{{ auth.usuario?.terminal ? 'Tu sesión está verificada en esta terminal.' : 'Tu sesión aún no está verificada en esta terminal.' }}</p>
        <button v-if="!auth.usuario?.terminal" class="btn" type="button" :disabled="busy" @click="verificar">Verificar ahora</button>
        <button class="btn btn-secundario" type="button" @click="olvidar">Olvidar en este navegador</button>
      </template>
      <form v-else @submit.prevent="emparejar">
        <p class="muted">Para usar este computador o tablet como caja, escribe el código que generaste en «Nueva terminal».</p>
        <div class="field">
          <label for="codigo-equipo">Código de emparejamiento</label>
          <input id="codigo-equipo" v-model="codigoEquipo" class="input codigo" required maxlength="9" autocomplete="off">
        </div>
        <label v-if="equipoConLlave" class="opcion">
          <input v-model="usarLlaveEquipo" type="checkbox">
          <span>Pedir la huella, el rostro o el PIN de este equipo en cada ingreso. Es más seguro: todos los que usen esta caja deben poder desbloquearlo.</span>
        </label>
        <div class="form-actions">
          <button class="btn" type="submit" :disabled="busy">Emparejar este equipo</button>
        </div>
      </form>
      <p class="aviso-token">El token de dispositivo es menos fuerte que una llave de acceso: si el equipo se pierde, revócalo de inmediato.</p>
    </aside>

    <AppModal :open="!!nueva" title="Nueva terminal" width="30rem" @close="nueva = null">
      <form v-if="nueva" @submit.prevent="crear">
        <div class="form-grid">
          <div class="field">
            <label for="t-nombre">Nombre</label>
            <input id="t-nombre" v-model="nueva.nombre" class="input" required maxlength="40" placeholder="Caja 1 · computador">
          </div>
          <div class="field">
            <label for="t-tipo">Tipo</label>
            <select id="t-tipo" v-model="nueva.tipo" class="input">
              <option v-for="(nombre, valor) in TIPOS" :key="valor" :value="valor">{{ nombre }}</option>
            </select>
          </div>
          <div class="field">
            <label for="t-caja">Caja</label>
            <select id="t-caja" v-model="nueva.caja_id" class="input">
              <option value="">Sin caja</option>
              <option v-for="c in cajas" :key="c.id" :value="c.id">{{ c.sede }} · {{ c.nombre }}</option>
            </select>
          </div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="nueva = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Crear y generar código</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!codigo" :title="`Código para ${codigo?.nombre}`" width="28rem" @close="codigo = null">
      <p class="muted">En el equipo: Configuración → Terminales → «Emparejar este equipo». Vence a las
        {{ codigo && new Date(codigo.vence_en).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' }) }}.</p>
      <p class="codigo-grande" aria-label="Código de emparejamiento">{{ codigo?.codigo }}</p>
      <div class="form-actions"><button class="btn" type="button" @click="codigo = null">Listo</button></div>
    </AppModal>

    <AppModal :open="!!revocar" :title="`Revocar ${revocar?.nombre}`" width="28rem" @close="revocar = null">
      <form v-if="revocar" @submit.prevent="confirmarRevocar">
        <p class="muted">Deja de servir para operar caja y se cierran al instante las sesiones abiertas en ella.</p>
        <div class="field">
          <label for="r-motivo">Motivo</label>
          <input id="r-motivo" v-model="revocar.motivo" class="input" required minlength="3" maxlength="200" autofocus>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="revocar = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Revocar</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.acciones {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  white-space: nowrap;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel p {
  margin: 0;
}

.codigo {
  font: 600 20px var(--fuente-titulo);
  letter-spacing: 0.2em;
  text-transform: uppercase;
}

.codigo-grande {
  margin: 12px 0;
  padding: 16px;
  border: 1px dashed var(--borde-campo);
  border-radius: var(--radio-campo);
  font: 700 34px var(--fuente-titulo);
  letter-spacing: 0.25em;
  text-align: center;
}

.opcion {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin: 12px 0;
  font-size: 14px;
}

.aviso-token {
  padding: 10px 12px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  color: var(--texto-secundario);
  font-size: 13px;
}
</style>
