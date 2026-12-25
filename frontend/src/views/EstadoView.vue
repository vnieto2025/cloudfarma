<script setup>
import { computed, onMounted, ref } from 'vue'
import { post } from '@/services/api'
import { formatFechaHora } from '@/utils/format'
import PanelAcceso from '@/components/PanelAcceso.vue'

// Página de estado (F4-01 tarea 7.7): pública, para saber si el problema es de CloudFarma o del internet del local
const datos = ref(null)
const problema = ref('')
const revisando = ref(false)

const NOMBRES = { aplicacion: 'Aplicación', base_de_datos: 'Base de datos', facturacion: 'Envío de facturación electrónica' }
const ESTADOS = { operativo: ['Funciona', 'verde'], degradado: ['Con demora', 'ambar'], caido: ['No responde', 'rojo'], desconocido: ['Sin datos', ''] }
const titulo = computed(() => {
  if (problema.value) return 'No hay conexión con CloudFarma'
  if (!datos.value) return 'Estado del servicio'
  return datos.value.general === 'operativo' ? 'Todo funciona' : 'Hay un problema en CloudFarma'
})

async function revisar() {
  revisando.value = true
  problema.value = ''
  try {
    datos.value = (await post('/estado')).data
  } catch (e) {
    datos.value = null
    problema.value = e.status ? e.message : 'Revisa el internet de este equipo. Si otras páginas abren, el problema es nuestro y ya lo estamos viendo. La caja sigue vendiendo sin conexión.'
  } finally {
    revisando.value = false
  }
}
onMounted(revisar)
</script>

<template>
  <PanelAcceso>
    <div role="status"><h1>{{ titulo }}</h1></div>
    <p v-if="problema">{{ problema }}</p>
    <template v-if="datos">
      <ul class="lista-datos">
        <li v-for="(estado, clave) in datos.servicios" :key="clave">
          <span>{{ NOMBRES[clave] || clave }}</span>
          <span class="badge" :class="ESTADOS[estado]?.[1]">{{ ESTADOS[estado]?.[0] || estado }}</span>
        </li>
      </ul>
      <p v-if="datos.servicios.facturacion === 'degradado'">Las ventas siguen normales. Las facturas pendientes se envían solas cuando el proveedor responda.</p>
      <p class="muted">Revisado {{ formatFechaHora(datos.revisado_en) }}</p>
    </template>
    <button class="btn btn-secundario btn-bloque" type="button" :disabled="revisando" @click="revisar">Revisar de nuevo</button>
    <RouterLink :to="{ name: 'ingresar' }">Ir al ingreso</RouterLink>
  </PanelAcceso>
</template>
