<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatFechaHora } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import AppModal from '@/components/AppModal.vue'

// Auditoría (F1-02 §7): quién hizo qué, cuándo, desde dónde y con qué motivo. Más la pestaña de sesiones activas
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const ACCIONES = {
  'plataforma.sesion.ingresar': 'Ingresó',
  'plataforma.sesion.ingreso_fallido': 'Intento de ingreso fallido',
  'plataforma.sesion.cerrar': 'Sesión cerrada',
  'plataforma.usuario.crear': 'Creó un usuario',
  'plataforma.usuario.editar': 'Editó un usuario',
  'plataforma.usuario.activar': 'Activó un usuario',
  'plataforma.usuario.inactivar': 'Inactivó un usuario',
  'plataforma.usuario.bloquear': 'Usuario bloqueado',
  'plataforma.usuario.desbloquear': 'Desbloqueó un usuario',
  'plataforma.usuario.enviar_enlace': 'Envió enlace de clave',
  'plataforma.usuario.definir_clave': 'Definió su clave',
  'plataforma.usuario.recuperar_clave': 'Cambió su clave con enlace',
  'plataforma.usuario.pedir_recuperacion': 'Pidió recuperar la clave',
  'plataforma.2fa.activar': 'Activó la verificación en dos pasos',
  'plataforma.2fa.desactivar': 'Desactivó la verificación en dos pasos',
  'plataforma.2fa.restablecer': 'Restableció la verificación en dos pasos',
  'plataforma.rol.crear': 'Creó un rol',
  'plataforma.rol.editar': 'Editó un rol',
  'plataforma.rol.permisos': 'Cambió permisos de un rol',
  'plataforma.terminal.crear': 'Creó una terminal',
  'plataforma.terminal.codigo': 'Generó código de terminal',
  'plataforma.terminal.emparejar': 'Emparejó una terminal',
  'plataforma.terminal.emparejar_fallido': 'Código de terminal inválido',
  'plataforma.terminal.revocar': 'Revocó una terminal',
  'plataforma.autorizacion.crear': 'Autorización del supervisor',
  'plataforma.autorizacion.fallida': 'Autorización del supervisor fallida',
  'plataforma.alerta.autorizaciones_fallidas': 'Alerta: varias autorizaciones fallidas',
  'plataforma.parametro.crear': 'Cambió un parámetro',
  'plataforma.empresa.crear': 'Creó la empresa',
  'plataforma.empresa.editar': 'Editó los datos de la empresa',
  'plataforma.sede.crear': 'Creó una sede',
  'plataforma.sede.editar': 'Editó una sede',
  'plataforma.sede.activar': 'Activó una sede',
  'plataforma.sede.inactivar': 'Inactivó una sede',
  'plataforma.caja.crear': 'Creó una caja',
  'plataforma.caja.editar': 'Editó una caja',
  'plataforma.caja.activar': 'Activó una caja',
  'plataforma.caja.inactivar': 'Inactivó una caja',
}
const FILTROS = [
  ['', 'Todas'], ['plataforma.sesion', 'Ingresos y sesiones'], ['plataforma.usuario', 'Usuarios'], ['plataforma.2fa', 'Verificación en dos pasos'],
  ['plataforma.rol', 'Roles y permisos'], ['plataforma.autorizacion', 'Autorizaciones del supervisor'], ['plataforma.terminal', 'Terminales'],
  ['plataforma.parametro', 'Parámetros'], ['plataforma.empresa', 'Empresa'], ['plataforma.sede', 'Sedes'], ['plataforma.caja', 'Cajas'],
]

const pestana = ref('registros')
// El tablero abre Auditoría con ?usuario_id= (descuentos o anulaciones fuera de lo normal)
const filtros = ref({ desde: '', hasta: '', accion: '', usuario_id: String(useRoute().query.usuario_id || '') })
const registros = ref([])
const siguiente = ref(null)
const usuarios = ref([])
const sesiones = ref([])
const detalle = ref(null)
const cerrar = ref(null)

function cuerpo(extra = {}) {
  const f = filtros.value
  return { ...(f.desde ? { desde: f.desde } : {}), ...(f.hasta ? { hasta: f.hasta } : {}), ...(f.accion ? { accion: f.accion } : {}),
           ...(f.usuario_id ? { usuario_id: f.usuario_id } : {}), ...extra }
}

async function buscar() {
  const r = await quiet(() => postData('/auditoria/list', cuerpo()))
  registros.value = r?.registros || []
  siguiente.value = r?.siguiente || null
}

async function mas() {
  const r = await quiet(() => postData('/auditoria/list', cuerpo({ despues_de: siguiente.value })))
  registros.value.push(...(r?.registros || []))
  siguiente.value = r?.siguiente || null
}

async function cargarSesiones() {
  sesiones.value = (await quiet(() => postData('/sesion/list'))) || []
}

function resumen(r) {
  if (r.motivo) return r.motivo
  const cambios = r.despues ? Object.keys(r.despues) : []
  return cambios.length ? `Cambió: ${cambios.join(', ')}` : ''
}

async function confirmarCierre() {
  const r = await attempt(() => postData('/sesion/cerrar', { sesion_id: cerrar.value.id, motivo: cerrar.value.motivo || null }),
    { success: 'Sesión cerrada.' })
  if (r === undefined) return
  cerrar.value = null
  await cargarSesiones()
}

onMounted(async () => {
  await buscar()
  if (auth.can('config.usuarios')) {
    usuarios.value = (await quiet(() => postData('/usuario/list'))) || []
    await cargarSesiones()
  }
})
</script>

<template>
  <div>
    <PageHeader contexto="Más · Configuración" titulo="Auditoría" subtitulo="Quién hizo qué, cuándo, desde dónde y por qué">
      <RouterLink v-if="auth.can('config.usuarios', 'config.empresa', 'config.terminales')" :to="{ name: 'configuracion' }"
                  class="btn btn-secundario">Volver a configuración</RouterLink>
    </PageHeader>

    <nav class="chips pestanas" aria-label="Secciones de auditoría">
      <button class="chip" :class="{ activo: pestana === 'registros' }" type="button" @click="pestana = 'registros'">Registros</button>
      <button v-if="auth.can('config.usuarios')" class="chip" :class="{ activo: pestana === 'sesiones' }" type="button"
              @click="pestana = 'sesiones'; cargarSesiones()">Sesiones activas ({{ sesiones.length }})</button>
    </nav>

    <template v-if="pestana === 'registros'">
      <form class="filtros" @submit.prevent="buscar">
        <div class="field"><label for="f-desde">Desde</label><input id="f-desde" v-model="filtros.desde" class="input" type="date"></div>
        <div class="field"><label for="f-hasta">Hasta</label><input id="f-hasta" v-model="filtros.hasta" class="input" type="date"></div>
        <div class="field">
          <label for="f-accion">Tipo</label>
          <select id="f-accion" v-model="filtros.accion" class="input">
            <option v-for="[valor, nombre] in FILTROS" :key="valor" :value="valor">{{ nombre }}</option>
          </select>
        </div>
        <div v-if="usuarios.length" class="field">
          <label for="f-usuario">Usuario</label>
          <select id="f-usuario" v-model="filtros.usuario_id" class="input">
            <option value="">Todos</option>
            <option v-for="u in usuarios" :key="u.id" :value="u.id">{{ u.nombre }}</option>
          </select>
        </div>
        <button class="btn" type="submit">Filtrar</button>
      </form>

      <section class="tarjeta tarjeta-tabla" aria-label="Registros de auditoría">
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Fecha</th><th>Usuario</th><th>Acción</th><th>Detalle</th><th>IP</th></tr></thead>
            <tbody>
              <tr v-for="r in registros" :key="r.id" class="fila" tabindex="0" @click="detalle = r" @keydown.enter="detalle = r">
                <td class="fecha">{{ formatFechaHora(r.creado_en) }}</td>
                <td>{{ r.usuario || '—' }}</td>
                <td>
                  {{ ACCIONES[r.accion] || r.accion }}
                  <span v-if="r.autorizacion_id" class="badge ambar">Con supervisor</span>
                  <span v-if="r.sensible" class="badge morado">Sensible</span>
                </td>
                <td class="detalle">{{ resumen(r) }}</td>
                <td>{{ r.ip || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="!registros.length" class="vacio">No hay registros con esos filtros.</p>
        </div>
        <div v-if="siguiente" class="mas"><button class="btn btn-secundario" type="button" @click="mas">Ver más</button></div>
      </section>
    </template>

    <section v-else class="tarjeta tarjeta-tabla" aria-label="Sesiones activas">
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead><tr><th>Usuario</th><th>Desde</th><th>Último uso</th><th>Dispositivo</th><th>IP</th><th><span class="visually-hidden">Acciones</span></th></tr></thead>
          <tbody>
            <tr v-for="s in sesiones" :key="s.id">
              <td>{{ s.usuario }} <span v-if="s.actual" class="badge verde">Esta sesión</span>
                <span v-if="s.sospechosa" class="badge rojo">Sospechosa</span></td>
              <td>{{ formatFechaHora(s.inicio) }}</td>
              <td>{{ formatFechaHora(s.ultimo_uso) }}</td>
              <td>{{ s.dispositivo }}</td>
              <td>{{ s.ip || '—' }}</td>
              <td class="derecha">
                <button v-if="!s.actual" class="btn btn-secundario btn-sm" type="button" :aria-label="`Cerrar sesión de ${s.usuario}`"
                        @click="cerrar = { ...s, motivo: '' }">Cerrar sesión</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <AppModal :open="!!detalle" :title="ACCIONES[detalle?.accion] || detalle?.accion || ''" width="36rem" @close="detalle = null">
      <ul v-if="detalle" class="lista-datos">
        <li><span>Fecha</span><strong>{{ formatFechaHora(detalle.creado_en) }}</strong></li>
        <li><span>Usuario</span><strong>{{ detalle.usuario || '—' }}</strong></li>
        <li><span>Código de acción</span><code>{{ detalle.accion }}</code></li>
        <li v-if="detalle.motivo"><span>Motivo</span><strong>{{ detalle.motivo }}</strong></li>
        <li v-if="detalle.ip"><span>IP</span><strong>{{ detalle.ip }}</strong></li>
      </ul>
      <div v-if="detalle?.antes || detalle?.despues" class="cambios">
        <div v-if="detalle.antes"><p class="etiqueta-seccion">Antes</p><pre>{{ JSON.stringify(detalle.antes, null, 2) }}</pre></div>
        <div v-if="detalle.despues"><p class="etiqueta-seccion">Después</p><pre>{{ JSON.stringify(detalle.despues, null, 2) }}</pre></div>
      </div>
    </AppModal>

    <AppModal :open="!!cerrar" :title="`Cerrar la sesión de ${cerrar?.usuario}`" width="28rem" @close="cerrar = null">
      <form v-if="cerrar" @submit.prevent="confirmarCierre">
        <p class="muted">Tendrá que ingresar de nuevo en ese dispositivo.</p>
        <div class="field"><label for="c-motivo">Motivo (opcional)</label><input id="c-motivo" v-model="cerrar.motivo" class="input" maxlength="200"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="cerrar = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Cerrar sesión</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.pestanas {
  margin-bottom: 16px;
}

.filtros {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  margin-bottom: 16px;
}

.fila {
  cursor: pointer;
}

.fila:hover td {
  background: var(--superficie-suave);
}

.fecha {
  white-space: nowrap;
}

.detalle {
  max-width: 22rem;
  color: var(--texto-secundario);
}

.mas {
  padding: 12px;
  text-align: center;
}

.derecha {
  text-align: right;
}

.cambios {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
  gap: 12px;
  margin-top: 12px;
}

pre {
  margin: 4px 0 0;
  padding: 10px;
  overflow-x: auto;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  font-size: 12px;
}
</style>
