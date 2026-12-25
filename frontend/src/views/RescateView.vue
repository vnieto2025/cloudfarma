<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { post } from '@/services/api'
import PanelAcceso from '@/components/PanelAcceso.vue'

// Rescate del segundo factor (F4-01 tarea 7.6): soporte lo inició y la persona lo confirma con su clave
const token = String(useRoute().query.t || '')
const enlace = ref(null)
const clave = ref('')
const error = ref('')
const invalido = ref('')
const listo = ref('')
const enviando = ref(false)

onMounted(async () => {
  try {
    const { data } = await post('/auth/enlace', { token })
    if (data.tipo !== 'rescate_2fa') invalido.value = 'El enlace no es de este trámite.'
    else enlace.value = data
  } catch (e) {
    invalido.value = e.message
  }
})

async function confirmar() {
  error.value = ''
  enviando.value = true
  try {
    listo.value = (await post('/auth/rescate', { token, clave: clave.value })).message
  } catch (e) {
    error.value = e.message
    clave.value = ''
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <PanelAcceso>
    <template v-if="listo">
      <h1>Verificación retirada</h1>
      <p role="status">{{ listo }}</p>
      <RouterLink :to="{ name: 'ingresar' }" class="btn btn-bloque">Ir al ingreso</RouterLink>
    </template>
    <template v-else-if="invalido">
      <h1>Este enlace ya no sirve</h1>
      <p class="muted" role="alert">{{ invalido }}</p>
      <RouterLink :to="{ name: 'ingresar' }" class="btn btn-secundario btn-bloque">Ir al ingreso</RouterLink>
    </template>
    <template v-else-if="enlace">
      <h1>Quitar la verificación en dos pasos</h1>
      <p class="muted">{{ enlace.nombre }} · {{ enlace.empresa }}<br>{{ enlace.correo }}</p>
      <p>Hazlo solo si perdiste tu celular y tú se lo pediste a soporte. Se cierran tus sesiones y se quitan tus llaves de acceso; al ingresar configuras un código nuevo.</p>
      <form class="formulario" @submit.prevent="confirmar">
        <div class="field">
          <label for="rescate-clave">Tu clave</label>
          <input id="rescate-clave" v-model="clave" class="input" type="password" autocomplete="current-password" required autofocus>
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">Confirmar y quitar</button>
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
