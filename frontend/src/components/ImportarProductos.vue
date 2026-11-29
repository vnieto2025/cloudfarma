<script setup>
import { computed, ref } from 'vue'
import { post, postData, descargar, leerBase64, mediaUrl } from '@/services/api'
import { ApiError } from '@/services/api'
import { useAction } from '@/composables/useAction'
import AppModal from '@/components/AppModal.vue'

// Asistente de importación (F1-03 §8): subir → relacionar columnas → validar → aplicar.
// Sirve para productos y para el inventario inicial (F1-04 §9.1)
const props = defineProps({
  base: { type: String, default: '/importacion' },
  titulo: { type: String, default: 'Importar productos desde Excel' },
  elementos: { type: String, default: 'productos' },
  sedeId: { type: String, default: null },
})
const emit = defineEmits(['cerrar', 'importado'])
const { busy, attempt } = useAction()

const paso = ref('subir')
const cargado = ref(null)
const mapeo = ref({})
const validado = ref(null)
const todoONada = ref(false)
const resultado = ref(null)
const progreso = ref(null)

// Archivos grandes: la API responde 202 y el trabajo sigue en segundo plano; se consulta su avance
async function procesar(accion, cuerpo) {
  const respuesta = await post(`${props.base}/${accion}`, cuerpo)
  if (respuesta.code !== 202) return respuesta.data
  progreso.value = { texto: respuesta.message, valor: 0 }
  try {
    for (;;) {
      await new Promise((r) => setTimeout(r, 700))
      const estado = (await post(`${props.base}/estado`, { importacion_id: cargado.value.id })).data
      progreso.value.valor = estado.progreso || 0
      if (!estado.trabajo) {
        if (estado.resultado.code >= 400) throw new ApiError(estado.resultado.message, estado.resultado.code)
        return estado.resultado.data
      }
    }
  } finally {
    progreso.value = null
  }
}

const PASOS = [['subir', 'Archivo'], ['relacionar', 'Columnas'], ['validar', 'Revisión'], ['listo', 'Resultado']]
const faltan = computed(() => (cargado.value?.campos || []).filter((c) => c.obligatorio && !Object.values(mapeo.value).includes(c.campo)))

async function elegir(evento) {
  const archivo = evento.target.files?.[0]
  evento.target.value = ''
  if (!archivo) return
  if (!/\.(xlsx|csv)$/i.test(archivo.name)) return alert('El archivo debe ser .xlsx o .csv')
  const base64 = await leerBase64(archivo)
  const r = await attempt(() => postData(`${props.base}/cargar`, { archivo: base64, nombre_archivo: archivo.name }))
  if (!r) return
  cargado.value = r
  mapeo.value = { ...r.mapeo }
  paso.value = 'relacionar'
}

function cambiar(indice, campo) {
  const copia = { ...mapeo.value }
  // Un campo va en una sola columna: si ya estaba en otra, se quita de allá
  for (const [k, v] of Object.entries(copia)) if (v === campo) delete copia[k]
  if (campo) copia[String(indice)] = campo
  else delete copia[String(indice)]
  mapeo.value = copia
}

async function validar() {
  const r = await attempt(() => procesar('validar', { importacion_id: cargado.value.id, mapeo: mapeo.value, ...(props.sedeId ? { sede_id: props.sedeId } : {}) }))
  if (!r) return
  validado.value = r
  paso.value = 'validar'
}

async function aplicar() {
  const r = await attempt(() => procesar('aplicar', { importacion_id: cargado.value.id, todo_o_nada: todoONada.value, ...(props.sedeId ? { sede_id: props.sedeId } : {}) }),
    { success: (d) => `Se importaron ${d.aplicadas} ${props.elementos}.` })
  if (!r) return
  resultado.value = r
  paso.value = 'listo'
  emit('importado')
}
</script>

<template>
  <AppModal :open="true" :title="titulo" width="62rem" @close="emit('cerrar')">
    <ol class="pasos" aria-label="Pasos de la importación">
      <li v-for="([clave, nombre], i) in PASOS" :key="clave" :class="{ activo: paso === clave }" :aria-current="paso === clave ? 'step' : null">
        <span>{{ i + 1 }}</span> {{ nombre }}</li>
    </ol>

    <div v-if="progreso" class="progreso" role="status">
      <span>{{ progreso.texto }} {{ progreso.valor }} %</span>
      <progress :value="progreso.valor" max="100" />
    </div>

    <section v-if="paso === 'subir'" class="seccion">
      <p>Sube un Excel (.xlsx) o CSV, hasta 20.000 filas. Las columnas pueden tener otros nombres o estar en otro orden: en el
        siguiente paso las relacionas.</p>
      <div class="acciones">
        <button class="btn btn-secundario" type="button" @click="descargar(`${base}/plantilla`)">Descargar plantilla</button>
        <label class="btn subir">Elegir archivo<input type="file" accept=".xlsx,.csv" class="visually-hidden" :disabled="busy" @change="elegir"></label>
      </div>
      <p v-if="base === '/importacion_precios'" class="muted">Cada fila es un precio: código de barras (o producto y presentación), precio y, si
        es de un convenio, el nombre de la lista. Cada cambio queda en el historial de precios.</p>
      <p v-else-if="base === '/importacion'" class="muted">Cada fila crea un producto con una presentación. No carga existencias: el inventario inicial se carga aparte.</p>
      <p v-else class="muted">Cada fila es un lote en una ubicación: código o nombre del producto, lote, vencimiento, código de la ubicación, cantidad
        («2 cajas + 37 u» o en unidades) y el costo de la presentación de compra.</p>
    </section>

    <section v-else-if="paso === 'relacionar'" class="seccion">
      <p><strong>{{ cargado.filas_total }}</strong> filas. Elige a qué dato corresponde cada columna; las que no necesites, déjalas en «No importar».</p>
      <div class="tabla-envoltura">
        <table class="tabla">
          <thead>
            <tr>
              <th v-for="(columna, i) in cargado.columnas" :key="i">
                <span class="titulo-columna">{{ columna }}</span>
                <select class="input" :aria-label="`Dato de la columna ${columna}`" :value="mapeo[String(i)] || ''" @change="cambiar(i, $event.target.value)">
                  <option value="">No importar</option>
                  <option v-for="c in cargado.campos" :key="c.campo" :value="c.campo">{{ c.titulo }}{{ c.obligatorio ? ' *' : '' }}</option>
                </select>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(fila, j) in cargado.muestra" :key="j"><td v-for="(valor, i) in cargado.columnas" :key="i">{{ fila[i] }}</td></tr>
          </tbody>
        </table>
      </div>
      <p v-if="faltan.length" class="error-form" role="alert">Falta relacionar: {{ faltan.map((c) => c.titulo).join(', ') }}.</p>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="paso = 'subir'">Otro archivo</button>
        <button class="btn" type="button" :disabled="busy || faltan.length > 0" :aria-busy="busy" @click="validar">Revisar el archivo</button>
      </div>
    </section>

    <section v-else-if="paso === 'validar'" class="seccion">
      <div class="resumen">
        <span class="badge verde">{{ validado.correctas }} correctas</span>
        <span v-if="validado.con_advertencia" class="badge ambar">{{ validado.con_advertencia }} con advertencia</span>
        <span v-if="validado.con_error" class="badge rojo">{{ validado.con_error }} con error</span>
        <a v-if="validado.errores_url" :href="mediaUrl(validado.errores_url)" download class="enlace-errores">Descargar el detalle de errores</a>
      </div>
      <p v-if="validado.se_crearan.length" class="muted">Se crearán: {{ validado.se_crearan.join(', ') }}.</p>
      <div class="tabla-envoltura vista">
        <table class="tabla">
          <thead><tr><th>Fila</th><th>Datos</th><th>Estado</th></tr></thead>
          <tbody>
            <tr v-for="v in validado.vista_previa" :key="v.fila">
              <td>{{ v.fila }}</td>
              <td>{{ Object.entries(v.datos).filter(([k, x]) => x && k !== 'cantidad_unidades').map(([, x]) => x).slice(0, 5).join(' · ') }}</td>
              <td>
                <span v-if="v.errores.length" class="badge rojo">{{ v.errores.join(' ') }}</span>
                <span v-else-if="v.advertencias.length" class="badge ambar">{{ v.advertencias.join(' ') }}</span>
                <span v-else class="badge verde">Bien</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted">Vista previa de las primeras {{ validado.vista_previa.length }} filas de {{ validado.total }}.</p>
      <label v-if="validado.con_error" class="check"><input v-model="todoONada" type="checkbox"> Todo o nada: no importar si hay filas con error</label>
      <div class="form-actions">
        <button class="btn btn-secundario" type="button" @click="paso = 'relacionar'">Cambiar columnas</button>
        <button class="btn" type="button" :disabled="busy || !validado.correctas || (todoONada && validado.con_error > 0)" :aria-busy="busy" @click="aplicar">
          Importar {{ validado.correctas }} {{ elementos }}</button>
      </div>
    </section>

    <section v-else class="seccion">
      <p class="grande" role="status">Se importaron <strong>{{ resultado.aplicadas }}</strong> {{ elementos }}.</p>
      <p v-if="resultado.con_error">{{ resultado.con_error }} filas quedaron sin importar.
        <a v-if="resultado.errores_url" :href="mediaUrl(resultado.errores_url)" download>Descargar el detalle</a></p>
      <div class="form-actions"><button class="btn" type="button" @click="emit('cerrar')">Listo</button></div>
    </section>
  </AppModal>
</template>

<style scoped>
.progreso {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
}

.progreso progress {
  width: 100%;
  height: 10px;
  accent-color: var(--marca);
}

.pasos {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  margin: 0 0 16px;
  padding: 0;
  list-style: none;
  color: var(--texto-apagado);
  font-size: 13px;
}

.pasos span {
  display: inline-grid;
  place-items: center;
  width: 22px;
  height: 22px;
  margin-right: 4px;
  border-radius: 50%;
  background: var(--neutro-fondo);
  font-weight: 700;
}

.pasos .activo {
  color: var(--texto);
  font-weight: 600;
}

.pasos .activo span {
  background: var(--marca);
  color: #fff;
}

.seccion {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.seccion p {
  margin: 0;
}

.acciones,
.resumen {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.subir {
  cursor: pointer;
}

.titulo-columna {
  display: block;
  margin-bottom: 4px;
  color: var(--texto);
  font-weight: 600;
}

th .input {
  min-height: 32px;
  min-width: 10rem;
  font-size: 13px;
}

.vista {
  max-height: 22rem;
  overflow-y: auto;
}

.enlace-errores {
  font-size: 13px;
  font-weight: 600;
}

.grande {
  font-size: 18px;
}
</style>
