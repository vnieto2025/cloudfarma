<script setup>
import { onMounted, ref } from 'vue'
import { post } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { llavesDisponibles, usarLlave } from '@/utils/llaves'

// Segundo paso del ingreso (F1-02 §3): escribir el código TOTP o, si el rol lo exige y aún no lo tiene, configurarlo
const props = defineProps({
  paso: { type: String, required: true },
  reto: { type: String, required: true },
  llave: { type: Boolean, default: false },
})
const emit = defineEmits(['listo', 'cancelar'])
const auth = useAuthStore()

const codigo = ref('')
const qr = ref(null)
const error = ref('')
const enviando = ref(false)

// Con una llave registrada, huella, rostro o PIN en vez del código. El código siempre sigue sirviendo
const conLlave = props.llave && llavesDisponibles()
async function entrarConLlave() {
  error.value = ''
  enviando.value = true
  try {
    const { data } = await post('/auth/2fa/llave/opciones', { reto: props.reto })
    const credencial = await usarLlave(data.opciones)
    await auth.recibir((await post('/auth/2fa/llave', { reto: props.reto, reto_id: data.reto_id, credencial })).data)
    emit('listo')
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}

onMounted(async () => {
  if (props.paso !== 'configurar_2fa') return
  try {
    qr.value = (await post('/auth/2fa/preparar_ingreso', { reto: props.reto })).data
  } catch (e) {
    error.value = e.message
  }
})

async function confirmar() {
  error.value = ''
  enviando.value = true
  try {
    const ruta = props.paso === 'configurar_2fa' ? '/auth/2fa/activar_ingreso' : '/auth/2fa'
    const { data } = await post(ruta, { reto: props.reto, codigo: codigo.value.replace(/\D/g, '') })
    await auth.recibir(data)
    emit('listo')
  } catch (e) {
    error.value = e.message
    codigo.value = ''
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <div class="segundo-paso">
    <template v-if="paso === 'configurar_2fa'">
      <h1>Activa la verificación en dos pasos</h1>
      <p class="muted">Tu rol lo exige. Abre Google Authenticator, Microsoft Authenticator o Authy y escanea este código.</p>
      <!-- eslint-disable-next-line vue/no-v-html -- SVG generado por el servidor a partir del URI otpauth -->
      <div v-if="qr" class="qr" role="img" aria-label="Código QR para la aplicación de autenticación" v-html="qr.qr_svg" />
      <details v-if="qr" class="manual">
        <summary>No puedo escanear</summary>
        <p>Escribe esta clave en la aplicación: <code>{{ qr.secreto }}</code></p>
      </details>
    </template>
    <template v-else>
      <h1>Verificación en dos pasos</h1>
      <template v-if="conLlave">
        <button class="btn btn-bloque" type="button" :disabled="enviando" @click="entrarConLlave">Usar mi llave de acceso</button>
        <p class="muted">O escribe el código de 6 dígitos de tu aplicación de autenticación.</p>
      </template>
      <p v-else class="muted">Escribe el código de 6 dígitos de tu aplicación de autenticación.</p>
    </template>

    <form class="formulario" @submit.prevent="confirmar">
      <div class="field">
        <label for="codigo-2fa">Código de 6 dígitos</label>
        <input id="codigo-2fa" v-model="codigo" class="input codigo" inputmode="numeric" autocomplete="one-time-code"
               maxlength="7" required autofocus>
      </div>
      <p v-if="error" class="error-form" role="alert">{{ error }}</p>
      <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">
        {{ paso === 'configurar_2fa' ? 'Activar y entrar' : 'Entrar' }}
      </button>
    </form>
    <button class="enlace" type="button" @click="emit('cancelar')">Volver</button>
  </div>
</template>

<style scoped>
.segundo-paso,
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

h1 {
  font-size: 22px;
}

.qr {
  align-self: center;
  width: 12rem;
}

.qr :deep(svg) {
  display: block;
  width: 100%;
  height: auto;
}

.manual {
  font-size: 13px;
}

.manual code {
  word-break: break-all;
  font-weight: 700;
}

.codigo {
  font: 600 22px var(--fuente-titulo);
  letter-spacing: 0.3em;
  text-align: center;
}

.enlace {
  align-self: flex-start;
}
</style>
