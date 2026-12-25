<script setup>
import { computed, ref } from 'vue'
import { useSoporteStore } from '@/stores/soporte'
import { useAction } from '@/composables/useAction'
import { formatFechaHora } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'
import PanelAcceso from '@/components/PanelAcceso.vue'

// Consola de soporte de CloudFarma (F4-01 tarea 7.6). La usa el equipo de CloudFarma, no las droguerías
const soporte = useSoporteStore()
const { busy, attempt, quiet } = useAction()

const form = ref({ correo: '', clave: '', codigo: '' })
const error = ref('')
const pestana = ref('empresas')
const empresas = ref([])
const errores = ref([])
const salud = ref(null)
const buscar = ref('')
const cambio = ref(null)
const rescate = ref(null)

const ESTADOS = { prueba: ['En prueba', 'ambar'], activa: ['Activa', 'verde'], suspendida: ['Suspendida', 'rojo'], cancelada: ['Cancelada', ''] }
const EFECTOS = {
  prueba: 'Funciona completa.',
  activa: 'Funciona completa.',
  suspendida: 'Sus usuarios siguen entrando, pero se detienen los procesos automáticos: envío de facturas pendientes, alertas y tareas de la noche.',
  cancelada: 'Se cierran todas las sesiones, nadie de la droguería puede ingresar y se detienen los procesos automáticos.',
}
const visibles = computed(() => {
  const t = buscar.value.trim().toLowerCase()
  return empresas.value.filter((e) => !t || e.nombre_comercial.toLowerCase().includes(t) || e.nit.includes(t))
})

const datos = async (ruta, cuerpo) => (await soporte.pedir(ruta, cuerpo)).data

async function ingresar() {
  error.value = ''
  try {
    await soporte.ingresar({ ...form.value, codigo: form.value.codigo.replace(/\D/g, '') })
    form.value = { correo: form.value.correo, clave: '', codigo: '' }
    await abrir('empresas')
  } catch (e) {
    error.value = e.message
    form.value.codigo = ''
  }
}

async function abrir(cual) {
  pestana.value = cual
  if (cual === 'empresas') empresas.value = (await quiet(() => datos('/soporte/empresas'))) || []
  if (cual === 'errores') errores.value = (await quiet(() => datos('/soporte/errores'))) || []
  if (cual === 'salud') salud.value = await quiet(() => datos('/soporte/salud'))
}

async function guardarEstado() {
  const { id, estado, motivo, codigo } = cambio.value
  const r = await attempt(() => soporte.pedir('/soporte/empresa/estado', { empresa_id: id, estado, motivo, codigo: codigo.replace(/\D/g, '') }), { success: 'Estado cambiado.' })
  if (!r) return
  cambio.value = null
  await abrir('empresas')
}

async function abrirRescate(empresa) {
  const administradores = await quiet(() => datos('/soporte/empresa/administradores', { empresa_id: empresa.id }))
  if (administradores) rescate.value = { empresa, administradores, usuario_id: '', motivo: '', verificacion: '', codigo: '' }
}

async function guardarRescate() {
  const { empresa, usuario_id, motivo, verificacion, codigo } = rescate.value
  const r = await attempt(() => soporte.pedir('/soporte/rescatar_2fa', { empresa_id: empresa.id, usuario_id, motivo, verificacion, codigo: codigo.replace(/\D/g, '') }),
    { success: (x) => x.message })
  if (r) rescate.value = null
}

async function resolver(e) {
  if (await attempt(() => soporte.pedir('/soporte/error/resolver', { error_id: e.id }))) await abrir('errores')
}
</script>

<template>
  <PanelAcceso v-if="!soporte.sesion">
    <h1>Consola de soporte</h1>
    <p class="muted">Solo para el equipo de CloudFarma. Si trabajas en una droguería, <RouterLink :to="{ name: 'ingresar' }">ingresa aquí</RouterLink>.</p>
    <form class="formulario" @submit.prevent="ingresar">
      <div class="field"><label for="s-correo">Correo</label><input id="s-correo" v-model="form.correo" class="input" type="email" autocomplete="username" required></div>
      <div class="field"><label for="s-clave">Clave</label><input id="s-clave" v-model="form.clave" class="input" type="password" autocomplete="current-password" required></div>
      <div class="field"><label for="s-codigo">Código de 6 dígitos</label><input id="s-codigo" v-model="form.codigo" class="input" inputmode="numeric" autocomplete="one-time-code" maxlength="7" required></div>
      <p v-if="error" class="error-form" role="alert">{{ error }}</p>
      <button class="btn btn-bloque" type="submit">Ingresar</button>
    </form>
  </PanelAcceso>

  <main v-else class="consola">
    <header class="cabeza-consola">
      <h1>Consola de soporte</h1>
      <span class="muted">{{ soporte.sesion.nombre }} · la sesión vence {{ formatFechaHora(soporte.sesion.vence_en) }}</span>
      <button class="btn btn-secundario btn-sm" type="button" @click="soporte.salir()">Salir</button>
    </header>
    <nav class="chips" aria-label="Secciones de la consola">
      <button v-for="[clave, nombre] in [['empresas', 'Droguerías'], ['errores', 'Errores'], ['salud', 'Salud']]" :key="clave" type="button" class="chip"
              :class="{ activo: pestana === clave }" :aria-pressed="pestana === clave" @click="abrir(clave)">{{ nombre }}</button>
    </nav>

    <section v-if="pestana === 'empresas'" class="tarjeta tarjeta-tabla" aria-labelledby="s-empresas">
      <div class="cabeza">
        <h2 id="s-empresas">Droguerías</h2>
        <input v-model="buscar" class="input buscar" type="search" aria-label="Buscar por nombre o NIT" placeholder="Nombre o NIT">
      </div>
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead><tr><th>Droguería</th><th>Plan</th><th>Estado</th><th>Usuarios</th><th>Último ingreso</th><th><span class="visually-hidden">Acciones</span></th></tr></thead>
          <tbody>
            <tr v-for="e in visibles" :key="e.id">
              <td><strong>{{ e.nombre_comercial }}</strong><small class="sub">NIT {{ e.nit }}</small></td>
              <td>{{ e.plan }}</td>
              <td><span class="badge" :class="ESTADOS[e.estado][1]">{{ ESTADOS[e.estado][0] }}</span></td>
              <td>{{ e.usuarios }}</td>
              <td>{{ formatFechaHora(e.ultimo_ingreso) }}</td>
              <td class="acciones">
                <button class="btn btn-secundario btn-sm" type="button" :aria-label="`Cambiar estado de ${e.nombre_comercial}`" @click="cambio = { ...e, actual: e.estado, motivo: '', codigo: '' }">Cambiar estado</button>
                <button class="btn btn-secundario btn-sm" type="button" :aria-label="`Rescatar 2FA en ${e.nombre_comercial}`" @click="abrirRescate(e)">Rescatar 2FA</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!visibles.length" class="vacio">Ninguna droguería coincide.</p>
      </div>
    </section>

    <section v-else-if="pestana === 'errores'" class="tarjeta" aria-labelledby="s-errores">
      <h2 id="s-errores">Errores sin resolver</h2>
      <p v-if="!errores.length" class="muted">No hay errores sin resolver.</p>
      <article v-for="e in errores" :key="e.id" class="evento">
        <div class="cabeza-evento">
          <strong>{{ e.tipo }}</strong>
          <span class="badge" :class="e.origen === 'servidor' ? 'rojo' : 'ambar'">{{ e.origen === 'servidor' ? 'Servidor' : 'Interfaz' }}</span>
          <span>{{ e.ruta }}</span>
          <span class="muted">{{ e.veces }} {{ e.veces === 1 ? 'vez' : 'veces' }} · última {{ formatFechaHora(e.ultimo_en) }}</span>
          <button class="btn btn-secundario btn-sm" type="button" :disabled="busy" @click="resolver(e)">Marcar resuelto</button>
        </div>
        <p>{{ e.mensaje }}</p>
        <details v-if="e.detalle"><summary>Dónde ocurrió</summary><pre>{{ e.detalle }}</pre></details>
      </article>
    </section>

    <template v-else-if="salud">
      <section class="tarjeta" aria-labelledby="s-cola">
        <h2 id="s-cola">Cola de facturación</h2>
        <p v-if="!salud.cola.length">Al día: ningún documento lleva más de {{ salud.cola_minutos }} minutos sin enviarse.</p>
        <ul v-else class="lista-datos">
          <li v-for="c in salud.cola" :key="c.empresa_id"><span>{{ c.nombre_comercial }}</span><strong>{{ c.documentos }} desde {{ formatFechaHora(c.desde) }}</strong></li>
        </ul>
        <p v-if="salud.correo === 'consola'" class="aviso">El servidor no tiene correo configurado: los mensajes quedan en un archivo y no llegan a nadie.</p>
      </section>
      <section class="tarjeta" aria-labelledby="s-tiempos">
        <h2 id="s-tiempos">Tiempo de respuesta</h2>
        <p>Caja: el 95 % responde en <strong>{{ salud.tiempos.caja_p95 }} ms</strong> o menos (meta {{ salud.tiempos.meta_ms }} ms, {{ salud.tiempos.caja_muestras }} mediciones desde {{ formatFechaHora(salud.tiempos.desde) }}).</p>
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Ruta</th><th>95 % en (ms)</th><th>Mediciones</th></tr></thead>
            <tbody><tr v-for="r in salud.tiempos.rutas" :key="r.ruta"><td>{{ r.ruta }}</td><td>{{ r.p95 }}</td><td>{{ r.muestras }}</td></tr></tbody>
          </table>
        </div>
      </section>
    </template>

    <AppModal :open="!!cambio" :title="`Estado de ${cambio?.nombre_comercial}`" width="30rem" @close="cambio = null">
      <form v-if="cambio" class="formulario" @submit.prevent="guardarEstado">
        <div class="field">
          <label for="e-estado">Estado</label>
          <select id="e-estado" v-model="cambio.estado" class="input"><option v-for="(v, k) in ESTADOS" :key="k" :value="k">{{ v[0] }}</option></select>
        </div>
        <p class="muted">{{ EFECTOS[cambio.estado] }}</p>
        <div class="field"><label for="e-motivo">Motivo</label><input id="e-motivo" v-model="cambio.motivo" class="input" required minlength="5" maxlength="300"></div>
        <div class="field"><label for="e-codigo">Tu código de 6 dígitos</label><input id="e-codigo" v-model="cambio.codigo" class="input" inputmode="numeric" maxlength="7" autocomplete="one-time-code" required></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="cambio = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy || cambio.estado === cambio.actual">Cambiar estado</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!rescate" :title="`Rescatar 2FA en ${rescate?.empresa.nombre_comercial}`" width="32rem" @close="rescate = null">
      <form v-if="rescate" class="formulario" @submit.prevent="guardarRescate">
        <p class="muted">Para un administrador que perdió su celular. Le llega un enlace al correo registrado y lo confirma con su clave; sin eso no cambia nada.</p>
        <div class="field">
          <label for="r-usuario">Administrador</label>
          <select id="r-usuario" v-model="rescate.usuario_id" class="input" required>
            <option value="" disabled>Elige a la persona</option>
            <option v-for="u in rescate.administradores" :key="u.id" :value="u.id" :disabled="!u.mfa_activo">{{ u.nombre }} · {{ u.correo }}{{ u.mfa_activo ? '' : ' (sin 2FA)' }}</option>
          </select>
        </div>
        <div class="field"><label for="r-motivo">Motivo</label><input id="r-motivo" v-model="rescate.motivo" class="input" required minlength="5" maxlength="300"></div>
        <div class="field"><label for="r-verif">Cómo verificaste quién es</label><textarea id="r-verif" v-model="rescate.verificacion" class="input" rows="3" required minlength="10" maxlength="500" /></div>
        <div class="field"><label for="r-codigo">Tu código de 6 dígitos</label><input id="r-codigo" v-model="rescate.codigo" class="input" inputmode="numeric" maxlength="7" autocomplete="one-time-code" required></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="rescate = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Enviar enlace</button>
        </div>
      </form>
    </AppModal>
  </main>
</template>

<style scoped>
.consola {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 72rem;
  margin: 0 auto;
  padding: 24px 20px 40px;
}

.cabeza-consola,
.cabeza-evento {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
}

.cabeza-consola h1 {
  margin: 0;
  font-size: 24px;
}

.cabeza-consola .btn,
.cabeza-evento .btn {
  margin-left: auto;
}

.formulario {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.formulario p {
  margin: 0;
}

.buscar {
  max-width: 16rem;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.acciones {
  text-align: right;
  white-space: nowrap;
}

.acciones .btn + .btn {
  margin-left: 6px;
}

.evento {
  padding: 14px 0;
  border-top: 1px solid var(--divisor);
}

.evento p {
  margin: 6px 0;
  overflow-wrap: anywhere;
}

pre {
  overflow-x: auto;
  font-size: 12px;
}
</style>
