<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { postData } from '@/services/api'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import { fechaCorta, fechaLarga, formatFechaHora, saludo } from '@/utils/format'
import { esDeRol } from '@/utils/menu'

// Inicio por rol (F3-01 tarea 7.5): el cajero va directo a la caja y el dueño y el regente al tablero. Bodega ve lo que tiene
// pendiente (compras por recibir, lotes por ubicar, conteos abiertos); el contador, dónde están sus exportes.
// El regente (F4-01 tarea 3.8) ve lo de farmacia de su sede: vencimientos, controlados, temperatura, productos sin INVIMA y
// fórmulas con entregas pendientes
const auth = useAuthStore()
const router = useRouter()
const { quiet } = useAction()
const datos = ref(null)

// Lo de bodega: quien registra compras o mueve inventario (el contador ve compras e inventario, pero no opera)
const regente = computed(() => esDeRol(auth, 'regente') && auth.can('controlados.ver'))
const pideDatos = computed(() => regente.value || auth.can('compras.registrar', 'ubicaciones.editar'))
const farmacia = computed(() => datos.value?.farmacia)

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

const SEMAFORO = [
  { clave: 'vencido', nombre: 'Vencidos', tono: 'rojo' },
  { clave: 'rojo', nombre: 'Vencen pronto', tono: 'rojo' },
  { clave: 'ambar', nombre: 'Por vigilar', tono: 'ambar' },
]

const CONDICION = { cuarentena: 'Cuarentena', devoluciones: 'Devoluciones' }

onMounted(async () => {
  if (pideDatos.value) {
    datos.value = await quiet(() => postData('/tablero/inicio', { sede_id: auth.usuario?.sedes?.[0]?.id, ...(regente.value ? { farmacia: true } : {}) }))
  }
})
</script>

<template>
  <div>
    <PageHeader :contexto="fechaLarga()" :titulo="`${saludo()}, ${auth.usuario?.nombre?.split(' ')[0] || ''}`"
                :subtitulo="datos?.sede?.nombre || auth.usuario?.empresa?.nombre" />

    <div v-if="farmacia" class="rejilla farmacia">
      <section v-if="farmacia.temperatura" class="tarjeta" aria-labelledby="t-temp">
        <div class="cabeza">
          <h2 id="t-temp">Temperatura y humedad</h2>
          <RouterLink class="enlace" :to="{ name: 'temperatura' }">Ir a la planilla</RouterLink>
        </div>
        <p class="grande">{{ farmacia.temperatura.hechas }} de {{ farmacia.temperatura.del_dia }} <small>tomas de hoy</small></p>
        <ul class="filas">
          <li v-for="p in farmacia.temperatura.pendientes" :key="`${p.area_id}-${p.hora}`">
            <span>{{ p.area }} · {{ p.nombre }}</span><span class="badge ambar">Pendiente</span>
          </li>
          <li v-for="(f, i) in farmacia.temperatura.fuera_hoy" :key="`f${i}`">
            <span>{{ f.area }} {{ f.hora }}: {{ f.temperatura }}</span><span class="badge rojo">Fuera de rango</span>
          </li>
          <li v-if="farmacia.temperatura.nevera?.texto">
            <span>{{ farmacia.temperatura.nevera.area }} ahora <small class="sub">Rango {{ farmacia.temperatura.nevera.rango }}</small></span>
            <strong :class="farmacia.temperatura.nevera.fuera ? 'rojo-texto' : 'verde-texto'">{{ farmacia.temperatura.nevera.texto }}</strong>
          </li>
        </ul>
        <p v-if="!farmacia.temperatura.pendientes.length && farmacia.temperatura.siguiente" class="muted pequeno">
          Siguiente: {{ farmacia.temperatura.siguiente.area }} a las {{ farmacia.temperatura.siguiente.texto }}.</p>
      </section>

      <section v-if="farmacia.controlados" class="tarjeta" aria-labelledby="t-ctrl">
        <div class="cabeza">
          <h2 id="t-ctrl">Controlados</h2>
          <RouterLink class="enlace" :to="{ name: 'controlados' }">Ir a controlados</RouterLink>
        </div>
        <ul class="filas">
          <li><span>Dispensaciones de hoy</span><strong>{{ farmacia.controlados.hoy.ventas }} · {{ farmacia.controlados.hoy.unidades }} unid.</strong></li>
          <li>
            <span>Diferencias en el último conteo</span>
            <RouterLink v-if="farmacia.controlados.productos" class="rojo-texto fuerte" :to="{ name: 'controlados', query: { t: 'saldos' } }">
              {{ farmacia.controlados.productos }} {{ farmacia.controlados.productos === 1 ? 'producto' : 'productos' }}</RouterLink>
            <strong v-else class="verde-texto">Ninguna</strong>
          </li>
          <li><span>Último conteo</span><span class="muted">{{ farmacia.controlados.ultimo_conteo ? formatFechaHora(farmacia.controlados.ultimo_conteo) : 'Sin conteos' }}</span></li>
          <li v-for="a in farmacia.controlados.alertas" :key="a.tipo + (a.titulo || '')">
            <RouterLink :to="{ name: a.ruta, query: a.consulta }">{{ a.titulo }}</RouterLink><span class="badge ambar">Pendiente</span>
          </li>
        </ul>
      </section>

      <section v-if="farmacia.vencimientos" class="tarjeta" aria-labelledby="t-venc">
        <div class="cabeza">
          <h2 id="t-venc">Vencimientos</h2>
          <RouterLink class="enlace" :to="{ name: 'lotes' }">Ver lotes</RouterLink>
        </div>
        <div class="semaforo">
          <div v-for="s in SEMAFORO" :key="s.clave" class="cifra" :class="farmacia.vencimientos.kpis[s.clave].lotes ? s.tono : ''">
            <strong>{{ farmacia.vencimientos.kpis[s.clave].lotes }}</strong><small>{{ s.nombre }}</small>
          </div>
        </div>
        <ul v-if="farmacia.vencimientos.lotes.length" class="filas">
          <li v-for="l in farmacia.vencimientos.lotes" :key="l.lote_id + l.codigo_ubicacion">
            <span><strong>{{ l.producto }}</strong><small class="sub">Lote {{ l.lote }} · {{ l.cantidad }}</small></span>
            <span class="badge" :class="l.estado === 'rojo' ? 'rojo' : 'ambar'">{{ l.dias }} días</span>
          </li>
        </ul>
      </section>

      <section class="tarjeta" aria-labelledby="t-cumpl">
        <h2 id="t-cumpl">Registros y fórmulas</h2>
        <ul class="filas">
          <li>
            <span>Productos sin registro INVIMA</span>
            <RouterLink v-if="farmacia.sin_invima" class="ambar-texto fuerte" :to="{ name: 'productos', query: { filtro: 'sin_invima' } }">
              {{ farmacia.sin_invima }}</RouterLink>
            <strong v-else class="verde-texto">Al día</strong>
          </li>
          <li v-if="farmacia.invima_vencido"><span>Registros INVIMA vencidos</span><strong class="rojo-texto">{{ farmacia.invima_vencido }}</strong></li>
          <li><span>Ventas con fórmula hoy</span><strong>{{ farmacia.formula_hoy.ventas }}</strong></li>
          <li v-if="farmacia.sismed">
            <span>Reporte SISMED · {{ farmacia.sismed.periodo }}</span>
            <RouterLink :to="{ name: 'sismed' }" :class="farmacia.sismed.generado_en ? 'verde-texto' : 'ambar-texto fuerte'">
              {{ farmacia.sismed.generado_en ? 'Generado' : 'Pendiente' }}</RouterLink>
          </li>
        </ul>
        <template v-if="farmacia.formulas_pendientes">
          <h3 class="subtitulo">Fórmulas con entrega pendiente</h3>
          <ul v-if="farmacia.formulas_pendientes.length" class="filas">
            <li v-for="f in farmacia.formulas_pendientes" :key="f.formula_id + f.producto">
              <span><strong>{{ f.producto }}</strong><small class="sub">Fórmula del {{ fechaCorta(f.expedida) }}</small></span>
              <span class="badge ambar">Faltan {{ f.faltan }}</span>
            </li>
          </ul>
          <p v-else class="vacio">Ninguna entrega parcial reciente.</p>
        </template>
      </section>
    </div>

    <div v-if="datos?.por_recibir || datos?.por_ubicar || datos?.conteos || exportes.length" class="rejilla">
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

    <section v-else-if="!pideDatos && !farmacia" class="tarjeta">
      <h2>Tu rol aún no tiene pantallas disponibles</h2>
      <p class="muted">Las pantallas de tu rol ({{ auth.usuario?.roles?.map((r) => r.nombre).join(', ') }}) se habilitan a
        medida que se activan los módulos. Si necesitas algo ya, pídeselo al administrador de la droguería.</p>
    </section>
    <p v-else-if="!datos" class="muted">Cargando…</p>
  </div>
</template>

<style scoped>
.farmacia {
  margin-bottom: 16px;
}

.grande {
  margin: 10px 0 0;
  font: 600 28px var(--fuente-titulo);
}

.grande small {
  font: 400 14px var(--fuente);
  color: var(--texto-apagado);
}

.subtitulo {
  margin: 16px 0 0;
  font-size: 14px;
  font-weight: 600;
}

.semaforo {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-top: 10px;
}

.cifra {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--superficie-suave);
}

.cifra strong {
  display: block;
  font-size: 20px;
}

.cifra small {
  color: var(--texto-apagado);
  font-size: 12px;
}

.cifra.rojo strong {
  color: var(--rojo-texto);
}

.cifra.ambar strong {
  color: var(--ambar);
}

.rojo-texto {
  color: var(--rojo-texto);
}

.verde-texto {
  color: var(--verde);
}

.ambar-texto {
  color: var(--ambar);
}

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
