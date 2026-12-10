<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'
import { leerPrefijo } from '@/utils/busqueda'
import { totalVendible } from '@/utils/existencias'
import { GRUPOS, filtrarGrupo, iniciales, colorGrupo, principal, existenciaTexto, agotado as estaAgotado, lotesInsignia, insignias } from '@/utils/cajaVista'
import ListaVirtual from '@/components/caja/ListaVirtual.vue'

// Columna 1 de la caja (09-caja §9.3): cantidad, buscador con prefijos, categorías, vistas y aviso de agotado
// En tablet (09-caja §9.15): tocar un producto abre su detalle; mantener presionado elige la presentación; íconos grandes en 3 columnas
const props = defineProps({ tablet: { type: Boolean, default: false } })
const emit = defineEmits(['resultado', 'ver', 'mover-linea', 'cantidad-linea', 'presentacion-linea', 'resolver-codigo', 'detalle', 'camara'])
const caja = useCajaStore()

const buscador = ref(null)
const texto = ref('')
const cantidad = ref(1)
const grupo = ref(null)
const activo = ref(-1)
const menu = ref(null) // clic derecho: elegir presentación
const otrasSedes = ref([])

const llaveVista = computed(() => `cf_caja_vista_${caja.contexto?.usuario.id || ''}_${caja.contexto?.terminal.id || ''}`)
const vista = ref('lista')
onMounted(() => {
  try { vista.value = localStorage.getItem(llaveVista.value) || (props.tablet ? 'grandes' : 'lista') } catch { vista.value = props.tablet ? 'grandes' : 'lista' }
})
watch(vista, (v) => {
  try { localStorage.setItem(llaveVista.value, v) } catch { /* sin almacenamiento */ }
})

const items = computed(() => {
  const base = texto.value.trim().length >= 2 ? caja.buscar(texto.value) : caja.productos
  return filtrarGrupo(base, grupo.value)
})
watch(items, (lista) => {
  activo.value = texto.value.trim().length >= 2 && lista.length ? 0 : -1
})
watch(activo, (i) => {
  if (i >= 0 && items.value[i]) emit('ver', items.value[i])
})

const ancho = ref(700)
const columnas = computed(() => (vista.value === 'pequenos' ? (ancho.value > 900 ? 6 : 3) : vista.value === 'grandes' ? (props.tablet ? 3 : 2) : 1))
const camaraDisponible = typeof window !== 'undefined' && 'BarcodeDetector' in window && !!navigator.mediaDevices

function tocar(indice, p) {
  activo.value = indice
  if (props.tablet) {
    emit('ver', p)
    emit('detalle', p)
  } else {
    agregarProducto(p)
  }
}
const alto = computed(() => (vista.value === 'pequenos' ? 160 : vista.value === 'grandes' ? 250 : 49))
const contenedor = ref(null)
onMounted(() => {
  new ResizeObserver(() => { ancho.value = contenedor.value?.clientWidth || ancho.value }).observe(contenedor.value)
})

function enfocar() {
  buscador.value?.focus()
}

function prefijoConCantidad() {
  const prefijo = leerPrefijo(texto.value)
  if (!prefijo.cantidad && Number(cantidad.value) > 1) prefijo.cantidad = Number(cantidad.value)
  return prefijo
}

function reiniciar() {
  texto.value = ''
  cantidad.value = 1
  menu.value = null
  enfocar()
}

function agregarProducto(producto, presentacion = null) {
  const r = caja.agregarConPrefijo(producto, presentacion, prefijoConCantidad())
  emit('resultado', r)
  if (r.ok && !r.consultado) emit('ver', producto)
  reiniciar()
  return r
}

// Equivalente elegido en el aviso de agotado: el pedido original queda como venta perdida "equivalente" (F2-01 §2.4)
function llevarEquivalente(e) {
  const pedido = caja.agotado
  const r = agregarProducto(e)
  if (r.ok && pedido) caja.ventaPerdida({ producto: pedido.producto, presentacion: pedido.presentacion, cantidad: pedido.cantidad, resultado: 'equivalente', equivalente: e })
}

async function noSeLlevoNada() {
  const pedido = caja.agotado
  caja.agotado = null
  if (pedido && await caja.ventaPerdida({ producto: pedido.producto, presentacion: pedido.presentacion, cantidad: pedido.cantidad, resultado: 'nada' })) {
    emit('resultado', { ok: true, aviso: `Se registró la venta perdida de ${pedido.producto.nombre}.` })
  }
  enfocar()
}

function venderLoQueHay() {
  emit('resultado', caja.venderLoQueHay())
  enfocar()
}

// El lector llama aquí (desde CajaView) con el código completo
function escaneado(codigo, { desdeBuscador } = {}) {
  const r = caja.escanear(codigo, desdeBuscador ? texto.value : '', Number(cantidad.value) || 1)
  emit('resultado', r)
  if (r.ok && !r.consultado) {
    const linea = caja.detalle[caja.seleccion]
    if (linea) emit('ver', linea.producto)
  }
  if (desdeBuscador || r.ok) {
    texto.value = ''
    cantidad.value = 1
  }
}

function onEnter() {
  const valor = texto.value.trim()
  if (!valor) return
  const { resto } = leerPrefijo(valor)
  // Código escrito a mano (o lector lento): igual que escanear
  if (caja.indice.porCodigo.has(resto)) {
    escaneado(resto, { desdeBuscador: true })
    return
  }
  const producto = items.value[activo.value]
  if (producto) agregarProducto(producto)
}

let pendientePresentacion = null
function onInput() {
  // Teclas 1, 2, 3 con el buscador vacío: presentación de la línea seleccionada sin soltar el lector (09-caja §9.8)
  clearTimeout(pendientePresentacion)
  if (/^[123]$/.test(texto.value)) {
    const valor = texto.value
    pendientePresentacion = setTimeout(() => {
      if (texto.value === valor) {
        texto.value = ''
        emit('presentacion-linea', Number(valor) - 1)
      }
    }, 120)
  }
}

function onKeydown(e) {
  const vacio = !texto.value
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const paso = e.key === 'ArrowDown' ? 1 : -1
    if (!vacio && items.value.length) activo.value = Math.max(0, Math.min(items.value.length - 1, activo.value + paso))
    else emit('mover-linea', paso)
  } else if ((e.key === '+' || e.key === '-') && vacio) {
    e.preventDefault()
    emit('cantidad-linea', e.key === '+' ? 1 : -1)
  } else if (e.key === 'Escape' && !vacio) {
    e.preventDefault()
    e.stopPropagation()
    texto.value = ''
  }
}

function abrirMenu(e, producto) {
  e.preventDefault()
  emit('ver', producto)
  menu.value = { producto, x: e.clientX, y: e.clientY }
}

// Toque largo en pantallas táctiles: igual que el clic derecho
let toque = null
function inicioToque(e, producto) {
  const t = e.touches[0]
  toque = setTimeout(() => abrirMenu({ preventDefault() {}, clientX: t.clientX, clientY: t.clientY }, producto), 550)
}
function finToque() {
  clearTimeout(toque)
}

// ---------- Aviso de agotado con equivalentes (09-caja §9.3) ----------

const equivalentes = computed(() => {
  const p = caja.agotado?.producto
  if (!p?.firma) return []
  return caja.productos.filter((x) => x.id !== p.id && x.firma === p.firma && totalVendible(x) > 0).slice(0, 4)
})

watch(() => caja.agotado?.producto?.id, async (id) => {
  otrasSedes.value = []
  if (!id) return
  try {
    const r = await postData('/inventario/existencias', { producto_id: id })
    otrasSedes.value = (r.vendible_por_sede || []).filter((s) => s.sede !== caja.contexto?.sede?.nombre && s.unidades > 0)
  } catch {
    // Sin conexión o sin permiso: el aviso sigue con los equivalentes de la sede
  }
})

defineExpose({ enfocar, escaneado, buscador, texto })
</script>

<template>
  <section ref="contenedor" class="catalogo" :class="{ tablet }" aria-label="Catálogo">
    <div class="busqueda">
      <div class="campo-cantidad">
        <label for="caja-cantidad">Cantidad</label>
        <input id="caja-cantidad" v-model.number="cantidad" class="input cantidad" type="number" min="1" max="999" inputmode="numeric"
               @keydown.enter.prevent="enfocar" @focus="$event.target.select()">
      </div>
      <div class="campo-buscar">
        <label for="caja-buscar">Buscar · prefijos 5u, 2b, 1c</label>
        <input id="caja-buscar" ref="buscador" v-model="texto" class="input buscar" type="search" autocomplete="off" spellcheck="false"
               placeholder="Escanea o escribe nombre, principio activo o código" aria-describedby="caja-ayuda-prefijos"
               @keydown.enter.prevent="onEnter" @keydown="onKeydown" @input="onInput">
        <span id="caja-ayuda-prefijos" class="visually-hidden">Prefijos: 5u cinco unidades, 2b dos blísteres, 1c una caja, 6 asterisco multiplica la presentación escaneada.</span>
      </div>
    </div>

    <div class="chips" role="group" aria-label="Categorías">
      <button v-for="g in GRUPOS" :key="g.id" type="button" class="chip" :class="{ activo: grupo === g.id }" :aria-pressed="grupo === g.id"
              @click="grupo = grupo === g.id ? null : g.id; enfocar()">{{ g.nombre }}</button>
    </div>

    <button v-if="tablet && camaraDisponible" type="button" class="btn btn-secundario camara" @click="emit('camara')">Cámara</button>
    <div class="vistas" role="group" aria-label="Vista del catálogo">
      <button v-for="v in [['lista', 'Lista'], ['pequenos', 'Íconos pequeños'], ['grandes', 'Íconos grandes']]" :key="v[0]" type="button"
              :class="{ activo: vista === v[0] }" :aria-pressed="vista === v[0]" @click="vista = v[0]; enfocar()">{{ v[1] }}</button>
    </div>

    <div class="panel" :class="vista">
      <div v-if="vista === 'lista'" class="cabecera" aria-hidden="true">
        <span>Producto</span><span>Lotes</span><span>Existencia</span><span class="der">Precio</span>
      </div>
      <p v-if="!items.length" class="vacio muted">
        {{ caja.cargando ? 'Cargando el catálogo…' : texto.trim().length >= 2 ? `Nada coincide con «${texto.trim()}».` : 'No hay productos en esta categoría.' }}
      </p>
      <ListaVirtual v-else :items="items" :alto="alto" :columnas="columnas" :activo="activo" :separacion="vista === 'lista' ? 0 : 10"
                    etiqueta="Productos del catálogo">
        <template #default="{ item: p, indice }">
          <div v-if="vista === 'lista'" class="fila-producto" role="option" :aria-selected="indice === activo"
               :class="{ activa: indice === activo, agotada: estaAgotado(p) }" :data-producto="p.nombre"
               @click="tocar(indice, p)" @contextmenu="abrirMenu($event, p)"
               @touchstart.passive="inicioToque($event, p)" @touchend="finToque" @touchmove="finToque">
            <div class="prod">
              <span class="mini" :style="colorGrupo(p)">
                <img v-if="p.miniatura" :src="p.miniatura" alt="" loading="lazy">
                <template v-else>{{ iniciales(p.nombre) }}</template>
              </span>
              <span class="nombres">
                <strong>{{ p.nombre }}</strong>
                <small>{{ principal(p)?.nombre }}<template v-if="p.laboratorio"> · {{ p.laboratorio }}</template></small>
                <span v-if="insignias(p).length" class="mini-badges">
                  <span v-for="b in insignias(p)" :key="b.texto" class="badge xs" :class="b.clase">{{ b.texto }}</span>
                </span>
              </span>
            </div>
            <span><span class="badge xs" :class="lotesInsignia(p).clase">{{ lotesInsignia(p).texto }}</span></span>
            <span class="exist">{{ existenciaTexto(p) }}</span>
            <span class="der precio">
              <template v-if="estaAgotado(p)">Agotado</template>
              <template v-else>{{ formatMoney(caja.precioDe(principal(p))) }}</template>
            </span>
          </div>
          <div v-else class="tarjeta-producto" role="option" :aria-selected="indice === activo"
               :class="{ activa: indice === activo, agotada: estaAgotado(p) }" :data-producto="p.nombre"
               @click="tocar(indice, p)" @contextmenu="abrirMenu($event, p)"
               @touchstart.passive="inicioToque($event, p)" @touchend="finToque" @touchmove="finToque">
            <span class="mini grande" :style="colorGrupo(p)">
              <img v-if="p.miniatura" :src="p.miniatura" alt="" loading="lazy">
              <template v-else>{{ iniciales(p.nombre) }}</template>
              <span v-if="p.existencias.length" class="lotes-num" :class="lotesInsignia(p).clase" :title="lotesInsignia(p).texto">
                {{ new Set(p.existencias.map((e) => e.lote_id)).size }}
              </span>
            </span>
            <strong class="t-nombre">{{ p.nombre }}</strong>
            <small v-if="vista === 'grandes'" class="muted">{{ principal(p)?.nombre }}<template v-if="p.laboratorio"> · {{ p.laboratorio }}</template></small>
            <span v-if="insignias(p).length" class="mini-badges">
              <span v-for="b in insignias(p)" :key="b.texto" class="badge xs" :class="b.clase">{{ b.texto }}</span>
            </span>
            <span v-if="estaAgotado(p)" class="t-agotado">Agotado · ver equivalentes</span>
            <span v-else class="t-pie"><strong>{{ formatMoney(caja.precioDe(principal(p))) }}</strong><small>{{ existenciaTexto(p) }}</small></span>
          </div>
        </template>
      </ListaVirtual>
    </div>

    <p v-if="tablet" class="ayuda-tablet muted">Toca un producto para ver su detalle · mantén presionado para elegir caja, blíster o unidad</p>

    <div v-if="caja.agotado" class="aviso agotado" role="alert">
      <div class="agotado-texto">
        <p><strong>{{ caja.agotado.producto.nombre }} · {{ principal(caja.agotado.producto)?.nombre }}<template v-if="caja.agotado.producto.laboratorio"> ({{ caja.agotado.producto.laboratorio }})</template> agotado.</strong>
          {{ equivalentes.length ? 'Equivalentes con existencia:' : 'No hay equivalentes con existencia en la sede.' }}</p>
        <div class="equivalentes">
          <button v-for="e in equivalentes" :key="e.id" type="button" class="btn btn-secundario btn-sm" @click="llevarEquivalente(e)">
            {{ e.laboratorio || e.nombre }} {{ principal(e)?.nombre }} · <strong>{{ formatMoney(caja.precioDe(principal(e))) }}</strong>
          </button>
          <span v-for="s in otrasSedes" :key="s.sede" class="otra-sede">{{ s.sede }}: {{ s.cantidad }}</span>
          <button type="button" class="btn btn-secundario btn-sm" @click="noSeLlevoNada">No se llevó nada</button>
        </div>
      </div>
      <button class="cerrar-aviso" type="button" aria-label="Cerrar aviso de agotado" @click="caja.agotado = null; enfocar()">×</button>
    </div>

    <div v-if="caja.parcial" class="aviso agotado" role="alert">
      <div class="agotado-texto">
        <p><strong>No alcanza: quedan {{ caja.parcial.texto }}.</strong> Puede vender lo que hay; el faltante queda como venta perdida.</p>
        <div class="equivalentes">
          <button type="button" class="btn btn-sm" @click="venderLoQueHay">Vender lo que hay</button>
          <button type="button" class="btn btn-secundario btn-sm" @click="caja.parcial = null; enfocar()">Cancelar</button>
        </div>
      </div>
    </div>

    <div v-if="caja.noEncontrado && !caja.agotado" class="aviso agotado" role="alert">
      <div class="agotado-texto">
        <p><strong>Código {{ caja.noEncontrado }} sin producto.</strong> Puede resolverlo ahora o después; la venta sigue.</p>
        <div class="equivalentes">
          <button type="button" class="btn btn-secundario btn-sm" @click="emit('resolver-codigo', caja.noEncontrado)">Resolver código</button>
        </div>
      </div>
      <button class="cerrar-aviso" type="button" aria-label="Cerrar aviso de código no encontrado" @click="caja.noEncontrado = null; enfocar()">×</button>
    </div>

    <div v-if="menu" class="menu-presentaciones" role="menu" :style="{ left: `${menu.x}px`, top: `${menu.y}px` }" @keydown.escape="menu = null; enfocar()">
      <p class="etiqueta-seccion">{{ menu.producto.nombre }}</p>
      <button v-for="pr in menu.producto.presentaciones" :key="pr.id" type="button" role="menuitem" @click="agregarProducto(menu.producto, pr)">
        <span>{{ pr.nombre }}</span><strong>{{ formatMoney(caja.precioDe(pr)) }}</strong>
      </button>
      <button type="button" role="menuitem" class="cancelar" @click="menu = null; enfocar()">Cancelar</button>
    </div>
    <div v-if="menu" class="velo-menu" @click="menu = null; enfocar()" @contextmenu.prevent="menu = null" />
  </section>
</template>

<style scoped>
.catalogo {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
  min-width: 0;
  position: relative;
}

.busqueda {
  display: grid;
  grid-template-columns: 84px 1fr;
  gap: 8px;
}

.busqueda label {
  display: block;
  margin-bottom: 4px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.cantidad {
  width: 84px;
  min-height: 46px;
  font-size: 18px;
}

.buscar {
  width: 100%;
  min-height: 46px;
  border: 2px solid var(--marca);
  font-size: 16px;
}

.chips {
  flex-wrap: nowrap;
  overflow-x: auto;
  scrollbar-width: none;
}

.chip {
  white-space: nowrap;
  min-height: 34px;
  font-size: 13px;
}

.vistas {
  display: inline-flex;
  align-self: flex-start;
  padding: 3px;
  border: 1px solid var(--borde);
  border-radius: 10px;
  background: var(--superficie);
}

.vistas button {
  padding: 7px 14px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--texto);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.vistas button.activo {
  background: var(--marca);
  color: #fff;
  font-weight: 600;
}

.panel {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  border: 1px solid var(--borde);
  border-radius: var(--radio-tarjeta);
  background: var(--superficie);
  overflow: hidden;
}

.panel.pequenos,
.panel.grandes {
  padding: 10px 10px 0;
  background: var(--superficie-suave);
}

.cabecera,
.fila-producto {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 78px 110px 92px;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
}

.cabecera {
  min-height: 36px;
  border-bottom: 1px solid var(--divisor);
  background: var(--superficie-suave);
  color: var(--texto-apagado);
  font-size: 13px;
}

.der {
  text-align: right;
}

.fila-producto {
  height: 100%;
  border-bottom: 1px solid var(--divisor);
  cursor: pointer;
}

.fila-producto:hover {
  background: var(--superficie-suave);
}

.fila-producto.agotada {
  background: #FFFBF5;
}

.fila-producto.activa {
  background: var(--seleccion);
  box-shadow: inset 3px 0 0 var(--marca);
}

.prod {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.mini {
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  font: 700 12px var(--fuente-titulo);
  overflow: hidden;
  position: relative;
}

.mini img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.nombres {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.2;
}

.nombres strong,
.nombres small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nombres strong {
  font-weight: 600;
}

.nombres small {
  color: var(--texto-apagado);
  font-size: 12px;
}

.mini-badges {
  display: flex;
  gap: 4px;
  margin-top: 2px;
}

.badge.xs {
  padding: 0 6px;
  font-size: 10px;
}

.exist {
  font-size: 13px;
}

.precio {
  font-weight: 700;
}

.vacio {
  padding: 24px;
  text-align: center;
}

.tarjeta-producto {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding: 10px;
  border: 1px solid var(--borde);
  border-radius: 12px;
  background: var(--superficie);
  cursor: pointer;
  overflow: hidden;
}

.tarjeta-producto.activa {
  border-color: var(--marca);
  box-shadow: 0 0 0 2px rgba(14, 124, 102, 0.2);
}

.tarjeta-producto.agotada {
  border-color: var(--aviso-borde);
  opacity: 0.75;
}

.mini.grande {
  width: 60px;
  height: 60px;
  font-size: 18px;
  overflow: visible;
}

.grandes .mini.grande {
  width: 100%;
  height: 112px;
  font-size: 30px;
}

.lotes-num {
  position: absolute;
  top: -6px;
  right: -6px;
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border: 2px solid #fff;
  border-radius: 50%;
  background: var(--neutro-fondo);
  font: 700 11px var(--fuente);
}

.lotes-num.verde { background: var(--verde-fondo); color: var(--verde); }
.lotes-num.ambar { background: var(--ambar-fondo); color: var(--ambar); }
.lotes-num.rojo { background: var(--rojo-fondo); color: var(--rojo); }

.t-nombre {
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.t-pie {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 4px;
  margin-top: auto;
}

.t-pie small {
  color: var(--texto-apagado);
  font-size: 11px;
  white-space: nowrap;
}

.t-agotado {
  margin-top: auto;
  color: var(--aviso-boton);
  font-size: 12px;
  font-weight: 600;
}

.agotado {
  align-items: flex-start;
  padding: 12px 14px;
}

.agotado-texto {
  flex: 1;
}

.agotado-texto p {
  margin: 0 0 8px;
}

.equivalentes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.otra-sede {
  color: var(--aviso-boton);
  font-size: 13px;
}

.cerrar-aviso {
  border: 0;
  background: none;
  color: var(--aviso-texto);
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
}

.ayuda-tablet {
  margin: 0;
  font-size: 13px;
  text-align: center;
}

.camara {
  min-height: 44px;
}

.catalogo.tablet .buscar {
  min-height: 52px;
  font-size: 17px;
}

.catalogo.tablet .chip {
  min-height: 44px;
  padding: 0 16px;
}

.velo-menu {
  position: fixed;
  inset: 0;
  z-index: 20;
}

.menu-presentaciones {
  position: fixed;
  z-index: 21;
  display: flex;
  flex-direction: column;
  min-width: 220px;
  padding: 8px;
  border: 1px solid var(--borde);
  border-radius: 12px;
  background: var(--superficie);
  box-shadow: 0 12px 30px rgba(15, 42, 36, 0.2);
}

.menu-presentaciones .etiqueta-seccion {
  padding: 4px 8px 6px;
}

.menu-presentaciones button {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 10px;
  border: 0;
  border-radius: 8px;
  background: none;
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.menu-presentaciones button:hover,
.menu-presentaciones button:focus-visible {
  background: var(--seleccion);
}

.menu-presentaciones .cancelar {
  color: var(--texto-apagado);
}
</style>
