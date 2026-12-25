<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { post } from '@/services/api'
import { primeraPantalla } from '@/router'
import PanelAcceso from '@/components/PanelAcceso.vue'
import SegundoPaso from '@/components/SegundoPaso.vue'

// Ingreso (F1-02 §3 y §9): correo y clave → elegir droguería si hace falta → 2FA → la app
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const modo = ref('ingresar') // ingresar | elegir | segundo | recuperar | recuperado
const correo = ref('')
const clave = ref('')
const empresas = ref([])
const paso = ref(null)
const error = ref('')
const enviando = ref(false)

function entrar() {
  const destino = typeof route.query.r === 'string' && route.query.r.startsWith('/') ? route.query.r : primeraPantalla(auth)
  router.replace(destino)
}

async function ingresar(empresaId = null) {
  error.value = ''
  enviando.value = true
  try {
    const siguiente = await auth.ingresar(correo.value.trim(), clave.value, empresaId)
    if (!siguiente) return entrar()
    if (siguiente.elegir_empresa) {
      empresas.value = siguiente.elegir_empresa
      modo.value = 'elegir'
    } else {
      paso.value = siguiente
      modo.value = 'segundo'
    }
  } catch (e) {
    error.value = e.message
    if (modo.value === 'elegir') modo.value = 'ingresar'
  } finally {
    enviando.value = false
  }
}

async function recuperar() {
  error.value = ''
  enviando.value = true
  try {
    await post('/auth/recuperar', { correo: correo.value.trim() })
    modo.value = 'recuperado'
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}

function volver() {
  modo.value = 'ingresar'
  clave.value = ''
  error.value = ''
}
</script>

<template>
  <PanelAcceso>
    <template v-if="modo === 'ingresar'">
      <h1>Ingresa a tu droguería</h1>
      <form class="formulario" @submit.prevent="ingresar()">
        <div class="field">
          <label for="correo">Correo</label>
          <input id="correo" v-model="correo" class="input" type="email" autocomplete="username" required autofocus>
        </div>
        <div class="field">
          <label for="clave">Clave</label>
          <input id="clave" v-model="clave" class="input" type="password" autocomplete="current-password" required>
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">Ingresar</button>
      </form>
      <div class="pie">
        <button class="enlace" type="button" @click="modo = 'recuperar'; error = ''">¿Olvidaste tu clave?</button>
        <RouterLink :to="{ name: 'registro' }" class="enlace-texto">Registrar mi droguería</RouterLink>
        <RouterLink :to="{ name: 'estado' }" class="enlace-texto">Estado del servicio</RouterLink>
      </div>
    </template>

    <template v-else-if="modo === 'elegir'">
      <h1>¿A qué droguería entras?</h1>
      <p class="muted">Tu correo está en varias droguerías.</p>
      <div class="formulario">
        <button v-for="empresa in empresas" :key="empresa.empresa_id" class="btn btn-secundario btn-bloque" type="button"
                :disabled="enviando" @click="ingresar(empresa.empresa_id)">{{ empresa.nombre }}</button>
      </div>
      <p v-if="error" class="error-form" role="alert">{{ error }}</p>
      <button class="enlace" type="button" @click="volver">Usar otro correo</button>
    </template>

    <SegundoPaso v-else-if="modo === 'segundo'" :paso="paso.paso" :reto="paso.reto" :llave="paso.llave" @listo="entrar" @cancelar="volver" />

    <template v-else-if="modo === 'recuperar'">
      <h1>Recupera tu clave</h1>
      <p class="muted">Te enviamos un enlace para crear una clave nueva. Vence en 30 minutos.</p>
      <form class="formulario" @submit.prevent="recuperar">
        <div class="field">
          <label for="correo-recuperar">Correo</label>
          <input id="correo-recuperar" v-model="correo" class="input" type="email" autocomplete="username" required autofocus>
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="btn btn-bloque" type="submit" :disabled="enviando">Enviar enlace</button>
      </form>
      <button class="enlace" type="button" @click="volver">Volver al ingreso</button>
    </template>

    <template v-else>
      <h1>Revisa tu correo</h1>
      <p class="muted" role="status">Si {{ correo }} está registrado, te llegará un enlace para cambiar la clave.</p>
      <button class="btn btn-secundario btn-bloque" type="button" @click="volver">Volver al ingreso</button>
    </template>
  </PanelAcceso>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.pie {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
}

.enlace {
  align-self: flex-start;
}

.enlace-texto {
  font-size: 13px;
  font-weight: 600;
}
</style>
