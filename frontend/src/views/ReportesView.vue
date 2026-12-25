<script setup>
import { computed, onMounted, ref } from 'vue'
import { postData } from '@/services/api'
import { normalizar } from '@/utils/busqueda'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'

// Reportes (11-13, boceto 23, F4-01 bloque 5): buscador, chips por grupo y favoritos por usuario. Cada reporte abre su pantalla
// con filtros y exportación; los de cumplimiento y el kardex llevan a la pantalla donde ya están.
const auth = useAuthStore()
const { attempt, quiet } = useAction()

const catalogo = ref(null)
const texto = ref('')
const chip = ref('todos')

const favoritos = computed(() => new Set(catalogo.value?.favoritos || []))

const grupos = computed(() => {
  if (!catalogo.value) return []
  const q = normalizar(texto.value.trim())
  const visibles = catalogo.value.reportes.filter((r) =>
    (chip.value === 'todos' || (chip.value === 'favoritos' ? favoritos.value.has(r.clave) : r.grupo === chip.value))
    && (!q || normalizar(`${r.nombre} ${r.descripcion}`).includes(q)))
  return catalogo.value.grupos.map((g) => ({ ...g, reportes: visibles.filter((r) => r.grupo === g.clave) })).filter((g) => g.reportes.length)
})

function destino(r) {
  return r.ruta || { name: 'reporte', params: { clave: r.clave } }
}

async function estrella(r) {
  const res = await attempt(() => postData('/reportes/favorito', { clave: r.clave, favorito: !favoritos.value.has(r.clave) }))
  if (res) catalogo.value.favoritos = res.favoritos
}

onMounted(async () => {
  catalogo.value = await quiet(() => postData('/reportes/catalogo'))
})
</script>

<template>
  <div>
    <PageHeader contexto="Más" titulo="Reportes" subtitulo="Todos los reportes con filtros por fecha, sede y usuario · exportables a Excel y PDF" />

    <div class="barra">
      <input v-model="texto" class="input buscador" type="search" placeholder="Buscar un reporte" aria-label="Buscar un reporte">
      <nav class="chips" aria-label="Grupos de reportes">
        <button class="chip" :class="{ activo: chip === 'todos' }" type="button" :aria-pressed="chip === 'todos'" @click="chip = 'todos'">Todos</button>
        <button class="chip" :class="{ activo: chip === 'favoritos' }" type="button" :aria-pressed="chip === 'favoritos'" @click="chip = 'favoritos'">
          ★ Favoritos
        </button>
        <button v-for="g in catalogo?.grupos || []" :key="g.clave" class="chip" :class="{ activo: chip === g.clave }" type="button"
                :aria-pressed="chip === g.clave" @click="chip = g.clave">{{ g.nombre }}</button>
      </nav>
    </div>

    <div v-if="catalogo" class="disposicion">
      <div>
        <div v-if="grupos.length" class="grupos">
          <section v-for="g in grupos" :key="g.clave" class="tarjeta grupo" :aria-labelledby="`g-${g.clave}`">
            <h2 :id="`g-${g.clave}`">{{ g.nombre }}</h2>
            <ul>
              <li v-for="r in g.reportes" :key="r.clave">
                <button class="estrella" :class="{ marcada: favoritos.has(r.clave) }" type="button" :aria-pressed="favoritos.has(r.clave)"
                        :aria-label="favoritos.has(r.clave) ? `Quitar ${r.nombre} de favoritos` : `Marcar ${r.nombre} como favorito`"
                        @click="estrella(r)">{{ favoritos.has(r.clave) ? '★' : '☆' }}</button>
                <router-link :to="destino(r)" class="reporte" :title="r.descripcion">
                  <span>{{ r.nombre }}</span><span class="flecha" aria-hidden="true">›</span>
                </router-link>
              </li>
            </ul>
          </section>
        </div>
        <p v-else class="tarjeta vacio">
          {{ chip === 'favoritos' && !texto ? 'Aún no tienes favoritos: toca la estrella de un reporte para tenerlo a mano.' : `Ningún reporte coincide con «${texto}».` }}
        </p>
      </div>

      <aside class="tarjeta lateral" aria-labelledby="t-programados">
        <h2 id="t-programados">Reportes programados</h2>
        <p class="sub">Le llegan al dueño sin entrar al sistema.</p>
        <p class="nota">Programar el envío por correo o WhatsApp llegará en una próxima versión. Mientras tanto, cada reporte se exporta a Excel o PDF.</p>
        <template v-if="catalogo.contador">
          <p class="etiqueta-seccion separado">Acceso del contador</p>
          <ul class="filas">
            <li>
              <span>Usuario de solo lectura</span>
              <span class="badge" :class="catalogo.contador.activos ? 'verde' : ''">{{ catalogo.contador.activos ? 'Activo' : 'Sin crear' }}</span>
            </li>
            <li><span>Ve los reportes de su permiso, sin datos de pacientes</span></li>
          </ul>
          <router-link v-if="auth.can('config.usuarios')" class="enlace" :to="{ name: 'config-usuarios' }">Usuarios y roles</router-link>
        </template>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.barra {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 16px;
}

.buscador {
  flex: 0 1 370px;
  min-width: 220px;
}

.disposicion {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 280px;
  gap: 16px;
  align-items: start;
}

.grupos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 16px;
  align-items: start;
}

.grupo {
  padding: 16px 18px 8px;
}

h2 {
  margin: 0 0 6px;
  font: 600 18px var(--fuente-titulo);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.grupo li {
  display: flex;
  align-items: center;
  gap: 4px;
  border-top: 1px solid var(--divisor);
}

.estrella {
  min-width: 32px;
  min-height: 40px;
  border: 0;
  background: none;
  color: var(--texto-apagado);
  font-size: 16px;
  cursor: pointer;
}

.estrella.marcada {
  color: var(--ambar);
}

.reporte {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 40px;
  padding: 8px 0;
  color: var(--texto);
  font-size: 15px;
  text-decoration: none;
}

.reporte:hover span:first-child {
  text-decoration: underline;
}

.flecha {
  color: var(--marca);
  font-size: 18px;
}

.lateral {
  padding: 16px 18px;
}

.sub {
  margin: 0;
  color: var(--texto-secundario);
  font-size: 13px;
}

.nota {
  margin: 12px 0 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--superficie-suave);
  font-size: 13px;
}

.separado {
  margin-top: 18px;
}

.filas {
  margin: 8px 0 12px;
}

.filas li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.vacio {
  padding: 18px;
  color: var(--texto-apagado);
}

@media (max-width: 1000px) {
  .disposicion {
    grid-template-columns: 1fr;
  }
}
</style>
