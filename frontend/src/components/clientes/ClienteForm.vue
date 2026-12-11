<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { TIPOS_DOCUMENTO, digitoVerificacion } from '@/utils/clientes'
import AppModal from '@/components/AppModal.vue'

// Crear o editar un cliente desde el módulo Clientes (boceto 11). El tipo de cliente es su lista de precios; el cupo de
// crédito solo lo cambia quien tiene clientes.cupo. Cada cambio de autorización queda con fecha y canal «módulo».
const props = defineProps({ cliente: { type: Object, default: null } })
const emit = defineEmits(['cerrar', 'guardado'])
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const opciones = ref({ tipos_documento: [], responsabilidades: [], listas: [] })
const c = props.cliente
const form = ref({
  tipo_persona: c?.tipo_persona || 'natural', tipo_documento: c?.tipo_documento || 'CC', documento: c?.documento || '', nombre: c?.nombre || '',
  telefono: c?.telefono || '', correo: c?.correo || '', direccion: c?.direccion || '', municipio: c?.municipio || '',
  responsabilidad_fiscal: c?.responsabilidad_fiscal || '', lista_precios_id: c?.lista_precios_id || '', cupo_credito: c?.cupo_credito ?? 0,
  autoriza_comprobante: c ? c.autoriza_comprobante : true, autoriza_promociones: c ? c.autoriza_promociones : false,
})
const puedeCupo = computed(() => auth.can('clientes.cupo'))
const dv = computed(() => (form.value.tipo_documento === 'NIT' ? digitoVerificacion(form.value.documento) : null))
const listo = computed(() => form.value.documento.trim().length >= 3 && form.value.nombre.trim().length >= 2)

watch(() => form.value.tipo_persona, (p) => {
  if (p === 'juridica' && !['NIT', 'NIE'].includes(form.value.tipo_documento)) form.value.tipo_documento = 'NIT'
})

onMounted(async () => {
  opciones.value = (await quiet(() => postData('/cliente/opciones'))) || opciones.value
})

async function guardar() {
  if (!listo.value) return
  const cuerpo = { ...form.value, cliente_id: c?.id || null, dv: dv.value }
  for (const k of ['correo', 'telefono', 'direccion', 'municipio', 'responsabilidad_fiscal', 'lista_precios_id']) if (cuerpo[k] === '') cuerpo[k] = null
  if (!puedeCupo.value) delete cuerpo.cupo_credito
  else cuerpo.cupo_credito = Number(cuerpo.cupo_credito) || 0
  const r = await attempt(() => postData('/cliente/save', cuerpo), { success: 'Cliente guardado.' })
  if (r) emit('guardado', r)
}
</script>

<template>
  <AppModal open :title="c ? `Editar ${c.nombre}` : 'Nuevo cliente'" width="40rem" @close="emit('cerrar')">
    <form class="form-cliente" @submit.prevent="guardar">
      <div class="form-grid">
        <div class="field">
          <label for="cf-persona">Tipo de persona</label>
          <select id="cf-persona" v-model="form.tipo_persona" class="input">
            <option value="natural">Persona natural</option>
            <option value="juridica">Persona jurídica</option>
          </select>
        </div>
        <div class="field">
          <label for="cf-tipo">Tipo de documento</label>
          <select id="cf-tipo" v-model="form.tipo_documento" class="input">
            <option v-for="[codigo, nombre] in TIPOS_DOCUMENTO" :key="codigo" :value="codigo">{{ nombre }}</option>
          </select>
        </div>
        <div class="field">
          <label for="cf-documento">Documento<template v-if="dv != null"> (DV {{ dv }})</template></label>
          <input id="cf-documento" v-model="form.documento" class="input" maxlength="20" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-nombre">Nombre o razón social</label>
          <input id="cf-nombre" v-model="form.nombre" class="input" maxlength="160" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-telefono">Teléfono</label>
          <input id="cf-telefono" v-model="form.telefono" class="input" inputmode="tel" maxlength="15" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-correo">Correo</label>
          <input id="cf-correo" v-model="form.correo" class="input" type="email" maxlength="120" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-direccion">Dirección</label>
          <input id="cf-direccion" v-model="form.direccion" class="input" maxlength="160" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-municipio">Municipio</label>
          <input id="cf-municipio" v-model="form.municipio" class="input" maxlength="80" autocomplete="off">
        </div>
        <div class="field">
          <label for="cf-lista">Tipo de cliente · lista de precios</label>
          <select id="cf-lista" v-model="form.lista_precios_id" class="input">
            <option value="">Público general</option>
            <option v-for="l in opciones.listas.filter((x) => !x.defecto)" :key="l.id" :value="l.id">{{ l.nombre }}</option>
          </select>
        </div>
        <div class="field">
          <label for="cf-responsabilidad">Responsabilidad fiscal</label>
          <select id="cf-responsabilidad" v-model="form.responsabilidad_fiscal" class="input">
            <option value="">Sin indicar</option>
            <option v-for="r in opciones.responsabilidades" :key="r.codigo" :value="r.codigo">{{ r.nombre }}</option>
          </select>
        </div>
        <div v-if="puedeCupo" class="field">
          <label for="cf-cupo">Cupo de crédito</label>
          <input id="cf-cupo" v-model="form.cupo_credito" class="input" type="number" min="0" step="1000" inputmode="numeric">
        </div>
        <div v-else-if="c" class="field">
          <span class="etiqueta">Cupo de crédito</span>
          <span>{{ (c.cupo_credito || 0).toLocaleString('es-CO') }} <small class="muted">(lo cambia quien tiene permiso)</small></span>
        </div>
      </div>
      <fieldset class="autorizaciones">
        <legend>Autorizaciones de datos (Ley 1581)</legend>
        <label class="check"><input v-model="form.autoriza_comprobante" type="checkbox"> Comprobante digital por WhatsApp o correo</label>
        <label class="check"><input v-model="form.autoriza_promociones" type="checkbox"> Promociones y ofertas</label>
      </fieldset>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy || !listo" :aria-busy="busy">Guardar cliente</button>
      </div>
    </form>
  </AppModal>
</template>

<style scoped>
.form-cliente {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field .input {
  width: 100%;
}

.etiqueta {
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.autorizaciones {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--borde);
  border-radius: 10px;
}

.autorizaciones legend {
  padding: 0 4px;
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}
</style>
