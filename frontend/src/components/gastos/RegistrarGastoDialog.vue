<script setup>
import { computed, ref, watch } from 'vue'
import { leerBase64, postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import { formatMoney, nuevaClave } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Registrar gasto (11-08, F3-01 tareas 5.2 y 5.4). Desde la caja sale del efectivo del turno (el cierre lo descuenta, RN-GAS-01);
// en el módulo también puede salir de la caja menor o de un banco. Soporte con la cámara de la tableta o un archivo: recomendado
// siempre y obligatorio desde el valor que configure la empresa (RN-GAS-02).
const props = defineProps({
  open: { type: Boolean, default: false },
  sedeId: { type: String, default: null },
  soloCaja: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'registrado'])
const { busy, attempt, quiet } = useAction()

const METODOS_BANCO = ['Transferencia', 'Tarjeta débito', 'Tarjeta crédito', 'Débito automático', 'Cheque']
const ctx = ref(null)
const form = ref(null)
const archivo = ref(null)
let clave = nuevaClave()

const hoy = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })

const origenes = computed(() => {
  const c = ctx.value
  if (!c) return []
  const lista = []
  if (c.caja) lista.push(['caja', `${c.caja.nombre} (efectivo)`])
  if (!props.soloCaja && c.caja_menor) lista.push(['caja_menor', 'Caja menor'])
  if (!props.soloCaja && c.bancos.length) lista.push(['banco', 'Banco'])
  return lista
})
const valor = computed(() => Number(form.value?.valor) || 0)
const umbral = computed(() => ctx.value?.soporte_obligatorio_desde ?? 0)
const exigeSoporte = computed(() => valor.value > 0 && valor.value >= umbral.value)
const disponible = computed(() => {
  const f = form.value
  if (!f || !ctx.value) return null
  if (f.origen === 'caja') return ctx.value.caja?.efectivo ?? null
  if (f.origen === 'caja_menor') return ctx.value.caja_menor?.saldo ?? null
  return null
})
const error = computed(() => {
  if (!form.value) return ''
  if (disponible.value != null && valor.value > disponible.value) return `Solo hay ${formatMoney(disponible.value)} disponibles.`
  if (exigeSoporte.value && !archivo.value) return `Desde ${formatMoney(umbral.value)} el gasto lleva soporte.`
  return ''
})
const listo = computed(() => {
  const f = form.value
  return f && f.categoria_id && f.concepto.trim().length >= 3 && valor.value > 0 && f.origen && (f.origen !== 'banco' || f.cuenta_bancaria_id) && !error.value
})

watch(() => props.open, async (abierto) => {
  if (!abierto) return
  form.value = null
  archivo.value = null
  clave = nuevaClave()
  ctx.value = await quiet(() => postData('/gasto/contexto', props.sedeId ? { sede_id: props.sedeId } : {}))
  if (!ctx.value) return
  form.value = {
    categoria_id: '', concepto: '', beneficiario: '', valor: '', origen: origenes.value[0]?.[0] || '', referencia: '',
    cuenta_bancaria_id: ctx.value.bancos[0]?.id || '', metodo: METODOS_BANCO[0], fecha: hoy(),
  }
}, { immediate: true })

async function elegir(evento) {
  const f = evento.target.files?.[0]
  evento.target.value = ''
  if (!f) return
  if (f.size > 5 * 1024 * 1024) return window.alert('El soporte pesa más de 5 MB.')
  archivo.value = { nombre: f.name, base64: await leerBase64(f), foto: f.type.startsWith('image/') }
}

async function guardar() {
  if (!listo.value || busy.value) return
  const f = form.value
  const cuerpo = {
    categoria_id: f.categoria_id, concepto: f.concepto.trim(), beneficiario: f.beneficiario.trim() || null, valor: valor.value, origen: f.origen,
    referencia: f.referencia.trim() || null, ...(props.sedeId ? { sede_id: props.sedeId } : {}),
    ...(f.origen === 'banco' ? { cuenta_bancaria_id: f.cuenta_bancaria_id, metodo: f.metodo } : {}),
    ...(f.origen !== 'caja' ? { fecha: f.fecha || null } : {}),
    ...(archivo.value ? { soporte: { archivo: archivo.value.base64, nombre: archivo.value.nombre } } : {}),
  }
  const r = await attempt(() => postData('/gasto/registrar', cuerpo, { headers: { 'Idempotency-Key': clave } }),
                          { success: (d) => (d.sin_soporte ? 'Gasto registrado sin soporte.' : 'Gasto registrado.') })
  if (!r) return
  if (r.aviso) window.alert(r.aviso)
  emit('registrado', r)
  emit('close')
}
</script>

<template>
  <AppModal :open="open" title="Registrar gasto" width="32rem" @close="emit('close')">
    <p v-if="ctx && !origenes.length" class="vacio">
      {{ soloCaja ? 'Abre tu turno para pagar un gasto con el efectivo de la caja.' : 'No hay de dónde pagar: abre un turno de caja, asigna la caja menor o crea una cuenta bancaria.' }}
    </p>
    <form v-else-if="form" class="form-gasto" @submit.prevent="guardar">
      <div class="field">
        <label for="gasto-concepto">Concepto</label>
        <input id="gasto-concepto" v-model="form.concepto" class="input" maxlength="120" autocomplete="off" placeholder="Domicilio, recibo de la luz, bolsas…">
      </div>
      <div class="dos">
        <div class="field">
          <label for="gasto-categoria">Categoría</label>
          <select id="gasto-categoria" v-model="form.categoria_id" class="input">
            <option value="" disabled>Elige…</option>
            <option v-for="c in ctx.categorias" :key="c.id" :value="c.id">{{ c.nombre }}</option>
          </select>
        </div>
        <div class="field">
          <label for="gasto-valor">Valor</label>
          <input id="gasto-valor" v-model="form.valor" class="input" type="number" min="1" inputmode="numeric">
        </div>
      </div>
      <div class="field">
        <span class="etiqueta">Pagado desde</span>
        <div class="chips" role="radiogroup" aria-label="Pagado desde">
          <button v-for="[o, nombre] in origenes" :key="o" type="button" role="radio" class="chip" :class="{ activo: form.origen === o }"
                  :aria-checked="form.origen === o" @click="form.origen = o">{{ nombre }}</button>
        </div>
        <small v-if="disponible != null" class="muted">Disponible {{ formatMoney(disponible) }}</small>
      </div>
      <div v-if="form.origen === 'banco'" class="dos">
        <div class="field">
          <label for="gasto-banco">Cuenta</label>
          <select id="gasto-banco" v-model="form.cuenta_bancaria_id" class="input">
            <option v-for="b in ctx.bancos" :key="b.id" :value="b.id">{{ b.nombre }}</option>
          </select>
        </div>
        <div class="field">
          <label for="gasto-metodo">Método</label>
          <select id="gasto-metodo" v-model="form.metodo" class="input">
            <option v-for="m in METODOS_BANCO" :key="m" :value="m">{{ m }}</option>
          </select>
        </div>
      </div>
      <div class="dos">
        <div class="field">
          <label for="gasto-beneficiario">A quién se pagó (opcional)</label>
          <input id="gasto-beneficiario" v-model="form.beneficiario" class="input" maxlength="120" autocomplete="off">
        </div>
        <div v-if="form.origen !== 'caja'" class="field">
          <label for="gasto-fecha">Fecha</label>
          <input id="gasto-fecha" v-model="form.fecha" class="input" type="date" :max="hoy()">
        </div>
        <div v-else class="field">
          <label for="gasto-ref">Factura o recibo (opcional)</label>
          <input id="gasto-ref" v-model="form.referencia" class="input" maxlength="60" autocomplete="off">
        </div>
      </div>
      <div class="field">
        <span class="etiqueta">Soporte {{ exigeSoporte ? '(obligatorio)' : '(recomendado)' }}</span>
        <div class="subir">
          <label class="btn btn-secundario">Tomar foto
            <input type="file" accept="image/*" capture="environment" class="visually-hidden" aria-label="Tomar foto del soporte" @change="elegir"></label>
          <label class="btn btn-secundario">Adjuntar archivo
            <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="visually-hidden" aria-label="Adjuntar soporte"
                   @change="elegir"></label>
        </div>
        <small class="muted">{{ archivo ? `${archivo.foto ? 'Foto' : 'Archivo'}: ${archivo.nombre}` : `Foto de la factura o PDF; se guarda cifrado. Obligatorio desde ${formatMoney(umbral)}.` }}</small>
      </div>
      <p v-if="error" class="error-form" role="alert">{{ error }}</p>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="emit('close')">Cancelar</button>
        <button class="btn" type="submit" :disabled="!listo || busy" :aria-busy="busy">Registrar gasto</button>
      </div>
    </form>
    <p v-else class="vacio">Cargando…</p>
  </AppModal>
</template>

<style scoped>
.form-gasto {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.field .input {
  width: 100%;
}

.dos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.etiqueta {
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.subir {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.subir .btn {
  cursor: pointer;
}

.error-form {
  margin: 0;
  color: var(--rojo);
  font-weight: 600;
}
</style>
