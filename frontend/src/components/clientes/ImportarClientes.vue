<script setup>
import { ref } from 'vue'
import { postData, descargar, leerBase64 } from '@/services/api'
import { useAction } from '@/composables/useAction'
import AppModal from '@/components/AppModal.vue'

// Importar clientes desde Excel (F3 bloque 3, tarea 3.1): se revisa el archivo, se ve el reporte de errores por fila y columna
// y se importan solo las filas correctas. Los clientes que ya existen no se modifican.
const emit = defineEmits(['cerrar', 'importado'])
const { busy, attempt } = useAction()

const archivo = ref(null) // { nombre, base64 }
const revision = ref(null)
const resultado = ref(null)

async function elegir(evento) {
  const f = evento.target.files?.[0]
  evento.target.value = ''
  if (!f) return
  if (!/\.(xlsx|csv)$/i.test(f.name)) return window.alert('El archivo debe ser .xlsx o .csv')
  archivo.value = { nombre: f.name, base64: await leerBase64(f) }
  revision.value = await attempt(() => postData('/cliente/importar_revisar', { nombre: archivo.value.nombre, archivo: archivo.value.base64 }))
}

async function importar() {
  const r = await attempt(() => postData('/cliente/importar', { nombre: archivo.value.nombre, archivo: archivo.value.base64 }),
                          { success: (d) => `Se importaron ${d.creados} ${d.creados === 1 ? 'cliente' : 'clientes'}.` })
  if (!r) return
  resultado.value = r
  emit('importado')
}
</script>

<template>
  <AppModal open title="Importar clientes desde Excel" width="52rem" @close="emit('cerrar')">
    <section v-if="resultado" class="seccion">
      <p><strong>{{ resultado.creados }}</strong> {{ resultado.creados === 1 ? 'cliente importado' : 'clientes importados' }}.
        <template v-if="resultado.con_error"> {{ resultado.con_error }} {{ resultado.con_error === 1 ? 'fila quedó' : 'filas quedaron' }} sin importar por errores.</template></p>
      <div class="form-actions"><button class="btn" type="button" @click="emit('cerrar')">Listo</button></div>
    </section>

    <section v-else class="seccion">
      <p>Sube un Excel (.xlsx) o CSV con una fila por cliente. Las columnas obligatorias son tipo de documento, documento y nombre.
        Las autorizaciones de datos (Ley 1581) quedan registradas con canal «importación».</p>
      <div class="acciones">
        <button class="btn btn-secundario" type="button" @click="attempt(() => descargar('/cliente/plantilla'))">Descargar plantilla</button>
        <label class="btn subir">{{ archivo ? 'Otro archivo' : 'Elegir archivo' }}
          <input type="file" accept=".xlsx,.csv" class="visually-hidden" aria-label="Archivo de clientes" :disabled="busy" @change="elegir"></label>
        <span v-if="archivo" class="muted">{{ archivo.nombre }}</span>
      </div>

      <template v-if="revision">
        <div class="resumen" role="status">
          <span class="badge verde">{{ revision.correctas }} correctas</span>
          <span v-if="revision.con_error" class="badge rojo">{{ revision.con_error }} con error</span>
          <span class="muted">de {{ revision.filas }} filas</span>
        </div>
        <div v-if="revision.errores.length" class="tabla-envoltura errores">
          <table class="tabla" aria-label="Errores del archivo">
            <thead><tr><th>Fila</th><th>Columna</th><th>Motivo</th></tr></thead>
            <tbody>
              <tr v-for="(e, i) in revision.errores" :key="i"><td>{{ e.fila }}</td><td>{{ e.columna }}</td><td>{{ e.motivo }}</td></tr>
            </tbody>
          </table>
        </div>
        <div v-if="revision.vista.length" class="tabla-envoltura">
          <table class="tabla" aria-label="Vista previa">
            <thead><tr><th>Documento</th><th>Nombre</th><th>Teléfono</th><th>Correo</th><th>Cupo</th></tr></thead>
            <tbody>
              <tr v-for="(v, i) in revision.vista" :key="i">
                <td>{{ v.tipo_documento }} {{ v.documento }}</td><td>{{ v.nombre }}</td><td>{{ v.telefono || '—' }}</td>
                <td>{{ v.correo || '—' }}</td><td>{{ v.cupo_credito ? v.cupo_credito.toLocaleString('es-CO') : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="emit('cerrar')">Cancelar</button>
          <button class="btn" type="button" :disabled="busy || !revision.correctas" :aria-busy="busy" @click="importar">
            Importar {{ revision.correctas }} {{ revision.correctas === 1 ? 'cliente' : 'clientes' }}</button>
        </div>
      </template>
    </section>
  </AppModal>
</template>

<style scoped>
.seccion {
  display: flex;
  flex-direction: column;
  gap: 14px;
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

.errores {
  max-height: 16rem;
  overflow: auto;
}
</style>
