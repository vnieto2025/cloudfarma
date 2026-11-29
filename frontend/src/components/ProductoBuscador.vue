<script setup>
import { ref, watch } from 'vue'
import { postData } from '@/services/api'

// Buscar un producto por nombre o principio activo, o escanear su código (Enter con el lector)
const props = defineProps({ id: { type: String, default: 'buscador-producto' }, etiqueta: { type: String, default: 'Producto' } })
const emit = defineEmits(['elegido'])

const texto = ref('')
const resultados = ref([])
const abierto = ref(false)
const aviso = ref('')
let espera

watch(texto, (valor) => {
  clearTimeout(espera)
  aviso.value = ''
  if (valor.trim().length < 2) {
    resultados.value = []
    return
  }
  espera = setTimeout(async () => {
    try {
      resultados.value = ((await postData('/producto/list', { q: valor.trim() }))?.productos || []).filter((p) => p.tipo !== 'servicio').slice(0, 8)
      abierto.value = true
    } catch {
      resultados.value = []
    }
  }, 250)
})

async function enter() {
  const valor = texto.value.trim()
  if (/^[0-9A-Za-z\-\]()]{6,}$/.test(valor) && /\d{6,}/.test(valor)) {
    try {
      const r = await postData('/producto/resolver_codigo', { codigo: valor })
      if (r.origen === 'propio') return elegir({ id: r.producto_id, nombre: r.producto }, r)
      aviso.value = 'Ese código no es de ningún producto de la droguería.'
      return
    } catch {
      // sigue con la búsqueda por texto
    }
  }
  if (resultados.value.length) elegir(resultados.value[0])
}

function elegir(producto, codigo = null) {
  emit('elegido', { id: producto.id, nombre: producto.nombre, codigo })
  texto.value = ''
  resultados.value = []
  abierto.value = false
}
</script>

<template>
  <div class="buscador">
    <label :for="props.id">{{ etiqueta }}</label>
    <input :id="props.id" v-model="texto" class="input" autocomplete="off" placeholder="Nombre, principio activo o escanea el código"
           role="combobox" :aria-expanded="abierto && resultados.length > 0" :aria-controls="`${props.id}-lista`"
           @keydown.enter.prevent="enter" @keydown.esc="abierto = false" @focus="abierto = true">
    <ul v-if="abierto && resultados.length" :id="`${props.id}-lista`" class="lista" role="listbox">
      <li v-for="p in resultados" :key="p.id" role="option" :aria-selected="false" tabindex="-1" @mousedown.prevent="elegir(p)">
        <strong>{{ p.nombre }}</strong><small>{{ p.laboratorio || '' }}{{ p.presentaciones.length ? ` · ${p.presentaciones.join(' · ')}` : '' }}</small>
      </li>
    </ul>
    <p v-if="aviso" class="aviso-texto" role="alert">{{ aviso }}</p>
  </div>
</template>

<style scoped>
.buscador {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

label {
  color: var(--texto-secundario);
  font-size: 13px;
  font-weight: 600;
}

.lista {
  position: absolute;
  z-index: 10;
  top: 100%;
  right: 0;
  left: 0;
  max-height: 18rem;
  margin: 4px 0 0;
  padding: 4px;
  overflow-y: auto;
  border: 1px solid var(--borde);
  border-radius: var(--radio-campo);
  background: var(--superficie);
  box-shadow: 0 10px 24px rgba(15, 42, 36, 0.15);
  list-style: none;
}

.lista li {
  display: flex;
  flex-direction: column;
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
}

.lista li:hover {
  background: var(--seleccion);
}

.lista small {
  color: var(--texto-apagado);
}

.aviso-texto {
  margin: 0;
  color: var(--rojo-texto);
  font-size: 13px;
}
</style>
