<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import { fechaLarga, formatFechaHora, saludo } from '@/utils/format'

// Inicio por rol (F3-01 tarea 7.5): el cajero va directo a la caja y el dueño y el regente al tablero. Bodega ve lo que tiene
// pendiente (compras por recibir, lotes por ubicar, conteos abiertos); el contador, dónde están sus exportes.
// El inicio del regente se completa en la fase 4 (temperatura, controlados)
const auth = useAuthStore()
const router = useRouter()
const { quiet } = useAction()
const datos = ref(null)

// Lo de bodega: quien registra compras o mueve inventario (el contador ve compras e inventario, pero no opera)
const pideDatos = computed(() => auth.can('compras.registrar', 'ubicaciones.editar'))

// Pantallas donde el contador exporta (solo las que su rol abre)
const EXPORTES = [
  { nombre: 'Turnos y arqueos', detalle: 'Cierres, efectivo esperado y contado, diferencias.', ruta: 'turnos' },
  { nombre: 'Cartera y pagos', detalle: 'Cuentas por pagar, pagos a proveedores y bancos.', ruta: 'cartera' },
  { nombre: 'Gastos', detalle: 'Gastos del periodo con su soporte.', ruta: 'gastos' },
  { nombre: 'Compras', detalle: 'Facturas de proveedores recibidas.', ruta: 'compras' },
  { nombre: 'Créditos', detalle: 'Cartera de clientes por antigüedad.', ruta: 'creditos' },
  { nombre: 'Lotes y vencimientos', detalle: 'Existencias por lote con su valor.', ruta: 'lotes' },
]
const exportes = computed(() => (auth.can('reportes.exportar', 'reportes.ver')
  ? EXPORTES.filter((e) => router.hasRoute(e.ruta) && router.resolve({ name: e.ruta }).matched.every((r) => !r.meta.permisos || auth.can(...r.meta.permisos)))
  : []))

const CONDICION = { cuarentena: 'Cuarentena', devoluciones: 'Devoluciones' }

onMounted(async () => {
  if (pideDatos.value) datos.value = await quiet(() => postData('/tablero/inicio', { sede_id: auth.usuario?.sedes?.[0]?.id }))
})
</script>

<template>
  <div>
    <PageHeader :contexto="fechaLarga()" :titulo="`${saludo()}, ${auth.usuario?.nombre?.split(' ')[0] || ''}`"
                :subtitulo="datos?.sede?.nombre || auth.usuario?.empresa?.nombre" />

    <div v-if="datos || exportes.length" class="rejilla">
      <section v-if="datos?.por_recibir" class="tarjeta" aria-labelledby="t-recibir">
        <div class="cabeza">
          <h2 id="t-recibir">Compras por recibir</h2>
          <RouterLink class="enlace" :to="{ name: 'compras' }">Ir a compras</RouterLink>
        </div>
        <ul v-if="datos.por_recibir.length" class="filas">
          <li v-for="b in datos.por_recibir" :key="b.id">
            <RouterLink :to="{ name: 'compras', query: { b: b.id } }">{{ b.proveedor || 'Sin proveedor' }}</RouterLink>
            <span class="muted">{{ b.usuario }} · {{ formatFechaHora(b.actualizado_en) }}</span>
          </li>
        </ul>
        <p v-else class="vacio">No hay compras a medio registrar.</p>
      </section>

      <section v-if="datos?.por_ubicar" class="tarjeta" aria-labelledby="t-ubicar">
        <div class="cabeza">
          <h2 id="t-ubicar">Lotes por ubicar</h2>
          <RouterLink class="enlace" :to="{ name: 'lotes', query: { filtro: 'cuarentena' } }">Ver lotes</RouterLink>
        </div>
        <p class="muted pequeno">En cuarentena o devoluciones: decide si vuelven a la venta, se devuelven o son merma.</p>
        <ul v-if="datos.por_ubicar.length" class="filas">
          <li v-for="l in datos.por_ubicar" :key="`${l.lote_id}-${l.ubicacion}`">
            <span><strong>{{ l.producto }}</strong><small class="sub">Lote {{ l.lote }} · {{ l.unidades }} unid.</small></span>
            <span class="badge" :class="l.condicion === 'cuarentena' ? 'ambar' : 'neutro'">{{ CONDICION[l.condicion] || l.ubicacion }}</span>
          </li>
        </ul>
        <p v-else class="vacio">Nada en cuarentena ni en devoluciones.</p>
      </section>

      <section v-if="datos?.conteos" class="tarjeta" aria-labelledby="t-conteos">
        <div class="cabeza">
          <h2 id="t-conteos">Conteos pendientes</h2>
          <RouterLink class="enlace" :to="{ name: 'ubicaciones' }">Ir a ubicaciones</RouterLink>
        </div>
        <ul v-if="datos.conteos.length" class="filas">
          <li v-for="c in datos.conteos" :key="c.id">
            <RouterLink :to="{ name: 'conteo', params: { id: c.id } }">{{ c.ubicacion }} ({{ c.codigo }})</RouterLink>
            <span class="muted">Abierto {{ formatFechaHora(c.abierto_en) }}</span>
          </li>
        </ul>
        <p v-else class="vacio">No hay conteos abiertos.</p>
      </section>

      <section v-if="exportes.length" class="tarjeta" aria-labelledby="t-exportes">
        <h2 id="t-exportes">Tus exportes</h2>
        <p class="muted pequeno">Cada pantalla tiene su botón «Exportar» con los filtros que elijas.</p>
        <ul class="filas">
          <li v-for="e in exportes" :key="e.ruta">
            <span><RouterLink :to="{ name: e.ruta }" class="fuerte">{{ e.nombre }}</RouterLink><small class="sub">{{ e.detalle }}</small></span>
          </li>
        </ul>
      </section>
    </div>

    <section v-else-if="!pideDatos" class="tarjeta">
      <h2>Tu rol aún no tiene pantallas disponibles</h2>
      <p class="muted">Las pantallas de tu rol ({{ auth.usuario?.roles?.map((r) => r.nombre).join(', ') }}) se habilitan a
        medida que se activan los módulos. Si necesitas algo ya, pídeselo al administrador de la droguería.</p>
    </section>
    <p v-else class="muted">Cargando…</p>
  </div>
</template>

<style scoped>
.rejilla {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
  align-items: start;
}

.cabeza {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.enlace {
  color: var(--marca);
  font-size: 14px;
  font-weight: 600;
}

.fuerte {
  font-weight: 600;
}

.pequeno {
  margin: 6px 0 0;
  font-size: 13px;
}

.filas {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.filas li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.vacio {
  margin: 10px 0 0;
  color: var(--texto-apagado);
  font-size: 14px;
}
</style>
