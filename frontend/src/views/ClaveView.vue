<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { post } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { primeraPantalla } from '@/router'
import PanelAcceso from '@/components/PanelAcceso.vue'
import SegundoPaso from '@/components/SegundoPaso.vue'

// Enlace del correo (F1-02 §3): el usuario nuevo define su clave, o quien la olvidó crea una nueva
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const token = String(route.query.t || '')
const enlace = ref(null)
const clave = ref('')
const confirmacion = ref('')
const paso = ref(null)
const error = ref('')
const invalido = ref('')
const enviando = ref(false)

onMounted(async () => {
  try {
    enlace.value = (await post('/auth/enlace', { token })).data
  } catch (e) {
    invalido.value = e.message
  }
})

function entrar() {
  router.replace(primeraPantalla(auth))
}

async function guardar() {
  error.value = ''
  if (clave.value !== confirmacion.value) {
    error.value = 'Las dos claves no coinciden.'
    return
  }
  enviando.value = true
  try {
    const { data } = await post('/auth/definir_clave', { token, clave: clave.value })
    const siguiente = await auth.recibir(data)
    if (!siguiente) return entrar()
    paso.value = siguiente
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <PanelAcceso>
    <template v-if="invalido">
      <h1>Este enlace ya no sirve</h1>
      <p class="muted" role="alert">{{ invalido }}</p>
      <RouterLink :to="{ name: 'ingresar' }" class="btn btn-secundario btn-bloque">Ir al ingreso</RouterLink>
    </template>

    <SegundoPaso v-else-if="paso" :paso="paso.paso" :reto="paso.reto" :llave="paso.llave" @listo="entrar" @cancelar="router.replace({ name: 'ingresar' })" />

    <template v-else-if="enlace">
      <h1>{{ enlace.tipo === 'definir_clave' ? 'Crea tu clave' : 'Crea una clave nueva' }}</h1>
      <p class="muted">{{ enlace.nombre }} · {{ enlace.empresa }}<br>{{ enlace.correo }}</p>
      <form class="formulario" @submit.prevent="guardar">
        <div class="field">
          <label for="clave-nueva">Clave nueva</label>
          <input id="clave-nueva" v-model="clave" class="input" type="password" autocomplete="new-password" minlength="10" required autofocus>
          <small class="muted">Mínimo 10 caracteres. Una frase que solo tú conozcas es más segura y fácil de recordar.</small>
        </div>
        <div class="field">
          <label for="clave-confirmar">Repite la clave</label>
          <input id="clave-confirmar" v-model="confirmacion" class="input" type="password" autocomplete="new-password" required>
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">Guardar clave y entrar</button>
      </form>
    </template>

    <p v-else class="muted">Revisando el enlace…</p>
  </PanelAcceso>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
</style>
