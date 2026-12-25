<script setup>
import { computed, ref } from 'vue'
import { configurarSupervisor, post } from '@/services/api'
import { llavesDisponibles, usarLlave } from '@/utils/llaves'
import AppModal from '@/components/AppModal.vue'

// Ventana "Autorización del supervisor" (F1-02 §5). Se monta una vez en App.vue; el cliente HTTP la abre
// cuando la API responde REQUIERE_SUPERVISOR y repite la acción con el token que devuelve.
const DESCRIPCIONES = {
  'caja.anular_linea': 'Quitar una línea ya agregada',
  'caja.anular_venta': 'Anular una venta',
  'caja.descuento_manual': 'Descuento manual sobre el umbral',
  'caja.cambiar_precio': 'Cambiar el precio en caja',
  'caja.abrir_cajon': 'Abrir el cajón sin venta',
  'caja.devolucion': 'Devolución',
  'caja.editar_base': 'Editar la base del turno',
  'caja.diferencia_arqueo': 'Cerrar el turno con diferencia en el arqueo',
  'inventario.ajustar': 'Ajuste de inventario',
  'inventario.merma': 'Registrar una merma',
  'inventario.cerrar_conteo': 'Cerrar un conteo y aplicar diferencias',
  'creditos.exceder_cupo': 'Vender a crédito por encima del cupo',
  'creditos.anular_abono': 'Anular un abono',
  'cartera.anular_pago': 'Anular un pago a proveedor',
  'gastos.anular': 'Anular un gasto',
  'promociones.bajo_costo': 'Promoción por debajo del costo',
}

const pedido = ref(null)
const form = ref({})
const error = ref('')
const enviando = ref(false)
let resolver = null

const accion = computed(() => DESCRIPCIONES[pedido.value?.permiso] || pedido.value?.permiso)

function abrir(datos) {
  pedido.value = datos
  form.value = { motivo: '', correo: '', clave: '', codigo: '' }
  error.value = ''
  return new Promise((resolve) => { resolver = resolve })
}

function cerrar(token = null) {
  pedido.value = null
  resolver?.(token)
  resolver = null
}

// El supervisor pone su huella o su PIN en este equipo: reemplaza su clave y su código
const formulario = ref(null)
async function autorizarConLlave() {
  const { motivo, correo } = formulario.value.elements
  if (!motivo.reportValidity() || !correo.reportValidity()) return
  error.value = ''
  enviando.value = true
  try {
    const { data } = await post('/autorizacion/llave', { correo: form.value.correo.trim() })
    const credencial = await usarLlave(data.opciones)
    await enviarAutorizacion({ reto_id: data.reto_id, credencial })
  } catch (e) {
    error.value = e.message
  } finally {
    enviando.value = false
  }
}

async function enviarAutorizacion(identidad) {
  const { data } = await post('/autorizacion/crear', {
    permiso: pedido.value.permiso, entidad: pedido.value.entidad || null, entidad_id: pedido.value.entidadId || null,
    motivo: form.value.motivo, correo: form.value.correo.trim(), ...identidad,
  })
  cerrar(data.autorizacion)
}

async function autorizar() {
  error.value = ''
  enviando.value = true
  try {
    await enviarAutorizacion({ clave: form.value.clave, codigo: form.value.codigo || null })
  } catch (e) {
    error.value = e.message
    form.value.clave = ''
    form.value.codigo = ''
  } finally {
    enviando.value = false
  }
}

configurarSupervisor(abrir)
</script>

<template>
  <AppModal :open="!!pedido" title="Autorización del supervisor" width="28rem" @close="cerrar()">
    <form ref="formulario" class="formulario" @submit.prevent="autorizar">
      <div class="accion">
        <span class="etiqueta-seccion">Acción</span>
        <strong>{{ accion }}</strong>
      </div>
      <div class="field">
        <label for="sup-motivo">Motivo</label>
        <input id="sup-motivo" name="motivo" v-model="form.motivo" class="input" required minlength="3" maxlength="200" autofocus>
      </div>
      <p class="etiqueta-seccion">Supervisor</p>
      <div class="field">
        <label for="sup-correo">Correo del supervisor</label>
        <input id="sup-correo" name="correo" v-model="form.correo" class="input" type="email" autocomplete="off" required>
      </div>
      <button v-if="llavesDisponibles()" class="btn btn-secundario" type="button" :disabled="enviando" @click="autorizarConLlave">Usar la llave de acceso del supervisor</button>
      <div class="field">
        <label for="sup-clave">Clave del supervisor</label>
        <input id="sup-clave" v-model="form.clave" class="input" type="password" autocomplete="off" required>
      </div>
      <div class="field">
        <label for="sup-codigo">Código de verificación (si lo tiene activo)</label>
        <input id="sup-codigo" v-model="form.codigo" class="input" inputmode="numeric" maxlength="7" autocomplete="off">
      </div>
      <p v-if="error" class="error-form" role="alert">{{ error }}</p>
      <div class="acciones">
        <button class="btn btn-secundario" type="button" @click="cerrar()">Cancelar</button>
        <button class="btn" type="submit" :disabled="enviando" :aria-busy="enviando">Autorizar</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.formulario {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.accion {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border-radius: var(--radio-campo);
  background: var(--ambar-fondo);
  color: var(--ambar);
}

.acciones {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
</style>
