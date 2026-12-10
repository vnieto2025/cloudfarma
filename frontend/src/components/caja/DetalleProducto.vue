<script setup>
import { computed } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { formatMoney } from '@/utils/format'
import { iniciales, colorGrupo, lotesDe, insignias } from '@/utils/cajaVista'
import { formatoExistencia, totalVendible, factorMostrar } from '@/utils/existencias'

// Columna 2 de la caja (09-caja §9.4): el producto seleccionado en el catálogo o la última línea agregada
// En tablet (09-caja §9.15) es un panel deslizable sobre el catálogo con botones grandes de presentación y precio para agregar
const props = defineProps({
  producto: { type: Object, default: null }, puedeElegirLote: { type: Boolean, default: false }, tablet: { type: Boolean, default: false },
})
const emit = defineEmits(['elegir-lote', 'equivalentes', 'agregar', 'cerrar'])
const caja = useCajaStore()

const lotes = computed(() => (props.producto ? lotesDe(props.producto) : []))
const existenciaTexto = computed(() => {
  const p = props.producto
  if (!p || p.tipo === 'servicio') return ''
  return formatoExistencia(totalVendible(p), factorMostrar(p))
})
const ubicacion = computed(() => props.producto?.existencias[0]?.ubicacion || props.producto?.ubicacion_defecto || null)
const forma = computed(() => {
  const f = props.producto?.forma
  return f ? f.charAt(0).toUpperCase() + f.slice(1) : props.producto?.categoria || 'Producto'
})
const ayuda = computed(() => {
  const p = props.producto
  if (!p) return ''
  if (p.info_cliente) return p.info_cliente
  if (p.tipo_venta === 'controlado') return 'Medicamento de control especial: se vende con fórmula y registro.'
  if (p.tipo_venta === 'formula') return 'Se vende con fórmula médica.'
  return 'Venta libre.'
})
</script>

<template>
  <aside class="detalle" :class="{ tablet }" aria-label="Detalle del producto">
    <template v-if="producto">
      <div class="foto" :style="producto.foto ? {} : colorGrupo(producto)">
        <img v-if="producto.foto" :src="producto.foto" :alt="producto.nombre">
        <template v-else>
          <span class="iniciales">{{ iniciales(producto.nombre) }}</span>
          <small>{{ forma }} · sin foto cargada</small>
        </template>
      </div>
      <div class="cuerpo">
        <div class="titulo">
          <div>
          <h2 class="nombre">{{ producto.nombre }}</h2>
          <p class="muted sub">{{ [producto.principios.join(' + '), producto.forma].filter(Boolean).join(' · ') || producto.categoria }}</p>
          <p class="muted sub">{{ [producto.laboratorio, producto.invima].filter(Boolean).join(' · ') }}</p>
          <span v-if="insignias(producto).length" class="badges">
            <span v-for="b in insignias(producto)" :key="b.texto" class="badge" :class="b.clase">{{ b.texto }}</span>
          </span>
          </div>
          <button v-if="tablet" type="button" class="btn btn-secundario cerrar-panel" @click="emit('cerrar')">Cerrar</button>
        </div>

        <div v-if="producto.tipo !== 'servicio'" class="ubicacion">
          <small>Ubicación</small>
          <strong>{{ ubicacion || 'Sin ubicación asignada' }}</strong>
        </div>

        <div v-if="tablet">
          <p class="etiqueta-seccion">Agregar a la venta</p>
          <div class="agregar">
            <button v-for="pr in producto.presentaciones" :key="pr.id" type="button" class="boton-presentacion" @click="emit('agregar', pr)">
              <span>{{ pr.nombre }}</span><strong>{{ formatMoney(caja.precioDe(pr)) }}</strong>
            </button>
          </div>
          <p v-if="existenciaTexto" class="existencia-tablet">Existencia: <strong>{{ existenciaTexto }}</strong> · sale primero el lote que vence antes.</p>
        </div>
        <div v-else>
          <p class="etiqueta-seccion">Presentaciones</p>
          <ul class="lista">
            <li v-for="pr in producto.presentaciones" :key="pr.id"><span>{{ pr.nombre }}</span><strong>{{ formatMoney(caja.precioDe(pr)) }}</strong></li>
          </ul>
        </div>

        <div v-if="producto.tipo !== 'servicio'">
          <p class="etiqueta-seccion">Lotes · sale primero el de arriba</p>
          <ul v-if="lotes.length" class="lista lotes">
            <li v-for="l in lotes" :key="l.lote_id">
              <span><strong>{{ l.lote === 'SIN-LOTE' ? 'Sin lote' : l.lote }}</strong> · {{ l.cantidad }}</span>
              <span class="vence" :class="l.estado"><i aria-hidden="true" />vence {{ l.vence }}</span>
            </li>
          </ul>
          <p v-else class="muted">Sin existencia vendible en la sede.</p>
          <button v-if="lotes.length > 1 && puedeElegirLote" type="button" class="enlace" @click="emit('elegir-lote')">Elegir otro lote</button>
        </div>

        <div class="info">
          <strong>Información para el cliente</strong>
          <p>{{ ayuda }}</p>
        </div>

        <button v-if="producto.firma" type="button" class="btn btn-secundario btn-bloque" @click="emit('equivalentes')">Ver equivalentes y precios</button>
      </div>
    </template>
    <div v-else class="vacio">
      <p class="muted">Escanea o elige un producto para ver su ubicación, presentaciones y lotes.</p>
    </div>
  </aside>
</template>

<style scoped>
.titulo {
  display: flex;
  justify-content: space-between;
  gap: 10px;
}

.cerrar-panel {
  flex: none;
  min-height: 44px;
}

.agregar {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(100px, 1fr));
  gap: 10px;
}

.boton-presentacion {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  min-height: 64px;
  padding: 8px;
  border: 1px solid var(--borde-campo);
  border-radius: 12px;
  background: var(--superficie);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.boton-presentacion strong {
  font-size: 16px;
}

.boton-presentacion:active {
  background: var(--seleccion);
}

.existencia-tablet {
  margin: 10px 0 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #F3F6F5;
  font-size: 13px;
}

.detalle.tablet .ubicacion {
  padding: 12px 18px;
  border-radius: 12px;
  background: var(--marca-oscuro);
  color: #fff;
}

.detalle.tablet .ubicacion small {
  color: #B9D2CB;
}

.detalle {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--borde);
  border-radius: var(--radio-tarjeta);
  background: var(--superficie);
  overflow: hidden auto;
}

.foto {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex: none;
  height: 150px;
  gap: 6px;
}

.foto img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #fff;
}

.iniciales {
  font: 700 40px var(--fuente-titulo);
}

.foto small {
  font-size: 13px;
}

.cuerpo {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
}

.nombre {
  margin: 0 0 4px;
  font: 600 18px var(--fuente-titulo);
}

.sub {
  margin: 0;
  font-size: 13px;
}

.badges {
  display: flex;
  gap: 4px;
  margin-top: 6px;
}

.ubicacion {
  display: flex;
  flex-direction: column;
  padding: 12px 18px;
  border-radius: 12px;
  background: var(--marca-oscuro);
  color: #fff;
}

.ubicacion small {
  color: var(--texto-apagado-oscuro);
  font-size: 12px;
}

.ubicacion strong {
  font-size: 15px;
}

.lista {
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
}

.lista li {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 0;
  font-size: 13px;
}

.vence {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.vence i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--verde);
}

.vence.verde { color: var(--verde); }
.vence.ambar { color: var(--ambar); }
.vence.ambar i { background: #C77700; }
.vence.rojo { color: var(--rojo-texto); }
.vence.rojo i { background: var(--rojo-texto); }

.info {
  padding: 12px;
  border-radius: 10px;
  background: var(--superficie-suave);
  font-size: 13px;
}

.info p {
  margin: 4px 0 0;
  color: var(--texto-secundario);
}

.vacio {
  display: grid;
  place-items: center;
  height: 100%;
  padding: 24px;
  text-align: center;
}
</style>
