<script setup>
import { computed, watch, nextTick, ref } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { formatMoney } from '@/utils/format'
import { mesAnio } from '@/utils/existencias'
import { documentoVisible, NOMBRES_CAMPO } from '@/utils/clientes'

// Columna 3 de la caja (09-caja §9.5): cabecera, líneas con presentación y lote, pie con total, tope POS y cobrar
// En tablet (09-caja §9.15): controles de 48 px, deslizar a la izquierda para quitar y teclado numérico para la cantidad
const props = defineProps({ tablet: { type: Boolean, default: false } })
const emit = defineEmits(['resultado', 'ver', 'cobrar', 'espera', 'abrir-turno', 'enfocar', 'cliente', 'descuento', 'descuento-total', 'formula', 'teclado'])
const deslizada = ref(null)
let inicioToque = null

function toqueInicio(e, l) {
  inicioToque = { x: e.touches[0].clientX, y: e.touches[0].clientY, key: l.key }
}

function toqueMovimiento(e) {
  if (!inicioToque) return
  const dx = e.touches[0].clientX - inicioToque.x
  const dy = Math.abs(e.touches[0].clientY - inicioToque.y)
  if (dx < -60 && dy < 40) {
    deslizada.value = inicioToque.key
    inicioToque = null
  } else if (dx > 40 && deslizada.value === inicioToque.key) {
    deslizada.value = null
    inicioToque = null
  }
}

function quitarDeslizada(i) {
  deslizada.value = null
  quitar(i)
}
const caja = useCajaStore()
const lista = ref(null)

// Lector de pantalla: cada cambio de la venta se anuncia sin mover el foco del lector de códigos (WCAG 4.1.3)
const anuncio = computed(() => {
  const n = caja.lineas.length
  if (!n) return ''
  const ultima = caja.detalle.at(-1)?.producto?.nombre
  return `${ultima ? `${ultima}. ` : ''}${n} ${n === 1 ? 'línea' : 'líneas'} en la venta, total ${formatMoney(caja.totales.total)}`
})

const estado = computed(() => {
  const c = caja.contexto
  if (!c) return null
  if (!c.terminal.autorizada) return { texto: 'Este equipo no está autorizado como caja. Pida al administrador que lo empareje en Configuración → Terminales.' }
  if (!c.caja) return { texto: 'Esta terminal no tiene una caja asignada. Asígnela en Configuración → Terminales.' }
  if (c.turno && !c.turno.en_esta_caja) return { texto: 'Su turno está abierto en otra caja: ciérrelo allá o cobre desde esa caja.' }
  if (c.caja.ocupada_por) return { texto: `${c.caja.nombre} tiene abierto el turno de ${c.caja.ocupada_por}.` }
  if (!c.turno) return { texto: 'Abra el turno para empezar a vender.', abrir: true }
  return null
})

const tope = computed(() => {
  const d = caja.documento
  if (!d || d.modo !== 'pos_electronico') return null
  const total = caja.totales.total
  const pct = Math.min(100, Math.round((total * 100) / d.tope))
  return {
    pct, pasado: total > d.tope,
    texto: total > d.tope
      ? `Superó el tope del tiquete POS: 5 UVT (${formatMoney(d.tope)}). Sale factura electrónica.`
      : `Tope tiquete POS: 5 UVT (${formatMoney(d.tope)}). Faltan ${formatMoney(d.tope - total)}; al superarlo se emite factura electrónica.`,
  }
})

// Con fórmula o controlado pendiente, Cobrar (F8) abre primero la ventana de la fórmula (F2-01 §4.1); el cobro no se abre sin ella
const puedeCobrar = computed(() => caja.puedeVender && caja.detalle.length > 0 && !caja.detalle.some((l) => l.error || l.faltan > 0) && !caja.errorDescuentoTotal)
// Descuento propio de cada línea (sin su parte del descuento al total)
const descuentoLineas = computed(() => caja.totales.descuentos - caja.totales.descuento_total - caja.totales.promociones)

function seleccionar(i) {
  caja.seleccion = i
  emit('ver', caja.detalle[i].producto)
  emit('enfocar')
}

function cantidad(i, delta) {
  const l = caja.lineas[i]
  emit('resultado', caja.cambiarCantidad(i, l.cantidad + delta), { silencioOk: true })
  emit('enfocar')
}

function presentacion(i, id) {
  emit('resultado', caja.cambiarPresentacion(i, id), { silencioOk: true })
  emit('enfocar')
}

function quitar(i) {
  caja.quitar(i)
  emit('enfocar')
}

function detalleLote(l) {
  if (!l.asignaciones?.length) return null
  if (l.asignaciones.length === 1) {
    const a = l.asignaciones[0]
    return { lote: a.lote === 'SIN-LOTE' ? null : a.lote, ubicacion: a.ubicacion, vence: a.vence_en ? mesAnio(a.vence_en) : null, estado: a.estado }
  }
  return {
    lote: l.asignaciones.map((a) => `${a.lote} (${a.tomar} u)`).join(' + '),
    ubicacion: [...new Set(l.asignaciones.map((a) => a.ubicacion))].join(' y '),
    vence: mesAnio(l.asignaciones[0].vence_en), estado: l.asignaciones[0].estado,
  }
}

// La línea seleccionada siempre a la vista
watch(() => caja.seleccion, async (i) => {
  await nextTick()
  lista.value?.querySelectorAll('.linea')[i]?.scrollIntoView({ block: 'nearest' })
})
</script>

<template>
  <section class="venta" :class="{ tablet }" aria-label="Venta actual">
    <p class="visually-hidden" aria-live="polite" aria-atomic="true">{{ anuncio }}</p>
    <div class="cabecera">
      <button type="button" class="cliente" :class="{ falta: caja.faltanCliente.length }" data-prueba="cliente" @click="emit('cliente')">
        <small>Cliente<template v-if="!tablet"> (F4)</template></small>
        <strong>{{ caja.cliente?.nombre || 'Consumidor final' }}</strong>
        <small v-if="caja.cliente">{{ documentoVisible(caja.cliente) }}</small>
        <small v-if="caja.faltanCliente.length" class="falta-texto">Faltan {{ caja.faltanCliente.map((c) => NOMBRES_CAMPO[c]).join(', ') }}</small>
      </button>
      <div>
        <small>Documento</small>
        <strong class="documento" data-prueba="documento">{{ caja.documento?.nombre || '—' }}</strong>
      </div>
      <div class="campo">
        <label for="caja-vendedor">Vendedor / asesor</label>
        <select id="caja-vendedor" v-model="caja.vendedorId" class="input" @change="emit('enfocar')">
          <option v-for="v in caja.contexto?.vendedores || []" :key="v.id" :value="v.id">{{ v.nombre }}</option>
        </select>
      </div>
      <div class="campo">
        <label for="caja-lista">Lista de precios</label>
        <select id="caja-lista" v-model="caja.listaId" class="input" @change="emit('enfocar')">
          <option v-for="l in caja.contexto?.listas || []" :key="l.id" :value="l.id">{{ l.nombre }}</option>
        </select>
      </div>
    </div>

    <div v-if="estado" class="estado-turno" role="status">
      <span>{{ estado.texto }}</span>
      <button v-if="estado.abrir" type="button" class="btn btn-sm" @click="emit('abrir-turno')">Abrir turno</button>
    </div>

    <ol ref="lista" class="lineas" aria-label="Líneas de la venta">
      <li v-for="(l, i) in caja.detalle" :key="l.key" class="linea"
          :class="{ seleccionada: i === caja.seleccion, resaltada: caja.resaltada === l.key || caja.cambiadas.includes(l.key), con_error: l.error || l.faltan > 0 }"
          :aria-current="i === caja.seleccion ? 'true' : undefined" :data-deslizada="deslizada === l.key ? 'si' : undefined" @click="seleccionar(i)"
          @touchstart.passive="tablet && toqueInicio($event, l)" @touchmove.passive="tablet && toqueMovimiento($event)">
        <button v-if="tablet && deslizada === l.key" type="button" class="quitar-deslizado" @click.stop="quitarDeslizada(i)">Quitar</button>
        <div class="arriba">
          <strong class="nombre">{{ l.producto.nombre }}<template v-if="i !== caja.seleccion && l.presentacion.factor > 1"> · {{ l.presentacion.nombre }}</template></strong>
          <strong class="total">{{ formatMoney(l.total) }}</strong>
        </div>

        <div v-if="i === caja.seleccion && l.producto.presentaciones.length > 1" class="presentaciones" role="group" aria-label="Presentación">
          <button v-for="(pr, j) in l.producto.presentaciones" :key="pr.id" type="button" :class="{ activo: pr.id === l.presentacion_id }"
                  :aria-pressed="pr.id === l.presentacion_id" :title="`Tecla ${j + 1}`" @click.stop="presentacion(i, pr.id)">{{ pr.nombre }}</button>
        </div>

        <p v-if="i === caja.seleccion" class="det">
          {{ l.cantidad }} × {{ l.presentacion.nombre }} a {{ formatMoney(l.calculo?.precio_unitario) }}
          <template v-if="detalleLote(l)?.lote"> · Lote {{ detalleLote(l).lote }}</template>
          <template v-if="detalleLote(l)?.ubicacion"> · {{ detalleLote(l).ubicacion }}</template>
          <span v-if="detalleLote(l)?.vence" class="vence" :class="detalleLote(l).estado"> · <i aria-hidden="true" />vence {{ detalleLote(l).vence }}</span>
          <span v-if="l.elegido" class="badge xs neutro">lote elegido</span>
        </p>
        <p v-else-if="detalleLote(l)?.vence" class="det">
          <span v-if="i !== caja.seleccion && l.cantidad > 1">{{ l.cantidad }} × {{ formatMoney(l.calculo?.precio_unitario) }} · </span>
          <span class="vence" :class="detalleLote(l).estado"><i aria-hidden="true" />vence {{ detalleLote(l).vence }}</span>
        </p>
        <p v-if="i === caja.seleccion && l.quedanTexto" class="det">Quedan: {{ l.quedanTexto === 'Agotado' ? '0' : l.quedanTexto }}</p>
        <p v-if="l.calculo && l.promocion.descuento" class="det descuento promo-linea">
          {{ l.promocion.texto }} ({{ formatMoney(l.promocion.descuento) }} menos)
          <span v-if="l.promocion.aplicadas.length > 1" class="muted"> · +{{ l.promocion.aplicadas.length - 1 }} acumulable{{ l.promocion.aplicadas.length > 2 ? 's' : '' }}</span>
        </p>
        <p v-if="l.calculo && l.promocion.aviso_cronico" class="nota aviso-cronico">{{ l.promocion.aviso_cronico }}</p>
        <p v-if="l.calculo?.descuento" class="det descuento">
          <template v-if="l.calculo.descuento > l.descuentoTotal + l.promocion.descuento">
            Descuento {{ l.descuento?.tipo === 'porcentaje' ? `${l.descuento.valor} %` : '' }} −{{ formatMoney(l.calculo.descuento - l.descuentoTotal - l.promocion.descuento) }}
          </template>
          <template v-if="l.descuentoTotal"> Al total −{{ formatMoney(l.descuentoTotal) }}</template>
          <span class="tachado">{{ formatMoney(l.calculo.bruto) }}</span>
        </p>

        <p v-if="l.error" class="nota error">{{ l.error }}</p>
        <p v-else-if="l.faltan > 0" class="nota error">No alcanza la existencia para esta cantidad.</p>
        <div class="notas">
          <button v-if="l.producto.tipo_venta === 'formula'" type="button" class="badge xs etiqueta-rx" :class="caja.formulaDe(l.key) ? 'verde' : 'azul'"
                  @click.stop="emit('formula', l.key)">{{ caja.formulaDe(l.key) ? 'Rx · fórmula registrada' : 'Rx · fórmula pendiente' }}</button>
          <button v-if="l.producto.tipo_venta === 'controlado'" type="button" class="badge xs etiqueta-rx" :class="caja.formulaDe(l.key) ? 'verde' : 'morado'"
                  @click.stop="emit('formula', l.key)">{{ caja.formulaDe(l.key) ? 'Controlado · registrado' : 'Controlado · registro pendiente' }}</button>
          <span v-if="l.producto.refrigerado" class="badge xs celeste">Cadena de frío</span>
        </div>

        <div v-if="i === caja.seleccion" class="controles">
          <button type="button" class="paso" aria-label="Una menos" @click.stop="cantidad(i, -1)">−</button>
          <button v-if="tablet" type="button" class="cant cant-boton" :aria-label="`Cantidad de la línea: ${l.cantidad}`" @click.stop="emit('teclado', i)">{{ l.cantidad }}</button>
          <span v-else class="cant"><span class="visually-hidden">Cantidad de la línea: </span>{{ l.cantidad }}</span>
          <button type="button" class="paso" aria-label="Una más" @click.stop="cantidad(i, 1)">+</button>
          <button type="button" class="accion" @click.stop="emit('descuento', i)">Descuento</button>
          <button type="button" class="quitar" @click.stop="quitar(i)">Quitar <kbd v-if="!tablet">Supr</kbd></button>
        </div>
      </li>
      <li v-if="!caja.detalle.length" class="sin-lineas muted">La venta está vacía. Escanee un producto o búsquelo por nombre.</li>
    </ol>

    <div class="pie">
      <div class="fila"><span>Subtotal · {{ caja.totales.productos }} producto{{ caja.totales.productos !== 1 ? 's' : '' }}</span><span>{{ formatMoney(caja.totales.subtotal) }}</span></div>
      <div v-if="caja.totales.promociones" class="fila rojo"><span>Promociones aplicadas</span><span>−{{ formatMoney(caja.totales.promociones) }}</span></div>
      <div v-if="descuentoLineas" class="fila rojo"><span>Descuentos</span><span>−{{ formatMoney(descuentoLineas) }}</span></div>
      <div v-if="caja.totales.descuento_total" class="fila rojo">
        <span>Descuento al total<template v-if="caja.descuentoTotal?.tipo === 'porcentaje'"> {{ caja.descuentoTotal.valor }} %</template></span>
        <span>−{{ formatMoney(caja.totales.descuento_total) }}</span>
      </div>
      <p v-if="caja.errorDescuentoTotal" class="nota error">{{ caja.errorDescuentoTotal }}</p>
      <button v-if="caja.detalle.length" type="button" class="enlace descuento-total" @click="emit('descuento-total')">
        {{ caja.descuentoTotal ? 'Cambiar descuento al total' : 'Descuento al total' }}</button>
      <div class="fila total-fila"><span>Total</span><strong class="total-grande" data-prueba="total">{{ formatMoney(caja.totales.total) }}</strong></div>
      <div v-if="tope" class="tope" :class="{ pasado: tope.pasado }">
        <div class="barra" role="progressbar" aria-label="Tope del tiquete POS" :aria-valuenow="tope.pct" aria-valuemin="0" aria-valuemax="100">
          <span :style="{ width: `${tope.pct}%` }" />
        </div>
        <small>{{ tope.texto }}</small>
      </div>
      <p v-if="caja.conControlado" class="aviso-rx morado">{{ caja.conControlado }} producto{{ caja.conControlado !== 1 ? 's' : '' }} controlado{{ caja.conControlado !== 1 ? 's' : '' }}: Cobrar abre primero el registro de la fórmula.</p>
      <p v-else-if="caja.conFormula" class="aviso-rx">{{ caja.conFormula }} producto{{ caja.conFormula !== 1 ? 's' : '' }} con fórmula: se piden los datos al cobrar.</p>
      <div class="botones">
        <button type="button" class="btn btn-secundario grande" :disabled="!caja.contexto?.caja" @click="emit('espera')">En espera<template v-if="!tablet"> (F6)</template></button>
        <button type="button" class="btn grande principal" :disabled="!puedeCobrar" @click="emit('cobrar')">
          Cobrar {{ formatMoney(caja.totales.total) }} <span v-if="!tablet" class="tecla">(F8)</span>
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.venta {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--borde);
  border-radius: var(--radio-tarjeta);
  background: var(--superficie);
  overflow: hidden;
}

.cabecera {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 16px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--divisor);
}

.cabecera small,
.cabecera label {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
  font-weight: 400;
}

.cabecera strong {
  font-size: 15px;
}

.documento {
  color: var(--marca);
}

.cliente {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  margin: -4px;
  padding: 4px;
  border: 0;
  border-radius: 8px;
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.cliente:hover {
  background: var(--seleccion);
}

.cliente small + small {
  color: var(--texto-secundario);
}

.cliente .falta-texto {
  color: var(--rojo-texto);
  font-weight: 600;
}

.descuento {
  color: var(--rojo-texto);
}

.tachado {
  margin-left: 6px;
  color: var(--texto-apagado);
  text-decoration: line-through;
}

.accion {
  margin-left: auto;
  padding: 4px 8px;
  border: 1px solid var(--borde-campo);
  border-radius: 8px;
  background: var(--superficie);
  font: 500 13px var(--fuente);
  cursor: pointer;
}

.campo .input {
  width: 100%;
  min-height: 34px;
}

.estado-turno {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: 10px 12px 0;
  padding: 10px 12px;
  border: 1px solid var(--aviso-borde);
  border-radius: 10px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
  font-size: 13px;
}

.lineas {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: 0;
  list-style: none;
  overflow-y: auto;
}

.linea {
  padding: 12px 16px 12px 20px;
  border-bottom: 1px solid var(--divisor);
  cursor: pointer;
  transition: background 0.3s;
}

.linea.seleccionada {
  background: #F3F8F6;
  box-shadow: inset 4px 0 0 var(--marca);
}

.linea.resaltada {
  background: #DDF2EA;
}

.linea.con_error {
  box-shadow: inset 4px 0 0 var(--rojo-texto);
}

.arriba {
  display: flex;
  justify-content: space-between;
  gap: 10px;
}

.nombre {
  font-size: 14px;
  font-weight: 600;
}

.total {
  font-size: 15px;
  font-weight: 700;
  white-space: nowrap;
}

.presentaciones {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 8px 0 4px;
}

.presentaciones button {
  padding: 5px 10px;
  border: 1px solid var(--borde-campo);
  border-radius: 8px;
  background: var(--superficie);
  font: 500 13px var(--fuente);
  cursor: pointer;
}

.presentaciones button.activo {
  border-color: var(--marca);
  background: var(--marca);
  color: #fff;
  font-weight: 600;
}

.det {
  margin: 3px 0 0;
  color: var(--texto-secundario);
  font-size: 13px;
}

.vence {
  white-space: nowrap;
}

.vence i {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 4px;
  border-radius: 50%;
  background: var(--verde);
  vertical-align: 0;
}

.vence.verde { color: var(--verde); }
.vence.ambar { color: var(--ambar); }
.vence.ambar i { background: #C77700; }
.vence.rojo { color: var(--rojo-texto); }
.vence.rojo i { background: var(--rojo-texto); }

.notas {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.notas:empty {
  display: none;
}

.etiqueta-rx {
  border: 0;
  cursor: pointer;
}

.badge.xs {
  padding: 0 8px;
  font-size: 11px;
}

.det.promo-linea {
  color: var(--rojo-texto);
  font-weight: 600;
}

.nota.aviso-cronico {
  margin: 4px 0 0;
  color: var(--aviso-texto);
  font-size: 13px;
}

.nota.error {
  margin: 4px 0 0;
  color: var(--rojo-texto);
  font-size: 13px;
  font-weight: 600;
}

.controles {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}

.paso {
  width: 32px;
  height: 32px;
  border: 1px solid var(--borde-campo);
  border-radius: 8px;
  background: var(--superficie);
  font: 600 16px var(--fuente);
  cursor: pointer;
}

.cant {
  min-width: 28px;
  font-weight: 700;
  text-align: center;
}

.quitar {
  padding: 4px 8px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--rojo-texto);
  font: 600 13px var(--fuente);
  cursor: pointer;
}

.linea {
  position: relative;
}

.quitar-deslizado {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: 2;
  width: 96px;
  border: 0;
  background: #B42318;
  color: #fff;
  font: 600 16px var(--fuente);
  cursor: pointer;
}

.cant-boton {
  min-width: 64px;
  min-height: 48px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 700 18px var(--fuente);
  cursor: pointer;
}

.venta.tablet .paso {
  width: 48px;
  height: 48px;
  font-size: 20px;
}

.venta.tablet .presentaciones button {
  min-height: 44px;
  padding: 8px 14px;
  font-size: 15px;
}

.venta.tablet .cliente,
.venta.tablet .campo .input {
  min-height: 52px;
}

.venta.tablet .total-grande {
  font-size: 38px;
}

.venta.tablet .grande {
  min-height: 64px;
  font-size: 18px;
}

.venta.tablet .accion,
.venta.tablet .quitar {
  min-height: 44px;
}

.sin-lineas {
  padding: 28px 20px;
  text-align: center;
}

.pie {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 16px;
  border-top: 1px solid var(--borde);
  background: #FAFCFB;
}

.fila {
  display: flex;
  justify-content: space-between;
  font-size: 14px;
}

.descuento-total {
  align-self: flex-start;
  font-size: 13px;
}

.fila.rojo {
  color: var(--rojo-texto);
}

.total-fila {
  align-items: baseline;
  font-size: 16px;
  font-weight: 600;
}

.total-grande {
  font: 700 36px var(--fuente-titulo);
  line-height: 1.1;
}

.tope small {
  color: var(--texto-apagado);
  font-size: 12px;
}

.barra {
  height: 6px;
  margin-bottom: 4px;
  border-radius: 3px;
  background: var(--divisor);
  overflow: hidden;
}

.barra span {
  display: block;
  height: 100%;
  background: var(--marca);
}

.tope.pasado .barra span {
  background: var(--azul);
}

.aviso-rx {
  margin: 0;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--azul-fondo);
  color: var(--azul);
  font-size: 13px;
}

.aviso-rx.morado {
  background: var(--morado-fondo);
  color: var(--morado);
}

.botones {
  display: grid;
  grid-template-columns: 160px 1fr;
  gap: 10px;
  margin-top: 4px;
}

.grande {
  min-height: 52px;
  font-size: 16px;
}

.principal {
  font-size: 18px;
}

.tecla {
  font-weight: 500;
}
</style>
