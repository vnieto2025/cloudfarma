<script setup>
import { ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'

// Mi cuenta: datos del usuario y su verificación en dos pasos (opcional para los roles que no la exigen)
const auth = useAuthStore()
const { busy, attempt } = useAction()

const qr = ref(null)
const codigo = ref('')
const quitar = ref(null)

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

.qr {
  width: 12rem;
}

.qr :deep(svg) {
  display: block;
  width: 100%;
  height: auto;
}
</style>
