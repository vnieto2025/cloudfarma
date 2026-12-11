<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import AppModal from '@/components/AppModal.vue'

// Proveedores (11-04): NIT con dígito de verificación, plazo y descuento por pronto pago. Se inactivan, no se borran.
// Con "elegir", al guardar un proveedor nuevo lo devuelve para usarlo en la compra.
const props = defineProps({ elegir: { type: Boolean, default: false }, nuevo: { type: Boolean, default: false } })
const emit = defineEmits(['cerrar', 'elegido', 'cambio'])
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const lista = ref([])
const q = ref('')
const todos = ref(false)
const form = ref(null)
const puedeEditar = computed(() => auth.can('proveedores.editar'))

function vacio() {
  return { proveedor_id: null, nit: '', dv: '', nombre: '', contacto: '', telefono: '', correo: '', plazo_dias: 0, pronto_pago_pct: '', pronto_pago_dias: '' }
}

// Dígito de verificación de la DIAN (módulo 11), para mostrarlo mientras se escribe
const PESOS = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
const dvCalculado = computed(() => {
  const digitos = String(form.value?.nit || '').replace(/\D/g, '')
  if (digitos.length < 6) return null
  const suma = [...digitos].reverse().reduce((s, d, i) => s + Number(d) * PESOS[i], 0)
  const r = suma % 11
  return r < 2 ? r : 11 - r
})

async function cargar() {
  lista.value = (await quiet(() => postData('/proveedor/list', { ...(q.value.trim() ? { q: q.value.trim() } : {}), todos: todos.value }))) || []
}

function editar(p) {
  form.value = p ? { ...vacio(), ...p, proveedor_id: p.id, pronto_pago_pct: p.pronto_pago_pct || '', pronto_pago_dias: p.pronto_pago_dias || '' } : vacio()
}

async function guardar() {
  const f = form.value
  const cuerpo = { ...f, dv: f.dv === '' ? null : Number(f.dv), plazo_dias: Number(f.plazo_dias || 0),
                   pronto_pago_dias: f.pronto_pago_dias === '' ? null : Number(f.pronto_pago_dias) }
  for (const k of ['contacto', 'telefono', 'correo', 'pronto_pago_pct']) if (cuerpo[k] === '') delete cuerpo[k]
  if (!cuerpo.proveedor_id) delete cuerpo.proveedor_id
  const r = await attempt(() => postData('/proveedor/save', cuerpo), { success: f.proveedor_id ? 'Proveedor actualizado.' : 'Proveedor creado.' })
  if (!r) return
  emit('cambio', r)
  if (props.elegir && !f.proveedor_id) {
    emit('elegido', r)
    return
  }
  form.value = null
  await cargar()
}

async function cambiarEstado(p) {
  if (await attempt(() => postData('/proveedor/change_status', { proveedor_id: p.id, activo: !p.activo }),
    { success: p.activo ? 'Proveedor inactivado.' : 'Proveedor activado.' })) await cargar()
}

onMounted(async () => {
  await cargar()
  if (props.nuevo) editar(null)
})
</script>

<template>
  <AppModal :open="true" :title="form ? (form.proveedor_id ? 'Editar proveedor' : 'Nuevo proveedor') : 'Proveedores'" width="46rem" @close="emit('cerrar')">
    <form v-if="form" @submit.prevent="guardar">
      <div class="form-grid">
        <div class="field"><label for="pv-nit">NIT (sin dígito de verificación)</label>
          <input id="pv-nit" v-model="form.nit" class="input" required inputmode="numeric" maxlength="20" autocomplete="off">
          <small v-if="dvCalculado != null" class="muted">Dígito de verificación: {{ dvCalculado }}</small></div>
        <div class="field"><label for="pv-nombre">Razón social</label>
          <input id="pv-nombre" v-model="form.nombre" class="input" required minlength="2" maxlength="120"></div>
        <div class="field"><label for="pv-contacto">Contacto</label><input id="pv-contacto" v-model="form.contacto" class="input" maxlength="80"></div>
        <div class="field"><label for="pv-tel">Teléfono</label><input id="pv-tel" v-model="form.telefono" class="input" inputmode="tel" maxlength="20"></div>
        <div class="field"><label for="pv-correo">Correo</label><input id="pv-correo" v-model="form.correo" class="input" type="email" maxlength="120"></div>
        <div class="field"><label for="pv-plazo">Plazo de pago (días)</label>
          <input id="pv-plazo" v-model="form.plazo_dias" class="input" type="number" min="0" max="365"></div>
        <div class="field"><label for="pv-pp">Descuento por pronto pago (%)</label>
          <input id="pv-pp" v-model="form.pronto_pago_pct" class="input" inputmode="decimal" maxlength="6" placeholder="0"></div>
        <div class="field"><label for="pv-ppd">Si se paga en (días)</label>
          <input id="pv-ppd" v-model="form.pronto_pago_dias" class="input" type="number" min="0" max="365" :required="Boolean(Number(String(form.pronto_pago_pct).replace(',', '.')))"></div>
      </div>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="nuevo && elegir ? emit('cerrar') : (form = null)">Cancelar</button>
        <button class="btn" type="submit" :disabled="busy" :aria-busy="busy">Guardar</button>
      </div>
    </form>

    <template v-else>
      <div class="barra">
        <input v-model="q" class="input" type="search" aria-label="Buscar proveedor" placeholder="Nombre o NIT" @input="cargar">
        <label class="check"><input v-model="todos" type="checkbox" @change="cargar"> Ver inactivos</label>
        <button v-if="puedeEditar" class="btn" type="button" @click="editar(null)">+ Nuevo proveedor</button>
      </div>
      <table v-if="lista.length" class="tabla">
        <thead><tr><th>Proveedor</th><th>NIT</th><th>Plazo</th><th>Compras</th><th /></tr></thead>
        <tbody>
          <tr v-for="p in lista" :key="p.id">
            <td><strong>{{ p.nombre }}</strong><small v-if="p.contacto || p.telefono" class="sub">{{ [p.contacto, p.telefono].filter(Boolean).join(' · ') }}</small></td>
            <td class="nowrap">{{ p.nit_completo }}</td>
            <td>{{ p.plazo_dias ? `${p.plazo_dias} días` : 'Contado' }}<small v-if="p.pronto_pago_pct" class="sub">{{ p.pronto_pago_pct }} % si paga en {{ p.pronto_pago_dias }} días</small></td>
            <td>{{ p.compras }}</td>
            <td class="acciones">
              <span v-if="!p.activo" class="badge">Inactivo</span>
              <button v-if="elegir && p.activo" class="enlace" type="button" @click="emit('elegido', p)">Elegir</button>
              <button v-if="puedeEditar" class="enlace" type="button" @click="editar(p)">Editar</button>
              <button v-if="puedeEditar" class="enlace" type="button" @click="cambiarEstado(p)">{{ p.activo ? 'Inactivar' : 'Activar' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="vacio">{{ q ? 'Ningún proveedor con ese nombre o NIT.' : 'Todavía no hay proveedores.' }}</p>
    </template>
  </AppModal>
</template>

<style scoped>
.barra {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.barra .input {
  flex: 1;
  min-width: 12rem;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.nowrap {
  white-space: nowrap;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 4px 10px;
}
</style>
