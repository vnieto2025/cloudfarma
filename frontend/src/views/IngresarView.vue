<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

// Ingreso (F1-02 §9): correo y clave; si el correo está en varias droguerías, se elige una
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const correo = ref('')
const clave = ref('')
const empresas = ref(null)
const error = ref('')
const enviando = ref(false)

async function ingresar(empresaId = null) {
  error.value = ''
  enviando.value = true
  try {
    const eleccion = await auth.ingresar(correo.value.trim(), clave.value, empresaId)
    if (eleccion) {
      empresas.value = eleccion.elegir_empresa
      return
    }
    router.replace(typeof route.query.r === 'string' && route.query.r.startsWith('/') ? route.query.r : { name: 'tablero' })
  } catch (e) {
    error.value = e.message
    empresas.value = null
  } finally {
    enviando.value = false
  }
}

function volver() {
  empresas.value = null
  clave.value = ''
}
</script>

<template>
  <main class="pagina">
    <section class="panel">
      <div class="logo">
        <span class="logo-cuadro" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 5v14M5 12h14" /></svg>
        </span>
        <span>CloudFarma</span>
      </div>

      <template v-if="!empresas">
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
      </template>

      <template v-else>
        <h1>¿A qué droguería entras?</h1>
        <p class="muted">Tu correo está en varias droguerías.</p>
        <div class="empresas">
          <button v-for="empresa in empresas" :key="empresa.empresa_id" class="btn btn-secundario btn-bloque" type="button"
                  :disabled="enviando" @click="ingresar(empresa.empresa_id)">{{ empresa.nombre }}</button>
        </div>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="enlace" type="button" @click="volver">Usar otro correo</button>
      </template>
    </section>
  </main>
</template>

<style scoped>
.pagina {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 24px 16px;
  background: linear-gradient(160deg, var(--marca-oscuro) 0 38%, var(--fondo) 38%);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
  width: min(100%, 26rem);
  padding: 32px 28px;
  border: 1px solid var(--borde);
  border-radius: 16px;
  background: var(--superficie);
  box-shadow: 0 18px 40px rgba(15, 42, 36, 0.12);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  font: 700 22px var(--fuente-titulo);
}

.logo-cuadro {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--menta);
  color: var(--marca-oscuro);
}

.logo-cuadro svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 3;
  stroke-linecap: round;
}

h1 {
  font-size: 24px;
  font-weight: 700;
}

.formulario,
.empresas {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.enlace {
  align-self: flex-start;
}
</style>
