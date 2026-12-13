<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { postData, leerBase64, mediaUrl } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, fechaCorta } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import KpiCard from '@/components/KpiCard.vue'
import AppModal from '@/components/AppModal.vue'
import ProductoForm from '@/components/ProductoForm.vue'
import ImportarProductos from '@/components/ImportarProductos.vue'
import EtiquetasImpresion from '@/components/EtiquetasImpresion.vue'
import OperacionDialog from '@/components/OperacionDialog.vue'

// Productos (modulos/11-03, boceto aprobado): filtros, indicadores, tabla 2/3 y ficha 1/3 con pestañas
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, attempt, quiet } = useAction()

const FILTROS = [['', 'Todos'], ['etico', 'Éticos'], ['popular', 'Populares'], ['controlados', 'Controlados'], ['refrigerados', 'Refrigerados'],
                 ['sin_foto', 'Sin foto'], ['sin_invima', 'Sin INVIMA'], ['incompletos', 'Datos incompletos']]
const CONTEO = { sin_foto: 'sin_foto', sin_invima: 'sin_invima', incompletos: 'incompletos' }
const TIPOS_DOC = { registro_invima: 'Registro INVIMA', ficha_tecnica: 'Ficha técnica', certificado_analisis: 'Certificado de análisis', otro: 'Otro' }

const q = ref('')
// El tablero abre Productos con ?filtro=sin_invima
const filtro = ref(FILTROS.some(([f]) => f === route.query.filtro) ? route.query.filtro : '')
const estado = ref('activos')
const lista = ref({ productos: [], total: 0, siguiente: null, conteos: {} })
const opciones = ref(null)
const ficha = ref(null)
const pestana = ref('general')
const editar = ref(null)
const importar = ref(false)
const importarPrecios = ref(false)
const etiquetas = ref([])
const equivalentes = ref(null)
const documento = ref(null)
const inactivar = ref(null)
const precios = ref(null)
const existencias = ref(null)
const operacion = ref(null)

const puedeEditar = computed(() => auth.can('catalogo.editar'))

async function cargar(mas = false) {
  const r = await quiet(() => postData('/producto/list', { q: q.value || null, filtro: filtro.value || null, estado: estado.value,
                                                           desde: mas ? lista.value.siguiente : 0 }))
  if (!r) return
  lista.value = mas ? { ...r, productos: [...lista.value.productos, ...r.productos] } : r
}

async function abrir(id) {
  editar.value = null
  const r = await quiet(() => postData('/producto/get', { producto_id: id }))
  if (r) {
    // Otro producto: la ficha vuelve a la pestaña General
    if (ficha.value?.id !== r.id) pestana.value = 'general'
    ficha.value = r
    equivalentes.value = null
    existencias.value = null
    if (pestana.value === 'lotes') verExistencias()
    router.replace({ query: { ...route.query, p: id } })
  }
}

let espera
watch([q, filtro, estado], () => {
  clearTimeout(espera)
  espera = setTimeout(() => cargar(), 250)
})

function invima(p) {
  if (!p.registro_invima) return p.es_medicamento ? ['Sin registro cargado', 'rojo'] : ['No aplica', '']
  if (!p.registro_invima_vence) return ['Cargado', 'verde']
  const dias = Math.round((new Date(p.registro_invima_vence) - new Date()) / 86400000)
  if (dias < 0) return ['Vencido', 'vencido']
  if (dias <= 90) return [`Vence en ${dias} días`, 'ambar']
  return [`Vigente ${p.registro_invima_vence.slice(0, 4)}`, 'verde']
}

function principios(p) {
  return p.principios.map((x) => `${x.nombre} ${Number(x.valor)} ${x.unidad}`).join(' + ')
}

function iniciales(nombre) {
  // Solo palabras: "Ibuprofeno 400 mg" → "IM", no "I4"
  return nombre.split(/\s+/).filter((x) => /^\p{L}/u.test(x)).slice(0, 2).map((x) => x[0]).join('').toUpperCase()
}

async function guardado(r) {
  editar.value = null
  if (ficha.value?.id !== r.id) pestana.value = 'general'
  ficha.value = r
  await cargar()
}

async function subirFoto(evento) {
  const archivo = evento.target.files?.[0]
  evento.target.value = ''
  if (!archivo) return
  const r = await attempt(() => leerBase64(archivo).then((archivo64) => postData('/catalogo/subir_foto', { producto_id: ficha.value.id, archivo: archivo64 })),
    { success: 'Foto guardada.' })
  if (r) await Promise.all([abrir(ficha.value.id), cargar()])
}

async function accionFoto(ruta, foto) {
  if (await attempt(() => postData(ruta, { foto_id: foto.id })) !== undefined) await Promise.all([abrir(ficha.value.id), cargar()])
}

async function subirDocumento() {
  const d = documento.value
  if (!d.archivo) return
  const r = await attempt(async () => postData('/catalogo/subir_documento', {
    producto_id: ficha.value.id, tipo: d.tipo, vence_en: d.vence_en || null, nombre_archivo: d.archivo.name, archivo: await leerBase64(d.archivo),
  }), { success: 'Documento guardado.' })
  if (r) {
    documento.value = null
    await abrir(ficha.value.id)
  }
}

async function quitarDocumento(d) {
  if (await attempt(() => postData('/catalogo/quitar_documento', { documento_id: d.id })) !== undefined) await abrir(ficha.value.id)
}

async function verExistencias() {
  if (!auth.can('inventario.ver') || ficha.value.tipo === 'servicio') return
  existencias.value = await quiet(() => postData('/inventario/existencias', { producto_id: ficha.value.id }))
}

watch(pestana, (p) => { if (p === 'lotes' && !existencias.value) verExistencias() })

function operar(modo, e) {
  operacion.value = { modo, origen: { producto_id: ficha.value.id, producto: ficha.value.nombre, lote_id: e.lote_id, lote: e.lote,
                                     ubicacion_id: e.ubicacion_id, ubicacion: e.ubicacion, unidades: e.unidades, cantidad: e.cantidad } }
}

async function operado() {
  operacion.value = null
  await verExistencias()
}

async function verEquivalentes() {
  equivalentes.value = await quiet(() => postData('/producto/equivalentes', { producto_id: ficha.value.id }))
}

async function reglaEquivalencia(equivalenteId, accion) {
  if (await attempt(() => postData('/producto/equivalencia_manual', { producto_id: ficha.value.id, equivalente_id: equivalenteId, accion })) !== undefined) {
    await Promise.all([verEquivalentes(), abrir(ficha.value.id)])
  }
}

async function confirmarEstado() {
  const activo = !ficha.value.activo
  const r = await attempt(() => postData('/producto/change_status', { producto_id: ficha.value.id, activo, motivo: inactivar.value?.motivo || null }),
    { success: activo ? 'Producto activado.' : 'Producto inactivado.' })
  if (r === undefined) return
  inactivar.value = null
  await Promise.all([abrir(ficha.value.id), cargar()])
}

function abrirPrecios() {
  precios.value = ficha.value.presentaciones.map((p) => ({ presentacion_id: p.id, nombre: p.nombre, precio: p.precio ?? '',
    listas: Object.fromEntries(opciones.value.listas.filter((l) => !l.defecto).map((l) => [l.id, p.precios_lista[l.id] ?? ''])) }))
}

async function guardarPrecios() {
  const r = await attempt(() => postData('/catalogo/precios', { producto_id: ficha.value.id, precios: precios.value.map((p) => ({
    presentacion_id: p.presentacion_id, precio: p.precio === '' ? null : Number(p.precio),
    listas: Object.fromEntries(Object.entries(p.listas).map(([k, v]) => [k, v === '' ? null : Number(v)])),
  })) }), { success: (d) => (d.cambios ? 'Precios guardados.' : 'No hubo cambios.') })
  if (r) {
    precios.value = null
    await Promise.all([abrir(ficha.value.id), cargar()])
  }
}

function imprimirFicha() {
  etiquetas.value = ficha.value.presentaciones.filter((p) => p.es_venta).flatMap((p) => (p.codigos.length ? [p.codigos[0]] : [{ codigo: null }])
    .map((c) => ({ nombre: ficha.value.nombre, presentacion: p.nombre, precio: p.precio, codigo: c.codigo })))
}

const codigoNuevo = ref('')

function imprimirLista() {
  etiquetas.value = lista.value.productos.filter((p) => p.codigo).map((p) => ({ nombre: p.nombre, presentacion: p.presentacion_precio,
                                                                               precio: p.precio, codigo: p.codigo }))
}

onMounted(async () => {
  opciones.value = await quiet(() => postData('/catalogo/opciones'))
  await cargar()
  if (route.query.p) await abrir(route.query.p)
  // Desde la caja ("Código no encontrado"): nuevo producto con el código leído
  if (typeof route.query.nuevo === 'string' && puedeEditar.value) {
    codigoNuevo.value = route.query.nuevo
    editar.value = 'nuevo'
  }
})
</script>

<template>
  <div>
    <PageHeader contexto="Inventario" titulo="Productos"
                :subtitulo="`${lista.conteos.total ?? '…'} productos · ${lista.conteos.activos ?? '…'} activos · catálogo maestro conectado`">
      <button v-if="auth.can('catalogo.importar')" class="btn btn-secundario" type="button" @click="importar = true">Importar Excel</button>
      <button v-if="auth.permisos['catalogo.precios'] === 'directo'" class="btn btn-secundario" type="button" @click="importarPrecios = true">Importar precios</button>
      <button class="btn btn-secundario" type="button" :disabled="!lista.productos.some((p) => p.codigo)" @click="imprimirLista">Imprimir etiquetas</button>
      <button v-if="puedeEditar" class="btn" type="button" @click="editar = 'nuevo'">+ Nuevo producto</button>
    </PageHeader>

    <div class="filtros">
      <input v-model="q" class="input buscador" type="search" aria-label="Buscar productos" placeholder="Nombre, principio activo o código">
      <div class="chips" role="group" aria-label="Filtros">
        <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                :aria-pressed="filtro === valor" @click="filtro = valor">
          {{ nombre }}<template v-if="CONTEO[valor] && lista.conteos[CONTEO[valor]] != null"> ({{ lista.conteos[CONTEO[valor]] }})</template>
        </button>
        <select v-model="estado" class="input estado" aria-label="Estado">
          <option value="activos">Activos</option><option value="inactivos">Inactivos</option><option value="todos">Todos</option>
        </select>
      </div>
    </div>

    <div class="kpis">
      <KpiCard etiqueta="Productos activos" :valor="lista.conteos.activos ?? '…'" detalle="Inventario a costo y margen: con las existencias" />
      <KpiCard etiqueta="Sin foto" :valor="lista.conteos.sin_foto ?? '…'" :detalle="lista.conteos.sin_foto ? 'Se ven con sus iniciales' : 'Todos tienen foto'"
               :tono="lista.conteos.sin_foto ? 'ambar' : 'verde'" />
      <KpiCard etiqueta="Medicamentos sin INVIMA" :valor="lista.conteos.sin_invima ?? '…'" :detalle="lista.conteos.sin_invima ? 'Cárgalos antes de vender' : 'Al día'"
               :tono="lista.conteos.sin_invima ? 'rojo' : 'verde'" />
      <KpiCard etiqueta="Datos incompletos" :valor="lista.conteos.incompletos ?? '…'" detalle="Foto, precio o registro" :tono="lista.conteos.incompletos ? 'ambar' : 'verde'" />
    </div>

    <div class="dos-tercios">
      <section class="tarjeta tarjeta-tabla" aria-label="Productos">
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Producto</th><th>Principio activo · forma</th><th>Presentaciones</th><th class="num">Precio</th><th>Registro INVIMA</th></tr></thead>
            <tbody>
              <tr v-for="p in lista.productos" :key="p.id" class="fila" :class="{ seleccionada: ficha?.id === p.id }" tabindex="0"
                  @click="abrir(p.id)" @keydown.enter="abrir(p.id)">
                <td>
                  <div class="producto">
                    <img v-if="p.foto" :src="mediaUrl(p.foto)" alt="" class="mini">
                    <span v-else class="mini sin-foto" :class="p.grupo" aria-hidden="true">{{ iniciales(p.nombre) }}</span>
                    <div>
                      <strong>{{ p.nombre }}</strong>
                      <small class="sub">{{ p.laboratorio || '—' }}</small>
                      <span class="badges">
                        <span v-if="p.tipo_venta === 'formula'" class="badge azul">Rx</span>
                        <span v-if="p.tipo_venta === 'controlado'" class="badge morado">Controlado</span>
                        <span v-if="p.refrigerado" class="badge celeste">Refrigerado</span>
                        <span v-if="!p.activo" class="badge">Inactivo</span>
                      </span>
                    </div>
                  </div>
                </td>
                <td>{{ principios(p) || '—' }}<small v-if="p.forma_farmaceutica" class="sub">{{ p.forma_farmaceutica }}</small></td>
                <td>{{ p.presentaciones.join(' · ') }}</td>
                <td class="num">{{ p.precio != null ? formatMoney(p.precio) : '' }}<span v-if="p.precio == null" class="badge ambar">Sin precio</span></td>
                <td><span class="badge" :class="invima(p)[1]">{{ invima(p)[0] }}</span></td>
              </tr>
            </tbody>
          </table>
          <p v-if="!lista.productos.length" class="vacio">{{ q || filtro ? 'Ningún producto con esos filtros.' : 'Todavía no hay productos. Créalos o impórtalos desde Excel.' }}</p>
        </div>
        <div v-if="lista.siguiente" class="mas"><button class="btn btn-secundario" type="button" @click="cargar(true)">Ver más</button></div>
      </section>

      <aside v-if="ficha" class="tarjeta panel" :aria-label="`Ficha de ${ficha.nombre}`">
        <h2>{{ ficha.nombre }}</h2>
        <p class="muted">{{ [ficha.laboratorio, ficha.producto_maestro_id ? 'datos del catálogo maestro' : null].filter(Boolean).join(' · ') || ficha.categoria }}</p>
        <div class="chips pestanas" role="tablist">
          <button v-for="[clave, nombre] in [['general', 'General'], ['presentaciones', 'Presentaciones'], ['precios', 'Precios'], ['lotes', 'Lotes'], ['documentos', 'Documentos']]"
                  :key="clave" class="chip" :class="{ activo: pestana === clave }" type="button" role="tab" :aria-selected="pestana === clave"
                  @click="pestana = clave">{{ nombre }}</button>
        </div>

        <template v-if="pestana === 'general'">
          <div class="fotos">
            <figure v-for="f in ficha.fotos" :key="f.id" class="foto" :class="{ principal: f.principal }">
              <img :src="mediaUrl(f.miniatura_320)" :alt="f.principal ? 'Foto principal' : 'Foto de la galería'">
              <figcaption v-if="puedeEditar">
                <button v-if="!f.principal" class="enlace" type="button" @click="accionFoto('/catalogo/foto_principal', f)">Principal</button>
                <button class="enlace" type="button" @click="accionFoto('/catalogo/quitar_foto', f)">Quitar</button>
              </figcaption>
            </figure>
            <label v-if="puedeEditar && ficha.fotos.length < 5" class="foto agregar">
              + Foto<input type="file" accept="image/jpeg,image/png,image/webp" class="visually-hidden" :disabled="busy" @change="subirFoto">
            </label>
          </div>
          <p class="etiqueta-seccion">Identificación</p>
          <ul class="lista-datos">
            <li><span>Códigos de barras</span><strong>{{ ficha.presentaciones.reduce((n, p) => n + p.codigos.length, 0) }}</strong></li>
            <li><span>Principio activo</span><strong>{{ principios(ficha) || '—' }}</strong></li>
            <li><span>Forma farmacéutica</span><strong>{{ ficha.forma_farmaceutica || '—' }}</strong></li>
            <li><span>Tipo de venta</span><span class="badge" :class="{ libre: 'verde', formula: 'azul', controlado: 'morado' }[ficha.tipo_venta]">
              {{ { libre: 'Venta libre', formula: 'Con fórmula', controlado: 'Controlado' }[ficha.tipo_venta] }}</span></li>
            <li><span>Categoría</span><strong>{{ ficha.categoria || '—' }}</strong></li>
          </ul>
          <p class="etiqueta-seccion">Inventario</p>
          <ul class="lista-datos">
            <li><span>Venta fraccionada</span><span class="badge" :class="ficha.fraccionable ? 'verde' : ''">
              {{ ficha.fraccionable ? `Sí · unidad mínima ${ficha.unidad_minima}` : 'No' }}</span></li>
            <li v-if="ficha.minimo_u != null"><span>Mínimo / máximo</span>
              <strong>{{ ficha.minimo_u / (ficha.presentacion_compra?.factor || 1) }} / {{ ficha.maximo_u != null ? ficha.maximo_u / (ficha.presentacion_compra?.factor || 1) : '—' }}
                {{ ficha.presentacion_compra?.nombre }}</strong></li>
            <li v-if="ficha.refrigerado"><span>Conservación</span><span class="badge celeste">{{ ficha.temp_min }} a {{ ficha.temp_max }} °C</span></li>
            <li><span>Equivalencias</span>
              <button class="enlace" type="button" @click="verEquivalentes">{{ ficha.equivalentes }} {{ ficha.equivalentes === 1 ? 'producto' : 'productos' }}</button></li>
          </ul>
          <div v-if="equivalentes" class="equivalentes">
            <p class="etiqueta-seccion">Equivalentes (mismo principio, concentración y forma)</p>
            <ul class="lista-datos">
              <li v-for="e in equivalentes.equivalentes" :key="e.id">
                <button class="enlace" type="button" @click="abrir(e.id)">{{ e.nombre }}</button>
                <span>
                  <span v-if="e.origen === 'manual'" class="badge azul">Manual</span>
                  <button v-if="puedeEditar" class="enlace" type="button"
                          @click="reglaEquivalencia(e.id, e.origen === 'manual' ? 'quitar' : 'excluir')">{{ e.origen === 'manual' ? 'Quitar' : 'Excluir' }}</button>
                </span>
              </li>
              <li v-for="e in equivalentes.excluidos" :key="e.id"><span class="tachado">{{ e.nombre }}</span>
                <button v-if="puedeEditar" class="enlace" type="button" @click="reglaEquivalencia(e.id, 'quitar')">Volver a incluir</button></li>
              <li v-if="!equivalentes.equivalentes.length && !equivalentes.excluidos.length"><span>Sin equivalentes.</span></li>
            </ul>
          </div>
          <p v-if="ficha.info_cliente" class="info">{{ ficha.info_cliente }}</p>
        </template>

        <template v-else-if="pestana === 'presentaciones'">
          <ul class="lista-datos">
            <li v-for="p in ficha.presentaciones" :key="p.id" class="presentacion">
              <span><strong>{{ p.nombre }}</strong> · {{ p.factor }} {{ ficha.unidad_minima }}{{ p.factor === 1 ? '' : 's' }}
                <span v-if="p.cerrada" class="badge">Caja cerrada</span><span v-if="p.es_compra" class="badge azul">Compra</span>
                <small class="sub">{{ p.codigos.map((c) => c.codigo).join(', ') || 'Sin código' }}</small></span>
            </li>
          </ul>
        </template>

        <template v-else-if="pestana === 'precios'">
          <ul class="lista-datos">
            <li v-for="p in ficha.presentaciones.filter((x) => x.es_venta)" :key="p.id">
              <span>{{ p.nombre }}</span><strong>{{ p.precio != null ? formatMoney(p.precio) : 'Sin precio' }}</strong></li>
          </ul>
          <p class="muted">Impuesto: {{ opciones?.impuestos.find((i) => i.id === ficha.impuesto_id)?.nombre || 'sin asignar' }} ·
            {{ ficha.precio_incluye_impuesto ? 'incluido en el precio' : 'se suma al precio' }}</p>
          <button v-if="auth.permisos['catalogo.precios'] === 'directo'" class="btn btn-secundario" type="button" @click="abrirPrecios">Cambiar precios</button>
        </template>

        <template v-else-if="pestana === 'lotes'">
          <p v-if="ficha.tipo === 'servicio'" class="muted">Los servicios no tienen inventario.</p>
          <template v-else-if="existencias">
            <ul class="lista-datos">
              <li v-for="s in existencias.vendible_por_sede" :key="s.sede"><span>Para vender en {{ s.sede }}</span><strong>{{ s.cantidad }}</strong></li>
              <li v-if="existencias.costo_promedio != null"><span>Costo promedio por {{ ficha.unidad_minima }}</span><strong>{{ formatMoney(existencias.costo_promedio) }}</strong></li>
            </ul>
            <p class="etiqueta-seccion">Por lote y ubicación (sale primero el que vence antes)</p>
            <ul class="lista-datos">
              <li v-for="e in existencias.existencias" :key="`${e.lote_id}-${e.ubicacion_id}`">
                <span>Lote {{ e.lote }} · {{ e.ubicacion }}<small class="sub">{{ e.vence_en ? `vence ${fechaCorta(e.vence_en)} ${e.vence_en.slice(0, 4)}` : 'sin vencimiento' }}{{ e.sede !== existencias.vendible_por_sede[0]?.sede ? ` · ${e.sede}` : '' }}</small></span>
                <span class="derecha-lote"><strong>{{ e.cantidad }}</strong>
                  <span class="acciones-lote">
                    <button v-if="auth.can('inventario.ajustar')" class="enlace" type="button" @click="operar('ajuste', e)">Ajustar</button>
                    <button v-if="auth.can('inventario.trasladar')" class="enlace" type="button" @click="operar('traslado', e)">Trasladar</button>
                    <button v-if="auth.can('inventario.merma')" class="enlace" type="button" @click="operar('merma', e)">Dar de baja</button>
                  </span>
                  <span class="badge" :class="{ vencido: 'vencido', rojo: 'rojo', ambar: 'ambar', verde: 'verde' }[e.estado]">{{ e.vendible ? { vencido: 'Vencido', rojo: 'Rojo', ambar: 'Ámbar', verde: 'Al día' }[e.estado] : 'No vendible' }}</span></span>
              </li>
              <li v-if="!existencias.existencias.length"><span>Sin existencias.</span></li>
            </ul>
          </template>
        </template>

        <template v-else>
          <ul class="lista-datos">
            <li v-if="ficha.registro_invima"><span>Registro INVIMA</span><strong>{{ ficha.registro_invima }}
              <span class="badge" :class="invima(ficha)[1]">{{ invima(ficha)[0] }}</span></strong></li>
            <li v-for="d in ficha.documentos" :key="d.id">
              <a :href="mediaUrl(d.archivo_url)" target="_blank" rel="noopener">{{ TIPOS_DOC[d.tipo] }}{{ d.vence_en ? ` · vence ${fechaCorta(d.vence_en)}` : '' }}</a>
              <button v-if="puedeEditar" class="enlace" type="button" @click="quitarDocumento(d)">Quitar</button>
            </li>
            <li v-if="!ficha.documentos.length"><span>Sin documentos cargados.</span></li>
          </ul>
          <button v-if="puedeEditar" class="btn btn-secundario" type="button" @click="documento = { tipo: 'registro_invima', vence_en: '', archivo: null }">Agregar documento</button>
        </template>

        <div class="form-actions acciones-ficha">
          <RouterLink v-if="auth.can('inventario.ver') && ficha.tipo !== 'servicio'" :to="{ name: 'kardex', params: { id: ficha.id } }" class="btn btn-secundario">Ver kardex</RouterLink>
          <button class="btn btn-secundario" type="button" @click="imprimirFicha">Imprimir etiquetas</button>
          <button v-if="puedeEditar" class="btn btn-secundario" type="button" @click="ficha.activo ? (inactivar = { motivo: '' }) : confirmarEstado()">
            {{ ficha.activo ? 'Inactivar' : 'Activar' }}</button>
          <button v-if="puedeEditar && ficha.activo" class="btn" type="button" @click="editar = ficha">Editar</button>
        </div>
      </aside>
      <aside v-else class="tarjeta panel vacio-panel"><p class="muted">Elige un producto para ver su ficha.</p></aside>
    </div>

    <ProductoForm v-if="editar && opciones" :ficha="editar === 'nuevo' ? null : editar" :opciones="opciones"
                  :codigo-inicial="editar === 'nuevo' ? codigoNuevo : ''" @cerrar="editar = null; codigoNuevo = ''" @guardado="guardado" @abrir="abrir" />
    <ImportarProductos v-if="importar" @cerrar="importar = false" @importado="cargar()" />
    <ImportarProductos v-if="importarPrecios" base="/importacion_precios" titulo="Importar precios desde Excel" elementos="precios"
                       @cerrar="importarPrecios = false" @importado="cargar(); ficha && abrir(ficha.id)" />
    <EtiquetasImpresion :etiquetas="etiquetas" @impreso="etiquetas = []" />
    <OperacionDialog v-if="operacion" :modo="operacion.modo" :origen="operacion.origen" @cerrar="operacion = null" @hecho="operado" />

    <AppModal :open="!!documento" title="Agregar documento" width="30rem" @close="documento = null">
      <form v-if="documento" @submit.prevent="subirDocumento">
        <div class="form-grid">
          <div class="field"><label for="d-tipo">Tipo</label>
            <select id="d-tipo" v-model="documento.tipo" class="input">
              <option v-for="(nombre, clave) in TIPOS_DOC" :key="clave" :value="clave">{{ nombre }}</option>
            </select></div>
          <div class="field"><label for="d-vence">Vence</label><input id="d-vence" v-model="documento.vence_en" class="input" type="date"></div>
          <div class="field"><label for="d-archivo">Archivo (PDF, JPG o PNG, máximo 5 MB)</label>
            <input id="d-archivo" class="input" type="file" accept="application/pdf,image/jpeg,image/png" required @change="documento.archivo = $event.target.files[0]"></div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="documento = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!inactivar" :title="`Inactivar ${ficha?.nombre}`" width="28rem" @close="inactivar = null">
      <form v-if="inactivar" @submit.prevent="confirmarEstado">
        <p class="muted">Deja de venderse y de aparecer en el catálogo. Su historia (ventas, compras, precios) se conserva.</p>
        <div class="field"><label for="i-motivo">Motivo</label><input id="i-motivo" v-model="inactivar.motivo" class="input" required minlength="3" maxlength="200"></div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="inactivar = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Inactivar</button>
        </div>
      </form>
    </AppModal>

    <AppModal :open="!!precios" :title="`Precios de ${ficha?.nombre}`" width="40rem" @close="precios = null">
      <form v-if="precios" @submit.prevent="guardarPrecios">
        <div class="tabla-envoltura">
          <table class="tabla">
            <thead><tr><th>Presentación</th><th>{{ opciones.listas.find((l) => l.defecto)?.nombre }}</th>
              <th v-for="l in opciones.listas.filter((x) => !x.defecto)" :key="l.id">{{ l.nombre }}</th></tr></thead>
            <tbody>
              <tr v-for="p in precios" :key="p.presentacion_id">
                <td>{{ p.nombre }}</td>
                <td><input v-model="p.precio" class="input" type="number" min="0" step="50" :aria-label="`Precio de ${p.nombre}`"></td>
                <td v-for="l in opciones.listas.filter((x) => !x.defecto)" :key="l.id">
                  <input v-model="p.listas[l.id]" class="input" type="number" min="0" step="50" :aria-label="`Precio de ${p.nombre} en ${l.nombre}`"></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted">Cada cambio queda en el historial de precios.</p>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="precios = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar precios</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.filtros {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.buscador {
  width: min(100%, 340px);
}

.estado {
  min-height: 36px;
  border-radius: var(--radio-pildora);
}

.kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.fila {
  cursor: pointer;
}

.fila:hover td {
  background: var(--superficie-suave);
}

.producto {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.mini {
  flex: none;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  object-fit: cover;
}

.sin-foto {
  display: grid;
  place-items: center;
  background: var(--neutro-fondo);
  color: var(--neutro);
  font: 700 13px var(--fuente-titulo);
}

.sin-foto.etico { background: var(--azul-fondo); color: var(--azul); }
.sin-foto.popular { background: var(--verde-fondo); color: var(--verde); }
.sin-foto.cuidado_personal { background: #EFE6FA; color: #5B2C91; }
.sin-foto.bebe { background: #FFF0E0; color: #8A4300; }

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.num {
  text-align: right;
  white-space: nowrap;
}

.mas {
  padding: 12px;
  text-align: center;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel h2 {
  font-size: 20px;
}

.panel p {
  margin: 0;
}

.pestanas .chip {
  min-height: 32px;
  font-size: 13px;
}

.panel .etiqueta-seccion {
  margin-top: 8px;
}

.fotos {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.foto {
  margin: 0;
  width: 72px;
}

.foto img {
  width: 72px;
  height: 72px;
  border: 1px solid var(--borde);
  border-radius: 8px;
  object-fit: cover;
}

.foto.principal img {
  outline: 2px solid var(--marca);
}

.foto figcaption {
  display: flex;
  flex-direction: column;
  font-size: 11px;
}

.foto.agregar {
  display: grid;
  place-items: center;
  height: 72px;
  border: 1px dashed var(--borde-campo);
  border-radius: 8px;
  color: var(--marca);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.derecha-lote {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
}

.acciones-lote {
  display: flex;
  gap: 8px;
  font-size: 12px;
}

.tachado {
  text-decoration: line-through;
}

.info {
  padding: 10px 12px;
  border-radius: var(--radio-campo);
  background: var(--superficie-suave);
  font-size: 13px;
}

.acciones-ficha {
  margin-top: 8px;
}

.vacio-panel {
  min-height: 10rem;
  display: grid;
  place-items: center;
}
</style>
