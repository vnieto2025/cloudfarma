<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore, terminalGuardada } from '@/stores/auth'
import { postData, post } from '@/services/api'
import { useAction } from '@/composables/useAction'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AlertasFacturacion from '@/components/AlertasFacturacion.vue'
import SugerenciaDialog from '@/components/compras/SugerenciaDialog.vue'
import { fechaLarga, formatMoney, formatPct, saludo } from '@/utils/format'

// Tablero del dueño y el regente (docs/10-tablero.md, boceto 09, F3-01 bloque 7): indicadores del día, lo que pide atención,
// "Para revisar esta semana", vencimientos, inventario, ventas por hora, próximos 7 días y farmacia. En el celular, una columna
const auth = useAuthStore()
const router = useRouter()
const { quiet } = useAction()

const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const datos = ref(null)
const sugerencia = ref(false)
const terminal = terminalGuardada()

const PASOS = [
  { titulo: 'Datos de la empresa y logo', detalle: 'NIT, razón social y parámetros principales.', ruta: 'config-empresa' },
  { titulo: 'Emparejar la primera terminal', detalle: 'El computador o la tablet de la caja.', ruta: 'config-terminales' },
  { titulo: 'Crear usuarios', detalle: 'Regente, cajeros, bodega y contador, cada uno con su rol.', ruta: 'config-usuarios' },
  { titulo: 'Cargar productos', detalle: 'Desde el catálogo maestro o un archivo de Excel.', ruta: 'productos' },
  { titulo: 'Cargar inventario inicial', detalle: 'Lotes, vencimientos y ubicaciones.', ruta: 'lotes' },
]
const pasos = computed(() => PASOS.filter((p) => router.hasRoute(p.ruta)))

const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const diaPasado = DIAS[new Date().getDay()]

async function cargar(recalcular = false) {
  const r = await quiet(() => postData('/tablero/resumen', { sede_id: sedeId.value, ...(recalcular ? { recalcular: true } : {}) }))
  if (r) datos.value = r
}

const ind = computed(() => datos.value?.indicadores)

const ventas = computed(() => {
  const v = ind.value?.variacion_ventas
  if (v == null) return { detalle: `Sin ventas el ${diaPasado} pasado a esta hora`, tono: '' }
  return { detalle: `${v >= 0 ? '▲' : '▼'} ${formatPct(Math.abs(v))} vs. ${diaPasado} pasado`, tono: v >= 0 ? 'verde' : 'rojo' }
})

// Utilidad: la API solo la manda con ver.costos (y la cifra con ver.utilidad)
const utilidad = computed(() => {
  const r = ind.value?.rentabilidad
  if (!r || r.utilidad_bruta === undefined) return null
  const partes = []
  if (r.margen_utilidad != null) partes.push(`Margen ${formatPct(r.margen_utilidad, 1)}`)
  if (r.lineas_sin_costo) partes.push(`${r.lineas_sin_costo} ${r.lineas_sin_costo === 1 ? 'línea sin costo no cuenta' : 'líneas sin costo no cuentan'}`)
  return { valor: formatMoney(r.utilidad_bruta), detalle: partes.join(' · ') || 'Sin ventas hoy',
           tono: r.lineas_sin_costo ? 'ambar' : '' }
})

const efectivo = computed(() => {
  const i = ind.value
  if (!i) return null
  return { valor: i.efectivo_esperado == null ? 'Conteo ciego' : formatMoney(i.efectivo_esperado),
           detalle: `${i.cajas_abiertas} de ${i.cajas} ${i.cajas === 1 ? 'caja abierta' : 'cajas abiertas'}` }
})

// ---------- Alertas ----------

function destino(a) {
  return { name: a.ruta, query: a.consulta || {} }
}

async function marcar(a, estado) {
  await quiet(() => post('/tablero/alerta_estado', { alerta_id: a.id, estado }))
  if (estado === 'resuelta') {
    for (const lista of ['alertas', 'revisar']) datos.value[lista] = datos.value[lista].filter((x) => x.id !== a.id)
  } else {
    a.estado = 'vista'
  }
}

function abrirAlerta(a) {
  if (a.estado === 'nueva') marcar(a, 'vista')
  if (a.ruta === 'compras' && a.consulta?.sugerido) {
    sugerencia.value = true
    return
  }
  if (router.hasRoute(a.ruta)) router.push(destino(a))
}

// ---------- Vencimientos ----------

const semaforo = computed(() => {
  const v = datos.value?.vencimientos
  if (!v) return []
  const rojo = v.semaforo.rojo_dias
  const ambar = v.semaforo.ambar_dias
  return [
    { clave: 'rojo', titulo: `Menos de ${rojo} días`, ...v.kpis.rojo },
    { clave: 'ambar', titulo: `${rojo} a ${ambar} días`, ...v.kpis.ambar },
    { clave: 'verde', titulo: `Más de ${ambar} días`, ...v.kpis.verde, enOrden: true },
  ]
})

function accionLote(l) {
  if (l.liquidacion) return { texto: `Liquidación −${l.liquidacion.porcentaje} %`, to: { name: 'promociones' } }
  if (l.en_bodega) return { texto: 'Pasar a exhibición', to: { name: 'lotes', query: { filtro: 'por_vencer' } } }
  if (auth.can('promociones.editar')) return { texto: 'Liquidar', to: { name: 'promociones', query: { plantilla: 'liquidar' } } }
  return { texto: 'Ver lote', to: { name: 'lotes', query: { filtro: 'por_vencer' } } }
}

// ---------- Ventas por hora ----------

const horas = computed(() => datos.value?.ventas_por_hora?.horas || [])
const maximo = computed(() => Math.max(...horas.value.map((h) => h.total), 1))

function hora12(h) {
  return h % 12 === 0 ? 12 : h % 12
}

function franja(h) {
  return `${hora12(h)} a ${hora12(h + 1)} ${h + 1 < 12 || h + 1 === 24 ? 'a. m.' : 'p. m.'}`
}

// ---------- Próximos 7 días ----------

const INSIGNIAS = { en_mora: ['En mora', 'rojo'], hoy: ['Hoy', 'ambar'], pendiente: ['Pendiente', 'verde'], invima: ['INVIMA', 'azul'],
                    dian: ['DIAN', 'celeste'] }

function diaSemana(fecha) {
  const d = new Date(`${fecha}T12:00:00`)
  return { dia: d.toLocaleDateString('es-CO', { weekday: 'short' }).replace('.', '').toUpperCase(), numero: d.getDate() }
}

onMounted(() => cargar())
</script>

<template>
  <div class="tablero">
    <PageHeader :contexto="fechaLarga()" :titulo="`${saludo()}, así va tu droguería`">
      <span v-if="auth.usuario?.empresa?.estado === 'prueba'" class="badge ambar terminal">En prueba</span>
      <span v-if="terminal && auth.usuario?.terminal_verificada" class="badge verde terminal">Terminal autorizada · {{ terminal.nombre }}</span>
      <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargar()">
        <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
      </select>
      <RouterLink v-if="auth.can('compras.registrar') && router.hasRoute('compras')" class="btn btn-secundario" :to="{ name: 'compras' }">Nueva compra</RouterLink>
      <RouterLink v-if="auth.can('caja.vender')" class="btn" :to="{ name: 'caja' }">+ Nueva venta</RouterLink>
    </PageHeader>

    <AlertasFacturacion v-if="auth.can('facturacion.ver')" class="bloque" />

    <p v-if="!datos" class="muted">Cargando el tablero…</p>
    <template v-else>
      <section v-if="datos.primeros_pasos && auth.can('config.empresa')" class="tarjeta bloque" aria-labelledby="t-pasos">
        <h2 id="t-pasos">Primeros pasos</h2>
        <p class="muted">Aún no hay ventas. Deja la droguería lista para vender en este orden.</p>
        <ol class="pasos">
          <li v-for="(paso, i) in pasos" :key="paso.titulo">
            <span class="numero" aria-hidden="true">{{ i + 1 }}</span>
            <div><RouterLink :to="{ name: paso.ruta }" class="fuerte">{{ paso.titulo }}</RouterLink><p class="muted">{{ paso.detalle }}</p></div>
          </li>
        </ol>
      </section>

      <div class="kpis bloque">
        <KpiCard etiqueta="Ventas hoy" :valor="formatMoney(ind.ventas_hoy)" :detalle="ventas.detalle" :tono="ventas.tono" />
        <KpiCard v-if="utilidad" etiqueta="Utilidad bruta" :valor="utilidad.valor" :detalle="utilidad.detalle" :tono="utilidad.tono" />
        <KpiCard etiqueta="Ventas registradas" :valor="ind.ventas_registradas.toLocaleString('es-CO')"
                 :detalle="ind.ticket_promedio ? `Ticket promedio ${formatMoney(ind.ticket_promedio)}` : 'Aún sin ventas hoy'" />
        <KpiCard etiqueta="Efectivo esperado en caja" :valor="efectivo.valor" :detalle="efectivo.detalle" />
      </div>

      <section v-if="datos.alertas.length" class="tarjeta bloque atencion" aria-labelledby="t-atencion">
        <div class="cabeza">
          <h2 id="t-atencion">Pide atención hoy</h2>
          <button class="enlace" type="button" @click="cargar(true)">Actualizar</button>
        </div>
        <ul class="alertas">
          <li v-for="a in datos.alertas" :key="a.id" :class="{ nueva: a.estado === 'nueva' }">
            <span class="punto" :class="a.nivel" aria-hidden="true" />
            <div class="texto">
              <strong>{{ a.titulo }}</strong>
              <span class="muted">{{ a.detalle }}</span>
            </div>
            <div class="acciones-alerta">
              <button v-if="a.accion" class="enlace" type="button" @click="abrirAlerta(a)">{{ a.accion }}</button>
              <button class="cerrar" type="button" :aria-label="`Marcar como resuelta: ${a.titulo}`" title="Marcar como resuelta"
                      @click="marcar(a, 'resuelta')">✓</button>
            </div>
          </li>
        </ul>
      </section>

      <div class="rejilla">
        <section class="tarjeta revisar" aria-labelledby="t-revisar">
          <div class="cabeza">
            <h2 id="t-revisar">Para revisar esta semana</h2>
            <span class="muted pequeno">Comparado con las 4 semanas anteriores</span>
          </div>
          <ul v-if="datos.revisar.length" class="alertas">
            <li v-for="a in datos.revisar" :key="a.id" :class="{ nueva: a.estado === 'nueva' }">
              <span class="punto" :class="a.nivel" aria-hidden="true" />
              <div class="texto">
                <strong>{{ a.titulo }}</strong>
                <span class="muted">{{ a.detalle }}</span>
              </div>
              <div class="acciones-alerta">
                <button v-if="a.accion" class="enlace" type="button" @click="abrirAlerta(a)">{{ a.accion }}</button>
                <button class="cerrar" type="button" :aria-label="`Marcar como revisada: ${a.titulo}`" title="Marcar como revisada"
                        @click="marcar(a, 'resuelta')">✓</button>
              </div>
            </li>
          </ul>
          <p v-else class="vacio">Nada fuera de lo normal esta semana.</p>
        </section>

        <section class="tarjeta vencimientos" aria-labelledby="t-venc">
          <div class="cabeza">
            <h2 id="t-venc">Vencimientos</h2>
            <RouterLink v-if="auth.can('inventario.ver')" class="enlace" :to="{ name: 'lotes' }">Ver todos los lotes</RouterLink>
          </div>
          <div class="semaforo">
            <div v-for="s in semaforo" :key="s.clave" class="mosaico" :class="s.clave">
              <span class="titulo-mosaico"><span class="punto" :class="s.clave" aria-hidden="true" />{{ s.titulo }}</span>
              <strong>{{ s.lotes.toLocaleString('es-CO') }} {{ s.lotes === 1 ? 'lote' : 'lotes' }}</strong>
              <span>{{ s.enOrden ? 'En orden' : s.valor_costo !== undefined ? formatMoney(s.valor_costo) : `${s.unidades.toLocaleString('es-CO')} unid.` }}</span>
            </div>
          </div>
          <table v-if="datos.vencimientos.lotes.length" class="tabla">
            <thead><tr><th>Producto · lote</th><th class="ocultar-movil">Ubicación</th><th>Vence</th><th><span class="sr">Acción</span></th></tr></thead>
            <tbody>
              <tr v-for="l in datos.vencimientos.lotes" :key="`${l.lote_id}-${l.codigo_ubicacion}`">
                <td><strong>{{ l.producto }}</strong><small class="sub">Lote {{ l.lote }} · {{ l.cantidad }}</small></td>
                <td class="ocultar-movil">{{ l.ubicacion }}</td>
                <td><span class="badge" :class="l.estado === 'rojo' ? 'rojo' : 'ambar'">{{ l.dias }} {{ l.dias === 1 ? 'día' : 'días' }}</span></td>
                <td class="der"><RouterLink class="enlace" :to="accionLote(l).to">{{ accionLote(l).texto }}</RouterLink></td>
              </tr>
            </tbody>
          </table>
          <p v-else class="vacio">Ningún lote vence en los próximos {{ datos.vencimientos.semaforo.ambar_dias }} días.</p>
        </section>

        <section class="tarjeta inventario" aria-labelledby="t-inv">
          <div class="cabeza">
            <h2 id="t-inv">Inventario que pide acción</h2>
            <button v-if="auth.can('compras.ver')" class="btn btn-secundario" type="button" @click="sugerencia = true">Armar pedido sugerido</button>
          </div>
          <h3 class="subtitulo">Agotados o bajo el mínimo</h3>
          <ul v-if="datos.inventario.productos.length" class="filas">
            <li v-for="p in datos.inventario.productos" :key="p.producto_id">
              <span>{{ p.producto }}</span>
              <span :class="p.existencia <= 0 ? 'rojo-texto' : 'muted'">{{ p.existencia <= 0 ? 'Agotado' : `${p.existencia.toLocaleString('es-CO')} de mín. ${p.minimo}` }}</span>
            </li>
          </ul>
          <p v-else class="vacio">Todo por encima del mínimo.</p>
          <h3 class="subtitulo">Ventas perdidas · últimos 7 días</h3>
          <ul v-if="datos.inventario.ventas_perdidas.productos.length" class="filas">
            <li v-for="p in datos.inventario.ventas_perdidas.productos" :key="p.producto_id">
              <span>{{ p.producto }}</span>
              <span class="ambar-texto">{{ p.veces }} {{ p.veces === 1 ? 'búsqueda' : 'búsquedas' }}</span>
            </li>
          </ul>
          <p v-else class="vacio">Nadie se fue sin lo que buscaba.</p>
        </section>

        <section class="tarjeta horas" aria-labelledby="t-horas">
          <h2 id="t-horas">Ventas por hora · hoy</h2>
          <div class="grafico" role="img" :aria-label="`Ventas por hora de hoy. ${datos.ventas_por_hora.pico ? `Pico de ${franja(datos.ventas_por_hora.pico.hora)}` : 'Sin ventas aún'}`">
            <div v-for="h in horas" :key="h.hora" class="columna" :class="{ futura: h.futura }" :tabindex="h.futura ? -1 : 0"
                 :aria-label="h.futura ? `${franja(h.hora)}: aún no pasa` : `${franja(h.hora)}: ${formatMoney(h.total)} en ${h.ventas} ventas`">
              <div v-if="h.futura" class="barra clara" />
              <div v-else class="barra" :style="{ height: `${Math.max((h.total / maximo) * 100, h.total ? 3 : 0)}%` }" />
              <span class="etiqueta-hora">{{ hora12(h.hora) }}</span>
              <span v-if="!h.futura" class="globo" role="tooltip"><strong>{{ formatMoney(h.total) }}</strong>{{ franja(h.hora) }} · {{ h.ventas }} {{ h.ventas === 1 ? 'venta' : 'ventas' }}</span>
            </div>
          </div>
          <p class="muted pequeno">
            <template v-if="datos.ventas_por_hora.pico">Pico de {{ franja(datos.ventas_por_hora.pico.hora) }} </template>
            Las barras claras son horas que aún no pasan.
          </p>
          <table class="sr">
            <caption>Ventas por hora de hoy</caption>
            <tr><th>Hora</th><th>Ventas</th><th>Total</th></tr>
            <tr v-for="h in horas.filter((x) => !x.futura)" :key="h.hora"><td>{{ franja(h.hora) }}</td><td>{{ h.ventas }}</td><td>{{ formatMoney(h.total) }}</td></tr>
          </table>
        </section>

        <section class="tarjeta proximos" aria-labelledby="t-prox">
          <h2 id="t-prox">Próximos 7 días</h2>
          <ul v-if="datos.proximos.length" class="eventos">
            <li v-for="(e, i) in datos.proximos" :key="i">
              <span class="fecha"><small>{{ diaSemana(e.fecha).dia }}</small><strong>{{ diaSemana(e.fecha).numero }}</strong></span>
              <span class="badge" :class="INSIGNIAS[e.insignia][1]">{{ INSIGNIAS[e.insignia][0] }}</span>
              <RouterLink v-if="router.hasRoute(e.ruta)" class="evento" :to="{ name: e.ruta, query: e.consulta }">{{ e.titulo }}<small class="muted"> · {{ e.detalle }}</small></RouterLink>
              <span v-else class="evento">{{ e.titulo }}</span>
              <strong v-if="e.valor != null" class="valor">{{ formatMoney(e.valor) }}</strong>
            </li>
          </ul>
          <p v-else class="vacio">Nada vence en los próximos 7 días.</p>
        </section>

        <section class="tarjeta farmacia" aria-labelledby="t-farm">
          <h2 id="t-farm">Farmacia y cumplimiento</h2>
          <template v-if="datos.farmacia.temperatura">
            <h3 class="subtitulo">Temperatura y humedad · hoy</h3>
            <ul class="filas">
              <li>
                <span>Tomas registradas</span>
                <RouterLink :to="{ name: 'temperatura' }" :class="datos.farmacia.temperatura.pendientes.length ? 'ambar-texto fuerte' : 'fuerte'">
                  {{ datos.farmacia.temperatura.hechas }} de {{ datos.farmacia.temperatura.del_dia }}</RouterLink>
              </li>
              <li v-if="datos.farmacia.temperatura.pendientes.length">
                <span>Pendientes</span>
                <strong class="ambar-texto">{{ datos.farmacia.temperatura.pendientes.map((p) => `${p.area} ${p.nombre.toLowerCase()}`).join(', ') }}</strong>
              </li>
              <li v-if="datos.farmacia.temperatura.nevera?.texto">
                <span>{{ datos.farmacia.temperatura.nevera.area }} (última toma)</span>
                <strong :class="datos.farmacia.temperatura.nevera.fuera ? 'rojo-texto' : 'verde-texto'">{{ datos.farmacia.temperatura.nevera.texto }}</strong>
              </li>
              <li v-if="datos.farmacia.temperatura.fuera_hoy.length">
                <span>Fuera de rango hoy</span><strong class="rojo-texto">{{ datos.farmacia.temperatura.fuera_hoy.length }}</strong>
              </li>
            </ul>
          </template>
          <ul class="filas">
            <li><span>Controlados dispensados hoy</span><strong>{{ datos.farmacia.controlados_hoy.ventas }} · {{ datos.farmacia.controlados_hoy.unidades }} unid.</strong></li>
            <li><span>Ventas con fórmula hoy</span><strong>{{ datos.farmacia.formula_hoy.ventas }}</strong></li>
            <li v-if="datos.farmacia.sismed">
              <span>Reporte SISMED · {{ datos.farmacia.sismed.periodo }}</span>
              <RouterLink :to="{ name: 'sismed' }" :class="datos.farmacia.sismed.generado_en ? 'verde-texto' : 'ambar-texto'">
                {{ datos.farmacia.sismed.generado_en ? 'Generado' : 'Pendiente' }}</RouterLink>
            </li>
            <li>
              <span>Productos sin registro INVIMA cargado</span>
              <RouterLink v-if="datos.farmacia.sin_invima" class="ambar-texto fuerte" :to="{ name: 'productos', query: { filtro: 'sin_invima' } }">
                {{ datos.farmacia.sin_invima }} {{ datos.farmacia.sin_invima === 1 ? 'producto' : 'productos' }}</RouterLink>
              <strong v-else class="verde-texto">Al día</strong>
            </li>
            <li v-if="datos.farmacia.invima_vencido"><span>Registros INVIMA vencidos</span><strong class="rojo-texto">{{ datos.farmacia.invima_vencido }}</strong></li>
          </ul>
        </section>
      </div>
    </template>

    <SugerenciaDialog v-if="sugerencia" :sede-id="sedeId" @cerrar="sugerencia = false" />
  </div>
</template>

<style scoped>
.bloque {
  margin-bottom: 16px;
}

.terminal {
  align-self: center;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
}

.rejilla {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.cabeza {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.subtitulo {
  margin: 14px 0 4px;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.pequeno {
  font-size: 12px;
}

.enlace {
  padding: 0;
  border: 0;
  background: none;
  color: var(--marca);
  font-size: 14px;
  font-weight: 600;
  text-decoration: underline;
  cursor: pointer;
  white-space: nowrap;
}

.fuerte {
  font-weight: 600;
}

.vacio {
  margin: 8px 0;
  color: var(--texto-apagado);
  font-size: 14px;
}

/* Alertas */
.alertas {
  margin: 0;
  padding: 0;
  list-style: none;
}

.alertas li {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 0;
  border-top: 1px solid var(--divisor);
}

.alertas li.nueva strong::after {
  content: ' · nueva';
  color: var(--marca);
  font-size: 12px;
  font-weight: 600;
}

.alertas .texto {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  font-size: 14px;
}

.acciones-alerta {
  display: flex;
  align-items: center;
  gap: 10px;
}

.cerrar {
  width: 28px;
  height: 28px;
  border: 1px solid var(--borde);
  border-radius: 50%;
  background: var(--superficie);
  color: var(--texto-apagado);
  cursor: pointer;
}

.cerrar:hover {
  border-color: var(--marca);
  color: var(--marca);
}

.punto {
  display: inline-block;
  flex: none;
  width: 9px;
  height: 9px;
  margin-top: 6px;
  border-radius: 50%;
  background: var(--neutro);
}

.punto.rojo {
  background: var(--rojo-texto);
}

.punto.ambar {
  background: #C26A00;
}

.punto.verde {
  background: var(--marca);
}

/* Vencimientos */
.semaforo {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 8px;
}

.mosaico {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border-radius: 10px;
  font-size: 12px;
}

.mosaico strong {
  font: 700 22px var(--fuente-titulo);
}

.mosaico.rojo {
  background: var(--rojo-fondo);
  color: var(--rojo);
}

.mosaico.ambar {
  background: var(--ambar-fondo);
  color: var(--ambar);
}

.mosaico.verde {
  background: var(--verde-fondo);
  color: var(--verde);
}

.titulo-mosaico {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
}

.titulo-mosaico .punto {
  margin-top: 0;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.der {
  text-align: right;
}

/* Filas simples */
.filas {
  margin: 0;
  padding: 0;
  list-style: none;
}

.filas li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.rojo-texto {
  color: var(--rojo-texto);
  font-weight: 600;
}

.ambar-texto {
  color: var(--ambar);
  font-weight: 600;
}

.verde-texto {
  color: var(--verde);
}

/* Ventas por hora: una serie, barras delgadas con 2 px de separación y extremo redondeado de 4 px */
.grafico {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 170px;
  margin: 14px 0 6px;
  padding-bottom: 20px;
  border-bottom: 1px solid var(--borde);
}

.columna {
  position: relative;
  display: flex;
  flex: 1;
  align-items: flex-end;
  justify-content: center;
  height: 100%;
  outline: none;
}

.barra {
  width: 100%;
  max-width: 26px;
  border-radius: 4px 4px 0 0;
  background: var(--marca);
}

.barra.clara {
  height: 8%;
  background: var(--verde-fondo);
}

.columna:hover .barra:not(.clara),
.columna:focus-visible .barra:not(.clara) {
  background: var(--verde);
}

.etiqueta-hora {
  position: absolute;
  bottom: -20px;
  color: var(--texto-apagado);
  font-size: 11px;
}

.globo {
  position: absolute;
  bottom: calc(100% + 4px);
  z-index: 2;
  display: none;
  padding: 6px 8px;
  border: 1px solid var(--borde);
  border-radius: 8px;
  background: var(--superficie);
  box-shadow: 0 4px 14px rgb(0 0 0 / 0.08);
  color: var(--texto-secundario);
  font-size: 12px;
  white-space: nowrap;
}

.globo strong {
  display: block;
  color: var(--texto);
}

.columna:hover .globo,
.columna:focus-visible .globo {
  display: block;
}

/* Próximos */
.eventos {
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}

.eventos li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.fecha {
  display: flex;
  flex: none;
  flex-direction: column;
  align-items: center;
  width: 36px;
}

.fecha small {
  color: var(--texto-apagado);
  font-size: 11px;
}

.fecha strong {
  font: 700 18px var(--fuente-titulo);
}

.evento {
  flex: 1;
  color: var(--texto);
}

.valor {
  white-space: nowrap;
}

.pronto {
  margin: 0 0 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--superficie-suave);
  color: var(--texto-apagado);
  font-size: 13px;
}

/* Primeros pasos */
.pasos {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.pasos li {
  display: flex;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--divisor);
}

.pasos p {
  margin: 2px 0 0;
  font-size: 13px;
}

.numero {
  display: grid;
  flex: none;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--verde-fondo);
  color: var(--verde);
  font: 700 13px var(--fuente-titulo);
}

.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

/* Celular (F3-01 tarea 7.7): una columna; primero los indicadores y lo que pide atención */
@media (max-width: 760px) {
  .rejilla {
    grid-template-columns: minmax(0, 1fr);
  }

  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .revisar { order: 1; }
  .vencimientos { order: 2; }
  .inventario { order: 3; }
  .proximos { order: 4; }
  .farmacia { order: 5; }
  .horas { order: 6; }

  .ocultar-movil {
    display: none;
  }

  .semaforo {
    grid-template-columns: minmax(0, 1fr);
  }

  .alertas li {
    flex-wrap: wrap;
  }

  .acciones-alerta {
    width: 100%;
    justify-content: space-between;
    padding-left: 19px;
  }
}
</style>
