<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { post } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { crearLector } from '@/utils/escaner'
import { pitidoError, pitidoOk } from '@/utils/sonido'
import { imprimirPrueba } from '@/utils/tiquete'
import { llaveDelEquipo } from '@/utils/llaves'

// Configuración → Diagnóstico (F4-01 tarea 7.7): probar lector, impresora y conexión de este equipo sin hacer una venta
const auth = useAuthStore()

// ---------- Lector ----------
const campo = ref(null)
const lectura = ref(null)
let golpes = []
function anotar(e) {
  if (e.key.length === 1) golpes.push(e.timeStamp)
}
const lector = crearLector({
  buscador: () => campo.value,
  alEscanear(codigo) {
    const tiempos = golpes.slice(-codigo.length)
    const pausa = tiempos.length > 1 ? (tiempos.at(-1) - tiempos[0]) / (tiempos.length - 1) : 0
    lectura.value = { ok: true, codigo, texto: `${codigo.length} caracteres, ${Math.round(pausa)} ms entre teclas, termina en Enter.` }
    campo.value.value = ''
    golpes = []
    pitidoOk()
  },
})
// Si crearLector no lo tomó como escaneo, el Enter llega hasta el campo: se escribió despacio
function lento() {
  if (!campo.value.value) return
  lectura.value = { ok: false, codigo: campo.value.value, texto: 'Llegó como si lo escribiera una persona. Si lo leyó el lector, quítale la pausa entre caracteres en su configuración.' }
  campo.value.value = ''
  golpes = []
  pitidoError()
}

// ---------- Impresora ----------
const impreso = ref(false)
function imprimir() {
  imprimirPrueba({ empresa: auth.usuario?.empresa?.nombre, terminal: auth.usuario?.terminal?.nombre || 'Sin terminal' }, () => { impreso.value = true })
}

// ---------- Conexión ----------
const conexion = ref(null)
const midiendo = ref(false)
const calidad = computed(() => {
  if (!conexion.value) return null
  if (conexion.value.error) return ['Sin conexión', 'rojo']
  return conexion.value.ms < 300 ? ['Buena', 'verde'] : conexion.value.ms < 1000 ? ['Lenta', 'ambar'] : ['Muy lenta', 'rojo']
})
async function medir() {
  midiendo.value = true
  const tiempos = []
  try {
    for (let i = 0; i < 5; i++) {
      const inicio = performance.now()
      await post('/auth/yo')
      tiempos.push(performance.now() - inicio)
    }
    conexion.value = { ms: Math.round(tiempos.sort((a, b) => a - b)[2]) }
  } catch (e) {
    conexion.value = { error: e.message }
  } finally {
    midiendo.value = false
  }
}

const equipo = ref([])
onMounted(async () => {
  window.addEventListener('keydown', anotar, true)
  lector.iniciar()
  const sinInternet = Boolean(navigator.serviceWorker?.controller)
  equipo.value = [
    ['Terminal', auth.usuario?.terminal?.nombre || 'Sin terminal verificada'],
    ['Pantalla', `${window.innerWidth} × ${window.innerHeight}`],
    ['Conexión segura (HTTPS)', window.isSecureContext ? 'Sí' : 'No: sin cámara, llaves ni caja sin internet'],
    ['Abre sin internet', sinInternet ? 'Sí' : 'Aún no: recarga la página una vez'],
    ['Huella, rostro o PIN', (await llaveDelEquipo()) ? 'Disponible' : 'No disponible'],
  ]
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', anotar, true)
  lector.detener()
})
</script>

<template>
  <div class="rejilla">
    <section class="tarjeta panel" aria-labelledby="d-lector">
      <h2 id="d-lector">Lector de códigos</h2>
      <p class="muted">Escanea cualquier producto. No se vende ni se busca nada.</p>
      <div class="field">
        <label for="d-codigo">Escanea aquí</label>
        <input id="d-codigo" ref="campo" class="input" autocomplete="off" @keydown.enter.prevent="lento">
      </div>
      <div v-if="lectura" role="status">
        <p><span class="badge" :class="lectura.ok ? 'verde' : 'ambar'">{{ lectura.ok ? 'Lector listo' : 'Revisar el lector' }}</span> <strong class="codigo">{{ lectura.codigo }}</strong></p>
        <p>{{ lectura.texto }}</p>
      </div>
    </section>

    <section class="tarjeta panel" aria-labelledby="d-impresora">
      <h2 id="d-impresora">Impresora de tiquetes</h2>
      <p class="muted">Imprime un tiquete de prueba de 80 mm.</p>
      <button class="btn" type="button" @click="imprimir">Imprimir prueba</button>
      <div v-if="impreso" role="status">
        <p>Revisa en el papel:</p>
        <ul>
          <li>La regla llega de lado a lado, sin cortarse.</li>
          <li>Se leen bien las tildes, la ñ y el signo $.</li>
          <li>El tiquete sale sin márgenes grandes ni encabezado del navegador.</li>
        </ul>
      </div>
    </section>

    <section class="tarjeta panel" aria-labelledby="d-conexion">
      <h2 id="d-conexion">Conexión</h2>
      <p class="muted">Tiempo de respuesta entre este equipo y CloudFarma.</p>
      <button class="btn" type="button" :disabled="midiendo" @click="medir">{{ midiendo ? 'Midiendo…' : 'Medir conexión' }}</button>
      <p v-if="conexion" role="status"><span class="badge" :class="calidad[1]">{{ calidad[0] }}</span> {{ conexion.error || `${conexion.ms} ms` }}</p>
      <RouterLink :to="{ name: 'estado' }">Ver el estado de CloudFarma</RouterLink>
    </section>

    <section class="tarjeta panel" aria-labelledby="d-equipo">
      <h2 id="d-equipo">Este equipo</h2>
      <ul class="lista-datos">
        <li v-for="[nombre, valor] in equipo" :key="nombre"><span>{{ nombre }}</span><strong>{{ valor }}</strong></li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.rejilla {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
  gap: 16px;
}

.panel {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 12px;
}

.panel p {
  margin: 0;
}

.panel .field,
.panel .lista-datos {
  width: 100%;
}

.codigo {
  word-break: break-all;
}
</style>
