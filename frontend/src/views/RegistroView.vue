<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { post } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PanelAcceso from '@/components/PanelAcceso.vue'
import SegundoPaso from '@/components/SegundoPaso.vue'

// Alta de una droguería (F1-02 §2): formulario → correo de verificación → clave → 2FA → primeros pasos.
// La misma vista atiende el enlace del correo (/registro/verificar?t=...)
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const verificando = computed(() => route.name === 'registro-verificar')
const token = String(route.query.t || '')
const form = ref({ nit: '', dv: '', razon_social: '', nombre_comercial: '', admin_nombre: '', admin_correo: '', telefono: '',
                   sede_nombre: 'Sede principal', acepta_terminos: false })
const enviado = ref(false)
const registro = ref(null)
const clave = ref('')
const confirmacion = ref('')
const paso = ref(null)
const error = ref('')
const enviando = ref(false)

onMounted(async () => {
  if (!verificando.value) return
  try {
    registro.value = (await post('/registro/verificar', { token })).data
  } catch (e) {
    error.value = e.message
  }
})

async function solicitar() {
  error.value = ''
  enviando.value = true
  try {
    await post('/registro/solicitar', { ...form.value, nit: form.value.nit.replace(/\D/g, ''), dv: Number(form.value.dv),
                                        telefono: form.value.telefono || null })
    enviado.value = true
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}

async function completar() {
  error.value = ''
  if (clave.value !== confirmacion.value) {
    error.value = 'Las dos claves no coinciden.'
    return
  }
  enviando.value = true
  try {
    const { data } = await post('/registro/completar', { token, clave: clave.value })
    const siguiente = await auth.recibir(data)
    if (!siguiente) return router.replace({ name: 'tablero' })
    paso.value = siguiente
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <PanelAcceso :ancho="verificando ? '26rem' : '38rem'">
    <template v-if="verificando">
      <SegundoPaso v-if="paso" :paso="paso.paso" :reto="paso.reto" @listo="router.replace({ name: 'tablero' })"
                   @cancelar="router.replace({ name: 'ingresar' })" />
      <template v-else-if="registro">
        <h1>Crea tu clave</h1>
        <p class="muted">{{ registro.nombre }} · {{ registro.nombre_comercial }}<br>{{ registro.correo }}</p>
        <form class="formulario" @submit.prevent="completar">
          <div class="field">
            <label for="r-clave">Clave</label>
            <input id="r-clave" v-model="clave" class="input" type="password" autocomplete="new-password" minlength="10" required autofocus>
            <small class="muted">Mínimo 10 caracteres. Luego activarás la verificación en dos pasos.</small>
          </div>
          <div class="field">
            <label for="r-confirmar">Repite la clave</label>
            <input id="r-confirmar" v-model="confirmacion" class="input" type="password" autocomplete="new-password" required>
          </div>
          <p v-if="error" class="error-form" role="alert">{{ error }}</p>
          <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">Crear la droguería</button>
        </form>
      </template>
      <template v-else-if="error">
        <h1>Este enlace ya no sirve</h1>
        <p class="muted" role="alert">{{ error }}</p>
        <RouterLink :to="{ name: 'ingresar' }" class="btn btn-secundario btn-bloque">Ir al ingreso</RouterLink>
      </template>
    </template>

    <template v-else-if="enviado">
      <h1>Revisa tu correo</h1>
      <p class="muted" role="status">Enviamos a {{ form.admin_correo }} un enlace para confirmar el registro y crear tu clave.
        Vence en 24 horas.</p>
      <RouterLink :to="{ name: 'ingresar' }" class="btn btn-secundario btn-bloque">Volver al ingreso</RouterLink>
    </template>

    <template v-else>
      <h1>Registra tu droguería</h1>
      <p class="muted">30 días de prueba. Sin tarjeta.</p>
      <form class="formulario" @submit.prevent="solicitar">
        <p class="etiqueta-seccion">Empresa</p>
        <div class="fila nit">
          <div class="field">
            <label for="r-nit">NIT</label>
            <input id="r-nit" v-model="form.nit" class="input" inputmode="numeric" required maxlength="15" placeholder="900123456">
          </div>
          <div class="field">
            <label for="r-dv">DV</label>
            <input id="r-dv" v-model="form.dv" class="input" inputmode="numeric" required maxlength="1">
          </div>
        </div>
        <div class="field">
          <label for="r-razon">Razón social</label>
          <input id="r-razon" v-model="form.razon_social" class="input" required maxlength="150">
        </div>
        <div class="fila">
          <div class="field">
            <label for="r-comercial">Nombre comercial</label>
            <input id="r-comercial" v-model="form.nombre_comercial" class="input" required maxlength="80">
          </div>
          <div class="field">
            <label for="r-sede">Nombre de la primera sede</label>
            <input id="r-sede" v-model="form.sede_nombre" class="input" required maxlength="60">
          </div>
        </div>
        <p class="etiqueta-seccion">Administrador</p>
        <div class="field">
          <label for="r-admin">Nombre</label>
          <input id="r-admin" v-model="form.admin_nombre" class="input" required maxlength="80" autocomplete="name">
        </div>
        <div class="fila">
          <div class="field">
            <label for="r-correo">Correo</label>
            <input id="r-correo" v-model="form.admin_correo" class="input" type="email" required autocomplete="email">
          </div>
          <div class="field">
            <label for="r-telefono">Teléfono</label>
            <input id="r-telefono" v-model="form.telefono" class="input" inputmode="tel" maxlength="20" autocomplete="tel">
          </div>
        </div>
        <label class="check">
          <input v-model="form.acepta_terminos" type="checkbox" required>
          Acepto los términos del servicio y la política de tratamiento de datos.
        </label>
        <p v-if="error" class="error-form" role="alert">{{ error }}</p>
        <button class="btn btn-bloque" type="submit" :disabled="enviando" :aria-busy="enviando">Registrar</button>
      </form>
      <RouterLink :to="{ name: 'ingresar' }" class="volver">Ya tengo cuenta</RouterLink>
    </template>
  </PanelAcceso>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.fila {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.fila.nit {
  grid-template-columns: 1fr 5rem;
}

.check {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
}

.volver {
  font-size: 13px;
  font-weight: 600;
}

@media (max-width: 520px) {
  .fila {
    grid-template-columns: 1fr;
  }
}
</style>
