<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'
import { principal } from '@/utils/cajaVista'
import AppModal from '@/components/AppModal.vue'

// "Código no encontrado" (F2-01 §2.4): ver si está en el catálogo maestro y crearlo (permiso), asignarlo a un producto que ya
// existe (permiso) o cerrar. La venta sigue en todo momento.
const props = defineProps({ codigo: { type: String, default: null } })
const emit = defineEmits(['cerrar', 'agregado'])
const caja = useCajaStore()

const resultado = ref(null)
const cargando = ref(false)
const texto = ref('')
const elegido = ref(null)
const error = ref('')
const guardando = ref(false)
const campo = ref(null)

const puedeEditar = computed(() => caja.auth.permisos['catalogo.editar'] === 'directo')
const opciones = computed(() => (texto.value.trim().length >= 2 ? caja.buscar(texto.value).slice(0, 8) : []))

watch(() => props.codigo, async (c) => {
  resultado.value = null
  texto.value = ''
  elegido.value = null
  error.value = ''
  if (!c) return
  cargando.value = true
  try {
    resultado.value = await postData('/producto/resolver_codigo', { codigo: c })
  } catch {
    resultado.value = { origen: null, codigo: c }
  } finally {
    cargando.value = false
  }
  await nextTick()
  campo.value?.focus()
})

function crearProducto() {
  // Se abre Productos en otra pestaña con el código: la venta queda tal cual en esta
  window.open(`/productos?nuevo=${encodeURIComponent(resultado.value?.codigo || props.codigo)}`, '_blank', 'noopener')
}

async function asignar(presentacion) {
  error.value = ''
  guardando.value = true
  try {
    const r = await postData('/producto/agregar_codigo', { presentacion_id: presentacion.id, codigo: resultado.value?.codigo || props.codigo })
    await caja.recargarCatalogo()
    emit('agregado', r.codigo)
  } catch (e) {
    error.value = e.message
  } finally {
    guardando.value = false
  }
}
</script>

<template>
  <AppModal :open="Boolean(codigo)" title="Código no encontrado" width="38rem" @close="emit('cerrar')">
    <div class="no-encontrado">
      <p class="codigo"><span class="muted">Código leído</span> <strong>{{ resultado?.codigo || codigo }}</strong></p>
      <p v-if="cargando" class="muted">Buscando en el catálogo maestro…</p>
      <template v-else-if="resultado">
        <div v-if="resultado.origen === 'propio'" class="caja-aviso">
          Ese código es de <strong>{{ resultado.producto }} · {{ resultado.presentacion.nombre }}</strong>{{ resultado.producto_activo ? ', pero no está a la venta en esta sede.' : ', que está inactivo.' }}
        </div>
        <div v-else-if="resultado.origen === 'maestro'" class="caja-aviso verde">
          <p>Está en el catálogo maestro: <strong>{{ resultado.maestro.nombre }}</strong><template v-if="resultado.maestro.laboratorio"> · {{ resultado.maestro.laboratorio }}</template>.</p>
          <button v-if="puedeEditar" type="button" class="btn btn-sm" @click="crearProducto">Crear el producto con estos datos</button>
          <p v-else class="muted">Pida a quien administra el catálogo que lo cree.</p>
        </div>
        <p v-else class="muted">No está en el catálogo de la droguería ni en el catálogo maestro.</p>
      </template>

      <section v-if="puedeEditar" class="asignar">
        <p class="etiqueta-seccion">Asignar a un producto que ya existe</p>
        <label for="nc-buscar" class="visually-hidden">Buscar producto</label>
        <input id="nc-buscar" ref="campo" v-model="texto" class="input" autocomplete="off" placeholder="Escriba el nombre del producto">
        <ul v-if="opciones.length" class="opciones">
          <li v-for="p in opciones" :key="p.id">
            <div><strong>{{ p.nombre }}</strong><small class="muted">{{ principal(p)?.nombre }}<template v-if="p.laboratorio"> · {{ p.laboratorio }}</template></small></div>
            <div class="presentaciones">
              <button v-for="pr in p.presentaciones" :key="pr.id" type="button" class="btn btn-secundario btn-sm" :disabled="guardando"
                      @click="asignar(pr)">{{ pr.nombre }} · {{ formatMoney(caja.precioDe(pr)) }}</button>
            </div>
          </li>
        </ul>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
      </section>
      <p v-else class="muted">Su usuario no puede crear productos ni asignar códigos. La venta sigue: búsquelo por nombre.</p>
      <div class="acciones">
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cerrar <kbd>Esc</kbd></button>
      </div>
    </div>
  </AppModal>
</template>

<style scoped>
.no-encontrado {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.no-encontrado p {
  margin: 0;
}

.codigo strong {
  font: 700 18px var(--fuente);
  letter-spacing: 0.04em;
}

.caja-aviso {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.caja-aviso.verde {
  background: var(--verde-fondo);
  color: var(--verde);
}

.opciones {
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
}

.opciones li {
  padding: 8px 0;
  border-bottom: 1px solid var(--divisor);
}

.opciones small {
  display: block;
}

.presentaciones {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.error {
  color: var(--rojo-texto);
  font-weight: 600;
}

.acciones {
  display: flex;
  justify-content: flex-end;
}
</style>
