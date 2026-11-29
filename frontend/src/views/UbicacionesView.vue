<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { fechaCorta } from '@/utils/format'
import { svgCode128 } from '@/utils/code128'
import PageHeader from '@/components/PageHeader.vue'
import AppModal from '@/components/AppModal.vue'

// Ubicaciones (modulos/11-06, boceto aprobado): árbol con condición, contenido y etiqueta del estante
const auth = useAuthStore()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const CONDICIONES = { ambiente: 'Ambiente', refrigerado: 'Refrigerado', control_especial: 'Control especial', cuarentena: 'Cuarentena', devoluciones: 'Devoluciones' }
const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const datos = ref(null)
const seleccion = ref(null)
const contenido = ref(null)
const form = ref(null)
const imprimir = ref([])

const puedeEditar = computed(() => auth.can('ubicaciones.editar'))
const sede = computed(() => datos.value?.sede?.nombre || '')

async function load() {
  datos.value = await quiet(() => postData('/ubicacion/list', { sede_id: sedeId.value }))
  if (seleccion.value) elegir(datos.value.ubicaciones.find((u) => u.id === seleccion.value.id) || datos.value.ubicaciones[0])
  else if (datos.value?.ubicaciones.length) elegir(datos.value.ubicaciones.find((u) => !u.tiene_hijas) || datos.value.ubicaciones[0])
}

async function elegir(u) {
  if (!u) return
  seleccion.value = u
  contenido.value = await quiet(() => postData('/ubicacion/contenido', { ubicacion_id: u.id }))
}

function condicion(u) {
  if (!u.vendible) return [u.condicion === 'cuarentena' ? 'No vendible' : 'Devoluciones', 'rojo']
  if (u.condicion === 'refrigerado') return [`Refrigerado${u.temp_min != null ? ` ${u.temp_min}–${u.temp_max} °C` : ''}`, 'azul']
  if (u.condicion === 'control_especial') return ['Control especial', 'morado']
  return ['Ambiente', 'verde']
}

function nueva(padre = null) {
  form.value = { nombre: '', descripcion: '', codigo: '', condicion: padre?.condicion || 'ambiente', padre_id: padre?.id || '',
                 prioridad_venta: padre?.prioridad_venta ?? 100, temp_min: '', temp_max: '' }
}

async function guardar() {
  const f = form.value
  const r = await attempt(() => postData('/ubicacion/save', {
    ubicacion_id: f.id || null, sede_id: sedeId.value, nombre: f.nombre, descripcion: f.descripcion || null, codigo: f.codigo || null,
    condicion: f.condicion, padre_id: f.padre_id || null, prioridad_venta: Number(f.prioridad_venta) || 100,
    temp_min: f.condicion === 'refrigerado' ? f.temp_min : null, temp_max: f.condicion === 'refrigerado' ? f.temp_max : null,
  }), { success: (d) => `Ubicación ${d.codigo} guardada.` })
  if (r) {
    form.value = null
    await load()
  }
}

async function cambiarEstado(u) {
  if (await attempt(() => postData('/ubicacion/change_status', { ubicacion_id: u.id, activo: !u.activo }),
    { success: u.activo ? 'Ubicación inactivada.' : 'Ubicación activada.' }) !== undefined) await load()
}

async function contar(u) {
  const r = await attempt(() => postData('/conteo/abrir', { ubicacion_id: u.id }))
  if (r) router.push({ name: 'conteo', params: { id: r.conteo_id } })
}

function etiquetas(lista) {
  imprimir.value = lista
  setTimeout(() => {
    window.print()
    imprimir.value = []
  }, 50)
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader contexto="Inventario" titulo="Ubicaciones" :subtitulo="`Estantes, vitrinas, neveras y áreas especiales de ${sede}`">
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="seleccion = null; load()">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <button class="btn btn-secundario" type="button" :disabled="!datos?.ubicaciones.length"
              @click="etiquetas(datos.ubicaciones.filter((u) => !u.tiene_hijas && u.activo))">Imprimir etiquetas</button>
      <button v-if="puedeEditar" class="btn" type="button" @click="nueva()">+ Nueva ubicación</button>
    </PageHeader>

    <div v-if="datos" class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Ubicaciones">
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Ubicación</th><th>Código</th><th>Condición</th><th class="num">Productos</th><th>Último conteo</th></tr></thead>
            <tbody>
              <tr v-for="u in datos.ubicaciones" :key="u.id" class="fila" :class="{ seleccionada: seleccion?.id === u.id, inactiva: !u.activo }"
                  tabindex="0" @click="elegir(u)" @keydown.enter="elegir(u)">
                <td :style="{ paddingLeft: `${14 + u.nivel * 18}px` }">
                  <strong :class="{ hija: u.nivel > 0 }">{{ u.nivel > 0 ? '— ' : '' }}{{ u.nombre }}</strong>
                  <small v-if="u.descripcion" class="sub">{{ u.descripcion }}</small>
                </td>
                <td class="codigo">{{ u.codigo }}</td>
                <td><span class="badge" :class="condicion(u)[1]">{{ condicion(u)[0] }}</span></td>
                <td class="num">{{ u.productos.toLocaleString('es-CO') }}</td>
                <td>{{ u.ultimo_conteo ? fechaCorta(u.ultimo_conteo) : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <aside v-if="seleccion" class="tarjeta panel" :aria-label="`Ubicación ${seleccion.nombre}`">
        <h2>{{ seleccion.nombre }}</h2>
        <p class="etiqueta-seccion">Contenido</p>
        <ul class="lista-datos">
          <li v-for="c in (contenido?.contenido || []).slice(0, 6)" :key="`${c.producto_id}-${c.lote_id}`">
            <span>{{ c.producto }} · {{ c.lote }}</span><strong>{{ c.cantidad }}</strong>
          </li>
          <li v-if="(contenido?.contenido || []).length > 6"><span>+ {{ contenido.contenido.length - 6 }} productos más</span></li>
          <li v-if="contenido && !contenido.contenido.length"><span>{{ seleccion.tiene_hijas ? 'Las existencias están en sus ubicaciones internas.' : 'Vacía.' }}</span></li>
        </ul>
        <p class="etiqueta-seccion">Conteo cíclico</p>
        <ul class="lista-datos">
          <li><span>Último conteo</span><strong>{{ seleccion.ultimo_conteo ? fechaCorta(seleccion.ultimo_conteo) : 'Sin conteos aún' }}</strong></li>
        </ul>
        <p class="etiqueta-seccion">Etiqueta del estante</p>
        <div class="etiqueta">
          <!-- eslint-disable-next-line vue/no-v-html -- SVG generado aquí a partir del código de la ubicación -->
          <div class="barras" v-html="svgCode128(seleccion.codigo)" />
          <strong>{{ seleccion.codigo }}</strong>
          <small>{{ seleccion.nombre }} · {{ sede }}</small>
        </div>
        <div class="form-actions">
          <button v-if="auth.can('inventario.contar') && !seleccion.tiene_hijas && seleccion.activo" class="btn btn-secundario" type="button"
                  :disabled="busy" @click="contar(seleccion)">Contar ahora</button>
          <template v-if="puedeEditar">
            <button class="btn btn-secundario" type="button" @click="form = { ...seleccion, padre_id: seleccion.padre_id || '', temp_min: seleccion.temp_min ?? '', temp_max: seleccion.temp_max ?? '' }">Editar</button>
            <button class="btn btn-secundario" type="button" @click="nueva(seleccion)">+ Ubicación adentro</button>
            <button class="btn btn-secundario" type="button" :disabled="busy" @click="cambiarEstado(seleccion)">{{ seleccion.activo ? 'Inactivar' : 'Activar' }}</button>
          </template>
          <button class="btn" type="button" @click="etiquetas([seleccion])">Imprimir etiqueta</button>
        </div>
      </aside>
    </div>

    <AppModal :open="!!form" :title="form?.id ? `Editar ${form.nombre}` : 'Nueva ubicación'" width="36rem" @close="form = null">
      <form v-if="form" @submit.prevent="guardar">
        <div class="form-grid">
          <div class="field"><label for="u-nombre">Nombre</label><input id="u-nombre" v-model="form.nombre" class="input" required maxlength="60" placeholder="Vitrina A · nivel 2"></div>
          <div class="field"><label for="u-padre">Dentro de</label>
            <select id="u-padre" v-model="form.padre_id" class="input">
              <option value="">— Raíz de la sede —</option>
              <option v-for="u in datos.ubicaciones.filter((x) => x.id !== form.id && x.activo)" :key="u.id" :value="u.id">{{ '· '.repeat(u.nivel) }}{{ u.nombre }}</option>
            </select></div>
          <div class="field"><label for="u-condicion">Condición</label>
            <select id="u-condicion" v-model="form.condicion" class="input">
              <option v-for="(nombre, valor) in CONDICIONES" :key="valor" :value="valor">{{ nombre }}</option>
            </select></div>
          <div class="field"><label for="u-codigo">Código (vacío = automático)</label><input id="u-codigo" v-model="form.codigo" class="input" maxlength="30" placeholder="CEN-EXH-A-02"></div>
          <div class="field"><label for="u-prioridad">Prioridad de venta (menor sale primero)</label><input id="u-prioridad" v-model="form.prioridad_venta" class="input" type="number" min="0"></div>
          <div class="field"><label for="u-desc">Descripción</label><input id="u-desc" v-model="form.descripcion" class="input" maxlength="120" placeholder="Antialérgicos"></div>
          <template v-if="form.condicion === 'refrigerado'">
            <div class="field"><label for="u-tmin">Temperatura mínima (°C)</label><input id="u-tmin" v-model="form.temp_min" class="input" inputmode="decimal"></div>
            <div class="field"><label for="u-tmax">Temperatura máxima (°C)</label><input id="u-tmax" v-model="form.temp_max" class="input" inputmode="decimal"></div>
          </template>
        </div>
        <p v-if="['cuarentena', 'devoluciones'].includes(form.condicion)" class="muted">Lo que esté aquí no se vende.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="form = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>

    <Teleport to="body">
      <div v-if="imprimir.length" class="etiquetas-impresion" aria-hidden="true">
        <div v-for="u in imprimir" :key="u.id" class="etiqueta">
          <!-- eslint-disable-next-line vue/no-v-html -->
          <div class="barras" v-html="svgCode128(u.codigo)" />
          <p class="nombre">{{ u.codigo }}</p>
          <p class="presentacion">{{ u.nombre }} · {{ sede }}</p>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.fila {
  cursor: pointer;
}

.fila:hover td {
  background: var(--superficie-suave);
}

.inactiva {
  opacity: 0.55;
}

.hija {
  font-weight: 500;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.codigo {
  font-family: var(--fuente-titulo);
  white-space: nowrap;
}

.num {
  text-align: right;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.panel h2 {
  font-size: 20px;
}

.panel .etiqueta-seccion {
  margin-top: 10px;
}

.etiqueta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 14px;
  border: 1px dashed var(--borde-campo);
  border-radius: var(--radio-campo);
}

.etiqueta .barras {
  width: 100%;
  height: 56px;
}

.etiqueta .barras :deep(svg) {
  width: 100%;
  height: 100%;
}

.etiqueta strong {
  font: 700 20px var(--fuente-titulo);
  letter-spacing: 0.08em;
}

.etiqueta small {
  color: var(--texto-apagado);
}
</style>
