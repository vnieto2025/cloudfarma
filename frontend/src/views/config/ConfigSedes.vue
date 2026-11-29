<script setup>
import { onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Configuración → Sedes y cajas. Se inactivan; nunca se borran (RG-03)
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const sedes = ref([])
const sede = ref(null)
const caja = ref(null)

async function load() {
  sedes.value = (await quiet(() => postData('/sede/list', { todas: true }))) || []
}

async function guardarSede() {
  const { id, nombre, direccion, municipio } = sede.value
  const r = await attempt(() => postData('/sede/save', { sede_id: id || null, nombre, direccion: direccion || null, municipio: municipio || null }),
    { success: id ? 'Sede actualizada.' : 'Sede creada con su Caja 1.' })
  if (r === undefined) return
  sede.value = null
  await Promise.all([load(), auth.recargar()])
}

async function guardarCaja() {
  const { id, sede_id: sedeId, nombre, base_defecto: base } = caja.value
  const r = await attempt(() => postData('/sede/save_caja', { sede_id: sedeId, caja_id: id || null, nombre, base_defecto: Number(base) || 0 }),
    { success: 'Caja guardada.' })
  if (r === undefined) return
  caja.value = null
  await load()
}

async function estadoSede(s) {
  if (await attempt(() => postData('/sede/change_status', { sede_id: s.id, activo: !s.activo }), { success: s.activo ? 'Sede inactivada.' : 'Sede activada.' }) !== undefined) {
    await Promise.all([load(), auth.recargar()])
  }
}

async function estadoCaja(c) {
  if (await attempt(() => postData('/sede/change_status_caja', { caja_id: c.id, activo: !c.activo })) !== undefined) await load()
}

onMounted(load)
</script>

<template>
  <section class="tarjeta tarjeta-tabla" aria-labelledby="t-sedes">
    <div class="cabeza">
      <h2 id="t-sedes">Sedes y cajas</h2>
      <button class="btn btn-sm" type="button" @click="sede = { nombre: '', direccion: '', municipio: '' }">+ Nueva sede</button>
    </div>
    <div class="tabla-envoltura">
      <table class="tabla">
        <thead><tr><th>Sede</th><th>Cajas</th><th>Estado</th><th><span class="visually-hidden">Acciones</span></th></tr></thead>
        <tbody>
          <tr v-for="s in sedes" :key="s.id" :class="{ inactiva: !s.activo }">
            <td><strong>{{ s.nombre }}</strong><small class="sub">{{ [s.direccion, s.municipio].filter(Boolean).join(' · ') || 'Sin dirección' }}</small></td>
            <td>
              <ul class="cajas">
                <li v-for="c in s.cajas" :key="c.id" :class="{ inactiva: !c.activo }">
                  <button class="enlace-caja" type="button" @click="caja = { ...c, sede_id: s.id }">{{ c.nombre }}</button>
                  <span class="muted">base {{ formatMoney(c.base_defecto) }}</span>
                  <button class="enlace" type="button" @click="estadoCaja(c)">{{ c.activo ? 'Inactivar' : 'Activar' }}</button>
                </li>
              </ul>
              <button class="enlace" type="button" @click="caja = { nombre: '', base_defecto: 0, sede_id: s.id }">+ Agregar caja</button>
            </td>
            <td><span class="badge" :class="s.activo ? 'verde' : ''">{{ s.activo ? 'Activa' : 'Inactiva' }}</span></td>
            <td class="acciones">
              <button class="btn btn-secundario btn-sm" type="button" @click="sede = { ...s }">Editar</button>
              <button class="btn btn-secundario btn-sm" type="button" :disabled="busy" @click="estadoSede(s)">{{ s.activo ? 'Inactivar' : 'Activar' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <AppModal :open="!!sede" :title="sede?.id ? `Editar ${sede.nombre}` : 'Nueva sede'" width="32rem" @close="sede = null">
      <form v-if="sede" @submit.prevent="guardarSede">
        <div class="form-grid">
          <div class="field"><label for="s-nombre">Nombre</label><input id="s-nombre" v-model="sede.nombre" class="input" required maxlength="60"></div>
          <div class="field"><label for="s-municipio">Municipio</label><input id="s-municipio" v-model="sede.municipio" class="input" maxlength="60"></div>
          <div class="field"><label for="s-direccion">Dirección</label><input id="s-direccion" v-model="sede.direccion" class="input" maxlength="120"></div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="sede = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!caja" :title="caja?.id ? `Editar ${caja.nombre}` : 'Nueva caja'" width="28rem" @close="caja = null">
      <form v-if="caja" @submit.prevent="guardarCaja">
        <div class="form-grid">
          <div class="field"><label for="c-nombre">Nombre</label><input id="c-nombre" v-model="caja.nombre" class="input" required maxlength="40"></div>
          <div class="field"><label for="c-base">Base de caja</label><input id="c-base" v-model="caja.base_defecto" class="input" type="number" min="0" step="50"></div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="caja = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>
  </section>
</template>

<style scoped>
.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.inactiva {
  opacity: 0.6;
}

.cajas {
  margin: 0 0 4px;
  padding: 0;
  list-style: none;
}

.cajas li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}

.enlace-caja {
  padding: 0;
  border: 0;
  background: none;
  font: 600 13px var(--fuente);
  cursor: pointer;
}

.acciones {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}
</style>
