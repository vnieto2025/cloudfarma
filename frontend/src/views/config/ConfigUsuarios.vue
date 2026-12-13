<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { useToastStore } from '@/stores/toast'
import { formatFechaHora } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Configuración → Usuarios y roles (boceto aprobado; F1-02 §4 y §9)
const auth = useAuthStore()
const toast = useToastStore()
const { busy, attempt, quiet } = useAction()

const usuarios = ref([])
const roles = ref([])
const catalogo = ref([])
const sedes = ref([])
const terminales = ref([])
const form = ref(null)
const editorRol = ref(null)
const motivo = ref(null)
const enlace = ref(null)

const ESTADOS = { activo: ['Activo', 'verde'], pendiente: ['Sin clave aún', 'ambar'], bloqueado: ['Bloqueado', 'rojo'], inactivo: ['Inactivo', ''] }
const MODULOS = { caja: 'Caja', clientes: 'Clientes', creditos: 'Créditos', cartera: 'Cartera', gastos: 'Gastos', promociones: 'Promociones', catalogo: 'Productos', inventario: 'Inventario', compras: 'Compras', reportes: 'Reportes', auditoria: 'Auditoría',
                  configuracion: 'Configuración', tablero: 'Tablero', visibilidad: 'Visibilidad' }

const activos = computed(() => usuarios.value.filter((u) => u.estado !== 'inactivo' && !u.solo_lectura).length)
const supervisables = computed(() => catalogo.value.filter((p) => p.supervisable).map((p) => ({
  ...p, roles: roles.value.filter((r) => r.permisos[p.codigo] === 'con_supervisor').map((r) => r.nombre),
})).filter((p) => p.roles.length))

async function load() {
  const [u, r, s] = await Promise.all([
    quiet(() => postData('/usuario/list')), quiet(() => postData('/rol/list')), quiet(() => postData('/sede/list')),
  ])
  usuarios.value = u || []
  roles.value = r?.roles || []
  catalogo.value = r?.permisos || []
  sedes.value = s || []
  if (auth.can('config.terminales')) terminales.value = (await quiet(() => postData('/terminal/list'))) || []
}

function resumenRol(rol) {
  if (rol.plantilla === 'administrador') return 'Todo'
  const modulos = [...new Set(Object.keys(rol.permisos).map((c) => catalogo.value.find((p) => p.codigo === c)?.modulo))]
    .filter((m) => m && m !== 'visibilidad').map((m) => MODULOS[m] || m)
  const costos = rol.permisos['ver.costos'] ? '' : '; sin costos'
  return (modulos.join(', ') || 'Sin permisos') + costos
}

function nuevo() {
  form.value = { nombre: '', correo: '', cargo: '', telefono: '', rol_ids: [], sede_ids: sedes.value.length === 1 ? [sedes.value[0].id] : [] }
}

function editar(u) {
  form.value = { ...u, rol_ids: u.roles.map((r) => r.id), sede_ids: u.sedes.map((s) => s.id) }
}

async function guardar() {
  const { id, nombre, correo, cargo, telefono, rol_ids: rolIds, sede_ids: sedeIds } = form.value
  const cuerpo = { nombre, cargo: cargo || null, telefono: telefono || null, rol_ids: rolIds, sede_ids: sedeIds }
  const r = await attempt(() => (id ? postData('/usuario/update', { usuario_id: id, ...cuerpo })
    : postData('/usuario/create', { ...cuerpo, correo: correo.trim() })), { success: id ? 'Usuario actualizado.' : 'Usuario creado. Le llegará un correo para definir su clave.' })
  if (r === undefined) return
  form.value = null
  if (r?.enlace) enlace.value = r.enlace
  await load()
}

async function accion(ruta, cuerpo, exito) {
  const r = await attempt(() => postData(ruta, cuerpo), { success: exito })
  if (r === undefined) return
  form.value = null
  motivo.value = null
  if (r?.enlace) enlace.value = r.enlace
  await load()
}

function pedirMotivo(tipo, usuario) {
  motivo.value = { tipo, usuario, texto: '' }
}

function confirmarMotivo() {
  const { tipo, usuario, texto } = motivo.value
  if (tipo === '2fa') accion('/usuario/restablecer_2fa', { usuario_id: usuario.id, motivo: texto }, 'Verificación en dos pasos restablecida.')
  else accion('/usuario/change_status', { usuario_id: usuario.id, activo: false, motivo: texto }, 'Usuario inactivado.')
}

function editarRol(rol) {
  editorRol.value = { ...rol, permisos: { ...rol.permisos } }
}

const grupos = computed(() => {
  const resultado = {}
  for (const permiso of catalogo.value) (resultado[permiso.modulo] ||= []).push(permiso)
  return Object.entries(resultado).map(([modulo, permisos]) => ({ modulo: MODULOS[modulo] || modulo, permisos }))
})

function cambiarPermiso(codigo, modo) {
  if (modo) editorRol.value.permisos[codigo] = modo
  else delete editorRol.value.permisos[codigo]
}

async function guardarRol() {
  await accion('/rol/update_permisos', { rol_id: editorRol.value.id, permisos: editorRol.value.permisos }, 'Permisos actualizados.')
  editorRol.value = null
}

async function copiarEnlace() {
  try {
    await navigator.clipboard.writeText(enlace.value)
    toast.success('Enlace copiado.')
  } catch {
    toast.error('No se pudo copiar; selecciónalo y cópialo.')
  }
}

onMounted(load)
</script>

<template>
  <div class="dos-tercios">
    <section class="tarjeta tarjeta-tabla" aria-labelledby="t-usuarios">
      <div class="cabeza">
        <h2 id="t-usuarios">Usuarios</h2>
        <div class="acciones-cabeza">
          <span class="badge">{{ activos }} {{ activos === 1 ? 'usuario activo' : 'usuarios activos' }} · el contador no cuenta</span>
          <button class="btn btn-sm" type="button" @click="nuevo">+ Nuevo usuario</button>
        </div>
      </div>
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead>
            <tr><th>Usuario</th><th>Rol</th><th>Sedes</th><th>Ve costos y utilidad</th><th>Último acceso</th><th>Estado</th></tr>
          </thead>
          <tbody>
            <tr v-for="u in usuarios" :key="u.id" class="fila" :class="{ inactivo: u.estado === 'inactivo' }" tabindex="0"
                :aria-label="`Editar ${u.nombre}`" @click="editar(u)" @keydown.enter="editar(u)">
              <td><strong>{{ u.nombre }}</strong><small class="sub">{{ u.cargo || u.correo }}{{ u.solo_lectura ? ' · solo lectura' : '' }}</small></td>
              <td>{{ u.roles.map((r) => r.nombre).join(', ') }}</td>
              <td>{{ u.todas_las_sedes && sedes.length > 1 ? 'Todas' : u.sedes.map((s) => s.nombre).join(', ') }}</td>
              <td><span class="badge" :class="u.ve_costos ? 'verde' : ''">{{ u.ve_costos ? 'Sí' : 'No' }}</span></td>
              <td>{{ u.ultimo_acceso ? `${formatFechaHora(u.ultimo_acceso.en)} · ${u.ultimo_acceso.dispositivo}` : '—' }}</td>
              <td><span class="badge" :class="ESTADOS[u.estado][1]">{{ ESTADOS[u.estado][0] }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <aside class="tarjeta panel" aria-labelledby="t-roles">
      <h2 id="t-roles">Roles y terminales</h2>
      <p class="etiqueta-seccion">Roles</p>
      <ul class="lista-datos">
        <li v-for="rol in roles" :key="rol.id">
          <button class="enlace-rol" type="button" :aria-label="`Permisos de ${rol.nombre}`" @click="editarRol(rol)">{{ rol.nombre }}</button>
          <strong class="derecha">{{ resumenRol(rol) }}</strong>
        </li>
      </ul>
      <template v-if="supervisables.length">
        <p class="etiqueta-seccion">Requieren autorización del supervisor</p>
        <ul class="lista-datos">
          <li v-for="p in supervisables" :key="p.codigo"><span>{{ p.descripcion }}</span><span class="badge ambar">{{ p.roles.join(', ') }}</span></li>
        </ul>
      </template>
      <template v-if="auth.can('config.terminales')">
        <p class="etiqueta-seccion">Terminales autorizadas</p>
        <ul class="lista-datos">
          <li v-for="t in terminales.filter((t) => t.estado === 'activa')" :key="t.id"><span>{{ t.nombre }}</span><span class="badge verde">Activa</span></li>
          <li v-if="!terminales.some((t) => t.estado === 'activa')"><span>Aún no hay terminales emparejadas.</span></li>
        </ul>
        <div class="form-actions">
          <RouterLink :to="{ name: 'config-terminales' }" class="btn">Emparejar terminal</RouterLink>
        </div>
      </template>
    </aside>

    <AppModal :open="!!form" :title="form?.id ? form.nombre : 'Nuevo usuario'" width="40rem" @close="form = null">
      <form v-if="form" @submit.prevent="guardar">
        <div class="form-grid">
          <div class="field">
            <label for="u-nombre">Nombre</label>
            <input id="u-nombre" v-model="form.nombre" class="input" required minlength="3" maxlength="80">
          </div>
          <div class="field">
            <label for="u-correo">Correo</label>
            <input id="u-correo" v-model="form.correo" class="input" type="email" required :disabled="!!form.id">
          </div>
          <div class="field">
            <label for="u-cargo">Cargo</label>
            <input id="u-cargo" v-model="form.cargo" class="input" maxlength="60" placeholder="Cajera, Regente de farmacia…">
          </div>
          <div class="field">
            <label for="u-telefono">Teléfono</label>
            <input id="u-telefono" v-model="form.telefono" class="input" inputmode="tel" maxlength="20">
          </div>
        </div>
        <fieldset class="opciones">
          <legend>Rol</legend>
          <label v-for="rol in roles.filter((r) => r.activo)" :key="rol.id" class="check">
            <input v-model="form.rol_ids" type="checkbox" :value="rol.id"> {{ rol.nombre }}
          </label>
        </fieldset>
        <fieldset class="opciones">
          <legend>Sedes</legend>
          <label v-for="sede in sedes" :key="sede.id" class="check">
            <input v-model="form.sede_ids" type="checkbox" :value="sede.id"> {{ sede.nombre }}
          </label>
        </fieldset>
        <p v-if="!form.id" class="muted">Le enviaremos un enlace para que defina su clave. Nadie más la conoce.</p>
        <div v-if="form.id" class="acciones-usuario">
          <button class="btn btn-secundario btn-sm" type="button" :disabled="busy"
                  @click="accion('/usuario/enviar_enlace', { usuario_id: form.id }, 'Enlace enviado.')">
            {{ form.estado === 'pendiente' ? 'Reenviar enlace para definir clave' : 'Enviar enlace para cambiar clave' }}</button>
          <button v-if="form.estado === 'bloqueado'" class="btn btn-secundario btn-sm" type="button" :disabled="busy"
                  @click="accion('/usuario/desbloquear', { usuario_id: form.id }, 'Usuario desbloqueado.')">Desbloquear</button>
          <button v-if="form.mfa_activo && form.id !== auth.usuario.usuario_id" class="btn btn-secundario btn-sm" type="button"
                  @click="pedirMotivo('2fa', form)">Restablecer verificación en dos pasos</button>
          <button v-if="form.estado === 'inactivo'" class="btn btn-secundario btn-sm" type="button" :disabled="busy"
                  @click="accion('/usuario/change_status', { usuario_id: form.id, activo: true }, 'Usuario activado.')">Activar</button>
          <button v-else-if="form.id !== auth.usuario.usuario_id" class="btn btn-secundario btn-sm" type="button"
                  @click="pedirMotivo('inactivar', form)">Inactivar</button>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="form = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy" :aria-busy="busy">{{ form.id ? 'Guardar' : 'Crear usuario' }}</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!motivo" :title="motivo?.tipo === '2fa' ? 'Restablecer verificación en dos pasos' : `Inactivar a ${motivo?.usuario?.nombre}`"
              width="28rem" @close="motivo = null">
      <form v-if="motivo" @submit.prevent="confirmarMotivo">
        <p class="muted">{{ motivo.tipo === '2fa' ? 'Se cierran sus sesiones y la configurará al volver a ingresar.' : 'Se cierran sus sesiones. Su historial se conserva.' }}</p>
        <div class="field">
          <label for="m-motivo">Motivo</label>
          <input id="m-motivo" v-model="motivo.texto" class="input" required minlength="3" maxlength="200" autofocus>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="motivo = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Confirmar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!editorRol" :title="`Permisos de ${editorRol?.nombre}`" width="44rem" @close="editorRol = null">
      <form v-if="editorRol" @submit.prevent="guardarRol">
        <p v-if="!editorRol.editable" class="aviso">El rol Administrador siempre tiene todos los permisos.</p>
        <div v-for="grupo in grupos" :key="grupo.modulo" class="grupo-permisos">
          <p class="etiqueta-seccion">{{ grupo.modulo }}</p>
          <div v-for="p in grupo.permisos" :key="p.codigo" class="permiso">
            <label :for="`p-${p.codigo}`">{{ p.descripcion }}</label>
            <select :id="`p-${p.codigo}`" class="input" :value="editorRol.permisos[p.codigo] || ''" :disabled="!editorRol.editable"
                    @change="cambiarPermiso(p.codigo, $event.target.value)">
              <option value="">No</option>
              <option value="directo">Sí</option>
              <option v-if="p.supervisable" value="con_supervisor">Con supervisor</option>
            </select>
          </div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="editorRol = null">Cerrar</button>
          <button v-if="editorRol.editable" class="btn" type="submit" :disabled="busy">Guardar permisos</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!enlace" title="Enlace para definir la clave" width="34rem" @close="enlace = null">
      <p class="muted">Este servidor no tiene correo configurado: comparte este enlace con la persona por un medio seguro.
        Sirve una sola vez.</p>
      <p class="enlace-texto">{{ enlace }}</p>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="copiarEnlace">Copiar</button>
        <button class="btn" type="button" @click="enlace = null">Listo</button>
      </div>
    </AppModal>
  </div>
</template>

<style scoped>
.acciones-cabeza {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.fila {
  cursor: pointer;
}

.fila:hover td {
  background: var(--superficie-suave);
}

.fila.inactivo {
  opacity: 0.6;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.panel .etiqueta-seccion {
  margin-top: 12px;
}

.enlace-rol {
  padding: 0;
  border: 0;
  background: none;
  color: var(--texto-secundario);
  font: inherit;
  text-align: left;
  text-decoration: underline dotted;
  cursor: pointer;
}

.derecha {
  text-align: right;
}

.opciones {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: 16px 0 0;
  padding: 0;
  border: 0;
}

.opciones legend {
  width: 100%;
  margin-bottom: 6px;
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.acciones-usuario {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--divisor);
}

.grupo-permisos {
  margin-top: 10px;
}

.permiso {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  border-top: 1px solid var(--divisor);
}

.permiso .input {
  min-height: 34px;
  width: 11rem;
}

.enlace-texto {
  padding: 10px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  font-size: 13px;
  word-break: break-all;
}
</style>
