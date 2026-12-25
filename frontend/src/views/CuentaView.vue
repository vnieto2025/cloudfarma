<script setup>
import { onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatFechaHora } from '@/utils/format'
import { crearLlave, llavesDisponibles } from '@/utils/llaves'
import PageHeader from '@/components/PageHeader.vue'

// Mi cuenta: datos del usuario y su verificación en dos pasos (opcional para los roles que no la exigen)
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const qr = ref(null)
const codigo = ref('')
const quitar = ref(null)

// Llaves de acceso (F4-01 tarea 7.1): solo con el código ya activo, que queda de respaldo
const llaves = ref([])
const nueva = ref(null)
const quitarLlave = ref(null)

async function cargarLlaves() {
  llaves.value = auth.usuario?.mfa_activo ? (await quiet(() => postData('/llave/list'))) || [] : []
}
onMounted(cargarLlaves)

async function registrarLlave() {
  const r = await attempt(async () => {
    const { reto_id, opciones } = await postData('/llave/opciones', { clave: nueva.value.clave })
    return postData('/llave/registrar', { reto_id, nombre: nueva.value.nombre, credencial: await crearLlave(opciones) })
  }, { success: 'Llave de acceso registrada.' })
  if (!r) return
  nueva.value = null
  await cargarLlaves()
}

async function confirmarQuitarLlave() {
  const r = await attempt(() => postData('/llave/quitar', { llave_id: quitarLlave.value.id, clave: quitarLlave.value.clave }), { success: 'Llave de acceso eliminada.' })
  if (r === undefined) return
  quitarLlave.value = null
  await cargarLlaves()
}

async function preparar() {
  qr.value = await attempt(() => postData('/auth/2fa/preparar'))
}

async function activar() {
  const r = await attempt(() => postData('/auth/2fa/activar', { codigo: codigo.value.replace(/\D/g, '') }),
    { success: 'Verificación en dos pasos activada.' })
  if (r === undefined) return
  qr.value = null
  codigo.value = ''
  await auth.recargar()
}

async function desactivar() {
  const r = await attempt(() => postData('/auth/2fa/desactivar', { clave: quitar.value.clave, codigo: quitar.value.codigo.replace(/\D/g, '') }),
    { success: 'Verificación en dos pasos desactivada.' })
  if (r === undefined) return
  quitar.value = null
  await auth.recargar()
  await cargarLlaves()
}
</script>

<template>
  <div>
    <PageHeader :titulo="auth.usuario?.nombre || 'Mi cuenta'" :subtitulo="auth.usuario?.correo" contexto="Mi cuenta" />
    <div class="dos-tercios">
      <section class="tarjeta" aria-labelledby="t-2fa">
        <h2 id="t-2fa">Verificación en dos pasos</h2>
        <p class="muted">Además de la clave, pide un código de tu celular al ingresar.</p>
        <p><span class="badge" :class="auth.usuario?.mfa_activo ? 'verde' : 'ambar'">{{ auth.usuario?.mfa_activo ? 'Activa' : 'Inactiva' }}</span></p>

        <template v-if="!auth.usuario?.mfa_activo">
          <button v-if="!qr" class="btn" type="button" :disabled="busy" @click="preparar">Activar</button>
          <form v-else class="formulario" @submit.prevent="activar">
            <p class="muted">Escanea el código con Google Authenticator, Microsoft Authenticator o Authy.</p>
            <!-- eslint-disable-next-line vue/no-v-html -- SVG generado por el servidor -->
            <div class="qr" role="img" aria-label="Código QR para la aplicación de autenticación" v-html="qr.qr_svg" />
            <details><summary>No puedo escanear</summary><p>Clave: <code>{{ qr.secreto }}</code></p></details>
            <div class="field">
              <label for="c-codigo">Código de 6 dígitos</label>
              <input id="c-codigo" v-model="codigo" class="input" inputmode="numeric" maxlength="7" required>
            </div>
            <button class="btn" type="submit" :disabled="busy">Confirmar</button>
          </form>
        </template>
        <template v-else>
          <button v-if="!quitar" class="btn btn-secundario" type="button" @click="quitar = { clave: '', codigo: '' }">Desactivar</button>
          <form v-else class="formulario" @submit.prevent="desactivar">
            <div class="field"><label for="q-clave">Tu clave</label><input id="q-clave" v-model="quitar.clave" class="input" type="password" required></div>
            <div class="field"><label for="q-codigo">Código de 6 dígitos</label><input id="q-codigo" v-model="quitar.codigo" class="input" inputmode="numeric" maxlength="7" required></div>
            <div class="form-actions">
              <button class="btn btn-secundario" type="button" @click="quitar = null">Cancelar</button>
              <button class="btn" type="submit" :disabled="busy">Desactivar</button>
            </div>
          </form>

          <h3 id="t-llaves">Llaves de acceso</h3>
          <p class="muted">Entra con tu huella, tu rostro, el PIN del equipo o una llave USB en vez de escribir el código. Si la pierdes, el código sigue sirviendo.</p>
          <ul v-if="llaves.length" class="lista-datos" aria-labelledby="t-llaves">
            <li v-for="l in llaves" :key="l.id">
              <span><strong>{{ l.nombre }}</strong><br>{{ l.ultimo_uso ? `Usada ${formatFechaHora(l.ultimo_uso)}` : `Creada ${formatFechaHora(l.creado_en)}` }}</span>
              <button class="btn btn-secundario btn-sm" type="button" :aria-label="`Quitar ${l.nombre}`" @click="quitarLlave = { ...l, clave: '' }">Quitar</button>
            </li>
          </ul>
          <form v-if="quitarLlave" class="formulario" @submit.prevent="confirmarQuitarLlave">
            <div class="field"><label for="ql-clave">Tu clave para quitar «{{ quitarLlave.nombre }}»</label><input id="ql-clave" v-model="quitarLlave.clave" class="input" type="password" autocomplete="current-password" required autofocus></div>
            <div class="form-actions">
              <button class="btn btn-secundario" type="button" @click="quitarLlave = null">Cancelar</button>
              <button class="btn" type="submit" :disabled="busy">Quitar llave</button>
            </div>
          </form>
          <template v-else-if="llavesDisponibles()">
            <button v-if="!nueva" class="btn btn-secundario" type="button" @click="nueva = { nombre: '', clave: '' }">Agregar llave</button>
            <form v-else class="formulario" @submit.prevent="registrarLlave">
              <div class="field"><label for="l-nombre">Nombre de la llave</label><input id="l-nombre" v-model="nueva.nombre" class="input" required minlength="2" maxlength="60" placeholder="Portátil de la oficina"></div>
              <div class="field"><label for="l-clave">Tu clave</label><input id="l-clave" v-model="nueva.clave" class="input" type="password" autocomplete="current-password" required></div>
              <div class="form-actions">
                <button class="btn btn-secundario" type="button" @click="nueva = null">Cancelar</button>
                <button class="btn" type="submit" :disabled="busy">Registrar llave</button>
              </div>
            </form>
          </template>
          <p v-else class="muted">En esta dirección o navegador no se pueden registrar llaves: hace falta abrir CloudFarma con su dominio y HTTPS.</p>
        </template>
      </section>

      <aside class="tarjeta" aria-labelledby="t-datos">
        <h2 id="t-datos">Tu acceso</h2>
        <ul class="lista-datos">
          <li><span>Droguería</span><strong>{{ auth.usuario?.empresa?.nombre }}</strong></li>
          <li><span>Rol</span><strong>{{ auth.usuario?.roles?.map((r) => r.nombre).join(', ') }}</strong></li>
          <li><span>Sedes</span><strong>{{ auth.usuario?.sedes?.map((s) => s.nombre).join(', ') }}</strong></li>
          <li><span>Terminal</span><strong>{{ auth.usuario?.terminal?.nombre || 'Sin terminal verificada' }}</strong></li>
        </ul>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 22rem;
}

h3 {
  margin: 22px 0 4px;
  font-size: 16px;
}

.qr {
  width: 12rem;
}

.qr :deep(svg) {
  display: block;
  width: 100%;
  height: auto;
}
</style>
