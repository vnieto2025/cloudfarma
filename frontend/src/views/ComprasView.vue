<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { leerBase64, postData } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney, formatFechaHora, nuevaClave } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ProductoBuscador from '@/components/ProductoBuscador.vue'
import EtiquetasImpresion from '@/components/EtiquetasImpresion.vue'
import ProveedoresDialog from '@/components/compras/ProveedoresDialog.vue'
import DevolucionProveedorDialog from '@/components/compras/DevolucionProveedorDialog.vue'
import RelacionarFactura from '@/components/compras/RelacionarFactura.vue'
import SugerenciaDialog from '@/components/compras/SugerenciaDialog.vue'

// Compras (modulos/11-04, boceto 14). La factura se digita en una compra en registro que se guarda sola mientras se escribe
// (se puede seguir después o terminarla otra persona); el servidor calcula valores, margen, variación de costo y avisos.
// Al confirmar la recepción la mercancía entra al inventario con su lote y ubicación, y la compra ya no se edita.
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { busy, run, attempt, quiet } = useAction()

const sedeId = ref(auth.usuario?.sedes?.[0]?.id)
const lista = ref(null)
const q = ref('')
const filtro = ref('todas')
const elegida = ref(null)
const borrador = ref(null)
const form = ref(null)
const proveedores = ref([])
const ubicaciones = ref([])
const estadoGuardado = ref('')
const dialogoProveedores = ref(null) // null | { elegir, nuevo }
const devolviendo = ref(false)
const etiquetas = ref([])
const sugerencia = ref(false)
const archivoXml = ref(null)
let espera = null
let claveConfirmar = nuevaClave()

const puedeRegistrar = computed(() => auth.can('compras.registrar'))
const puedePrecios = computed(() => auth.can('catalogo.precios'))
const verCostos = computed(() => auth.can('ver.costos'))
const enRegistro = computed(() => Boolean(route.query.b))
const FILTROS = [['todas', 'Todas'], ['contado', 'Contado'], ['credito', 'Crédito']]

const hoy = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })

function dia(valor) {
  if (!valor) return '—'
  const [y, m, d] = String(valor).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
}

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`
}

// ---------- Lista ----------

async function cargarLista() {
  lista.value = await quiet(() => postData('/compra/list', { sede_id: sedeId.value, ...(q.value.trim() ? { q: q.value.trim() } : {}),
                                                            ...(filtro.value !== 'todas' ? { forma_pago: filtro.value } : {}) }))
  const id = route.query.c || elegida.value?.id || lista.value?.compras[0]?.id
  if (id && !enRegistro.value) await verCompra(id)
}

async function verCompra(id) {
  elegida.value = await quiet(() => postData('/compra/get', { compra_id: id }))
}

let esperaBusqueda
watch(q, () => {
  clearTimeout(esperaBusqueda)
  esperaBusqueda = setTimeout(cargarLista, 300)
})
watch(filtro, cargarLista)

// ---------- Compra en registro ----------

async function cargarAuxiliares() {
  const [p, u] = await Promise.all([quiet(() => postData('/proveedor/list', {})), quiet(() => postData('/ubicacion/list', { sede_id: sedeId.value }))])
  proveedores.value = p || []
  ubicaciones.value = (u?.ubicaciones || []).filter((x) => x.activo && !x.tiene_hijas)
}

function desdeServidor(b) {
  return {
    proveedor_id: b.proveedor?.id || '', factura_numero: b.factura_numero || '', fecha_factura: b.fecha_factura || '', forma_pago: b.forma_pago || 'contado',
    plazo_dias: b.forma_pago === 'credito' ? b.plazo_dias : '', retenciones: b.retenciones || '', observacion: b.observacion || '',
    lineas: b.lineas.map((l) => ({ clave: l.clave, producto_id: l.producto_id, presentacion_id: l.presentacion_id, cantidad: l.cantidad ?? '',
                                   costo: l.costo_factura ?? '', lote: l.lote || '', vence_en: l.vence_en || '', ubicacion_id: l.ubicacion_id || '',
                                   precio_venta: l.precio_cambia ? l.precio_venta : null })),
  }
}

async function abrirBorrador(id) {
  borrador.value = null
  form.value = null
  const b = await quiet(() => postData('/compra/borrador', { borrador_id: id }))
  if (!b) return volverALista()
  if (b.estado !== 'abierto') return volverALista()
  aplicando = true
  borrador.value = b
  form.value = desdeServidor(b)
  claveConfirmar = nuevaClave()
  await nextTick()
  aplicando = false
}

async function nuevaCompra() {
  const b = await attempt(() => postData('/compra/guardar', { sede_id: sedeId.value, datos: { fecha_factura: hoy(), forma_pago: 'contado', lineas: [] } }))
  if (b) router.push({ name: 'compras', query: { b: b.id } })
}

// ---------- Factura electrónica (XML) ----------

async function importarXml(evento) {
  const archivo = evento.target.files?.[0]
  evento.target.value = ''
  if (!archivo) return
  if (archivo.size > 5 * 1024 * 1024) {
    window.alert('El archivo pesa más de 5 MB.')
    return
  }
  const cuerpo = { sede_id: sedeId.value, nombre: archivo.name, archivo: await leerBase64(archivo) }
  let r
  try {
    r = await run(() => postData('/compra/importar_xml', cuerpo))
  } catch (error) {
    const d = error.data || {}
    if (d.codigo === 'en_registro' && d.borrador_id) return router.push({ name: 'compras', query: { b: d.borrador_id } })
    if (d.codigo !== 'proveedor_nuevo' || !d.puede_crear) return
    const p = d.proveedor
    if (!window.confirm(`${p.nombre} (NIT ${p.nit}-${p.dv}) no está entre los proveedores. ¿Crearlo con los datos de la factura e importarla?`)) return
    r = await attempt(() => postData('/compra/importar_xml', { ...cuerpo, crear_proveedor: true }))
  }
  if (r) router.push({ name: 'compras', query: { b: r.id } })
}

async function relacionado(b) {
  aplicando = true
  borrador.value = b
  form.value = desdeServidor(b)
  await nextTick()
  aplicando = false
}

function volverALista() {
  router.push({ name: 'compras' })
}

function datosParaEnviar() {
  const f = form.value
  const limpio = {}
  for (const k of ['proveedor_id', 'factura_numero', 'fecha_factura', 'forma_pago', 'observacion']) if (f[k] !== '' && f[k] != null) limpio[k] = f[k]
  for (const k of ['plazo_dias', 'retenciones']) if (f[k] !== '' && f[k] != null) limpio[k] = Number(f[k])
  if (limpio.forma_pago !== 'credito') delete limpio.plazo_dias
  limpio.lineas = f.lineas.map((l) => {
    const linea = { clave: l.clave, producto_id: l.producto_id }
    for (const k of ['presentacion_id', 'lote', 'vence_en', 'ubicacion_id']) if (l[k]) linea[k] = l[k]
    for (const k of ['cantidad', 'costo', 'precio_venta']) if (l[k] !== '' && l[k] != null) linea[k] = Number(l[k])
    return linea
  })
  return limpio
}

let aplicando = false
let guardandoAhora = null

async function guardar() {
  clearTimeout(espera)
  if (!form.value || !borrador.value) return
  estadoGuardado.value = 'Guardando…'
  const promesa = quiet(() => postData('/compra/guardar', { borrador_id: borrador.value.id, datos: datosParaEnviar() }))
  guardandoAhora = promesa
  const r = await promesa
  if (guardandoAhora === promesa) guardandoAhora = null
  if (!r) {
    estadoGuardado.value = 'Sin guardar'
    return
  }
  borrador.value = r
  estadoGuardado.value = 'Guardado'
  // Lo que el servidor llenó solo (presentación de compra, ubicación predeterminada) pasa al formulario sin pisar lo escrito
  aplicando = true
  for (const l of form.value.lineas) {
    const s = r.lineas.find((x) => x.clave === l.clave)
    if (!s) continue
    if (!l.presentacion_id && s.presentacion_id) l.presentacion_id = s.presentacion_id
    if (!l.ubicacion_id && s.ubicacion_id) l.ubicacion_id = s.ubicacion_id
  }
  await nextTick()
  aplicando = false
}

watch(form, () => {
  if (aplicando || !form.value) return
  estadoGuardado.value = 'Cambios sin guardar'
  clearTimeout(espera)
  espera = setTimeout(guardar, 600)
}, { deep: true })

function info(clave) {
  return borrador.value?.lineas.find((l) => l.clave === clave) || null
}

async function agregar(producto) {
  const existente = form.value.lineas.find((l) => l.producto_id === producto.id && !l.lote)
  const clave = existente?.clave || nuevaClave()
  if (!existente) form.value.lineas.push({ clave, producto_id: producto.id, presentacion_id: '', cantidad: '', costo: '', lote: '', vence_en: '', ubicacion_id: '', precio_venta: null })
  await guardar()
  await nextTick()
  document.getElementById(`cantidad-${clave}`)?.focus()
}

function quitar(linea) {
  form.value.lineas = form.value.lineas.filter((l) => l.clave !== linea.clave)
}

function precioDe(linea) {
  const i = info(linea.clave)
  return linea.precio_venta ?? i?.precio_actual ?? ''
}

function cambiarPrecio(linea, valor) {
  const i = info(linea.clave)
  const numero = valor === '' ? null : Number(valor)
  linea.precio_venta = numero === null || numero === i?.precio_actual ? null : numero
}

function falta(linea, campo) {
  return info(linea.clave)?.faltan.includes(campo)
}

function proveedorElegido(p) {
  if (!proveedores.value.some((x) => x.id === p.id)) proveedores.value = [...proveedores.value, p].sort((a, b) => a.nombre.localeCompare(b.nombre))
  form.value.proveedor_id = p.id
  if (p.plazo_dias && form.value.forma_pago === 'contado') {
    form.value.forma_pago = 'credito'
    form.value.plazo_dias = p.plazo_dias
  }
  dialogoProveedores.value = null
}

function cambioFormaPago() {
  const p = proveedores.value.find((x) => x.id === form.value.proveedor_id)
  form.value.plazo_dias = form.value.forma_pago === 'credito' ? (p?.plazo_dias || 30) : ''
}

async function descartar() {
  if (!window.confirm('¿Descartar esta compra en registro? Nada entra al inventario.')) return
  clearTimeout(espera)
  if (await attempt(() => postData('/compra/descartar', { borrador_id: borrador.value.id }), { success: 'Compra descartada.' })) volverALista()
}

async function confirmar() {
  await guardar()
  if (guardandoAhora) await guardandoAhora
  if (!borrador.value?.puede_confirmar) return
  const r = await attempt(() => postData('/compra/confirmar', { borrador_id: borrador.value.id }, { headers: { 'Idempotency-Key': claveConfirmar } }),
    { success: 'Recepción confirmada: la mercancía entró al inventario.' })
  if (!r) return
  borrador.value = null
  form.value = null
  router.push({ name: 'compras', query: { c: r.compra_id } })
}

// ---------- Compra confirmada ----------

async function imprimirEtiquetas() {
  const lista_ = await quiet(() => postData('/compra/etiquetas', { compra_id: elegida.value.id }))
  if (lista_?.length) etiquetas.value = lista_
}

async function devuelta() {
  devolviendo.value = false
  await verCompra(elegida.value.id)
  await cargarLista()
}

const puedeDevolver = computed(() => auth.can('compras.devolver') && elegida.value?.lineas.some((l) => l.disponible_devolver > 0))

// ---------- Navegación ----------

async function segunRuta() {
  if (route.query.b) {
    await cargarAuxiliares()
    await abrirBorrador(route.query.b)
  } else {
    borrador.value = null
    form.value = null
    if (route.query.c) await verCompra(route.query.c)
    await cargarLista()
    // Desde Reportes → Sugerencia de compra
    if (route.query.sugerido) sugerencia.value = true
  }
}

watch(() => [route.query.b, route.query.c], segunRuta)
onMounted(segunRuta)
onBeforeUnmount(() => {
  if (espera) {
    clearTimeout(espera)
    guardar()
  }
})
</script>

<template>
  <div>
    <PageHeader contexto="Inventario" titulo="Compras" subtitulo="Registra la mercancía con lote, vencimiento y ubicación">
      <template v-if="!enRegistro">
        <select v-if="auth.usuario?.sedes?.length > 1" v-model="sedeId" class="input" aria-label="Sede" @change="cargarLista">
          <option v-for="s in auth.usuario.sedes" :key="s.id" :value="s.id">{{ s.nombre }}</option>
        </select>
        <button class="btn btn-secundario" type="button" @click="dialogoProveedores = { elegir: false }">Proveedores</button>
        <button class="btn btn-secundario" type="button" @click="sugerencia = true">Pedido sugerido</button>
        <template v-if="puedeRegistrar">
          <input ref="archivoXml" class="oculto" type="file" accept=".xml,.zip,text/xml,application/xml,application/zip" aria-label="Archivo XML de la factura"
                 @change="importarXml">
          <button class="btn btn-secundario" type="button" :disabled="busy" @click="archivoXml.click()">Importar XML de factura</button>
        </template>
        <button v-if="puedeRegistrar" class="btn" type="button" :disabled="busy" @click="nuevaCompra">+ Nueva compra</button>
      </template>
      <button v-else class="btn btn-secundario" type="button" @click="volverALista">Volver a compras</button>
    </PageHeader>

    <!-- ===== Compra en registro (boceto 14) ===== -->
    <template v-if="enRegistro">
      <div v-if="borrador?.origen === 'xml'" class="banner">
        <strong>Factura importada desde el XML del proveedor<template v-if="borrador.archivo"> ({{ borrador.archivo }})</template>.</strong>
        Productos, cantidades y costos se llenaron solos. Completa lote, vencimiento y ubicación donde falte.
        <template v-if="borrador.total_xml"> Total de la factura: {{ formatMoney(borrador.total_xml) }}.</template>
        <template v-if="borrador.omitidas?.length"> No se reciben: {{ borrador.omitidas.map((o) => o.descripcion).join(', ') }}.</template>
      </div>
      <RelacionarFactura v-if="borrador?.sin_relacionar?.length" :borrador="borrador" :puede-editar="puedeRegistrar" @actualizado="relacionado" />
      <div v-if="borrador && form" class="registro">
        <section class="tarjeta tarjeta-tabla" aria-label="Compra en registro">
          <div class="cabeza">
            <h2>Compra en registro<template v-if="borrador.proveedor"> · {{ borrador.proveedor.nombre }}</template>
              <template v-if="form.factura_numero"> · factura {{ form.factura_numero }}</template></h2>
            <span class="muted guardado" aria-live="polite">{{ estadoGuardado }}</span>
          </div>
          <div class="tabla-envoltura">
            <table class="tabla tabla-compra">
              <thead>
                <tr><th>Producto</th><th>Llega en</th><th>Lote · vence</th><th>Ubicación</th><th>Costo</th><th>Precio venta</th><th /></tr>
              </thead>
              <tbody>
                <tr v-for="l in form.lineas" :key="l.clave">
                  <td class="producto">
                    <strong>{{ info(l.clave)?.producto || '…' }}</strong>
                    <small v-if="info(l.clave)?.laboratorio" class="sub">{{ info(l.clave).laboratorio }}</small>
                    <small v-if="info(l.clave)?.en_factura" class="sub" :title="info(l.clave).en_factura">En la factura: {{ info(l.clave).en_factura }}</small>
                    <span v-if="info(l.clave)?.tipo_venta === 'formula'" class="badge xs azul">Rx</span>
                    <span v-if="info(l.clave)?.tipo_venta === 'controlado'" class="badge xs morado">Controlado</span>
                    <span v-if="info(l.clave)?.refrigerado" class="badge xs celeste">Refrigerado</span>
                    <small v-for="p in info(l.clave)?.problemas || []" :key="p" class="problema">{{ p }}</small>
                    <small v-for="a in info(l.clave)?.avisos || []" :key="a" class="aviso-linea">{{ a }}</small>
                  </td>
                  <td>
                    <div class="llega">
                      <input :id="`cantidad-${l.clave}`" v-model="l.cantidad" class="input sm num-input" :class="{ falta: falta(l, 'cantidad') }" type="number"
                             min="1" :aria-label="`Cantidad de ${info(l.clave)?.producto || 'producto'}`">
                      <select v-model="l.presentacion_id" class="input sm" :aria-label="`Presentación de ${info(l.clave)?.producto || 'producto'}`">
                        <option v-for="p in info(l.clave)?.presentaciones || []" :key="p.id" :value="p.id">{{ p.nombre }}</option>
                      </select>
                    </div>
                    <small v-if="info(l.clave)?.unidades" class="sub">= {{ info(l.clave).unidades.toLocaleString('es-CO') }} {{ info(l.clave).unidades === 1 ? 'unidad' : 'unidades' }}</small>
                  </td>
                  <td>
                    <template v-if="info(l.clave)?.maneja_lote !== false">
                      <input v-model="l.lote" class="input sm lote" :class="{ falta: falta(l, 'lote') }" maxlength="40"
                             :placeholder="falta(l, 'lote') ? 'Falta lote' : ''" :aria-label="`Lote de ${info(l.clave)?.producto || 'producto'}`">
                      <input v-model="l.vence_en" class="input sm fecha" :class="{ falta: falta(l, 'vence') }" type="date"
                             :aria-label="`Vencimiento de ${info(l.clave)?.producto || 'producto'}`">
                    </template>
                    <span v-else class="muted">No maneja lote</span>
                  </td>
                  <td>
                    <select v-model="l.ubicacion_id" class="input sm ubicacion" :class="{ falta: falta(l, 'ubicacion') }"
                            :aria-label="`Ubicación de ${info(l.clave)?.producto || 'producto'}`">
                      <option value="" disabled>Elegir…</option>
                      <option v-for="u in ubicaciones" :key="u.id" :value="u.id" :title="u.codigo">{{ u.nombre }}</option>
                    </select>
                  </td>
                  <td>
                    <input v-model="l.costo" class="input sm dinero" :class="{ falta: falta(l, 'costo') }" type="number" min="0"
                           :aria-label="`Costo por ${info(l.clave)?.presentacion || 'presentación'} de ${info(l.clave)?.producto || 'producto'}`">
                    <small class="sub">por {{ (info(l.clave)?.presentacion || '').toLowerCase() || 'presentación' }}</small>
                    <small v-if="info(l.clave)?.variacion_costo != null && info(l.clave).variacion_costo !== 0" class="sub"
                           :class="info(l.clave).variacion_costo > 0 ? 'sube' : 'baja'">
                      {{ info(l.clave).variacion_costo > 0 ? '▲' : '▼' }} {{ Math.abs(info(l.clave).variacion_costo).toLocaleString('es-CO') }} % vs. {{ info(l.clave).costo_referencia === 'promedio' ? 'costo actual' : 'última' }}</small>
                  </td>
                  <td>
                    <input v-if="info(l.clave)?.precio_actual != null" :value="precioDe(l)" class="input sm dinero" type="number" min="0"
                           :disabled="!puedePrecios" :class="{ cambia: info(l.clave)?.precio_cambia }"
                           :aria-label="`Precio de venta de ${info(l.clave)?.producto || 'producto'}`" @input="cambiarPrecio(l, $event.target.value)">
                    <span v-else class="muted">No se vende así</span>
                    <small v-if="info(l.clave)?.margen != null" class="sub">Margen {{ info(l.clave).margen.toLocaleString('es-CO') }} %</small>
                  </td>
                  <td><button class="quitar" type="button" :aria-label="`Quitar ${info(l.clave)?.producto || 'producto'}`" @click="quitar(l)">×</button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="agregar">
            <ProductoBuscador id="compra-producto" etiqueta="Agregar producto de la factura" @elegido="agregar" />
          </div>
        </section>

        <aside class="tarjeta resumen" aria-labelledby="t-resumen">
          <h2 id="t-resumen">Resumen de la compra</h2>
          <div class="field">
            <label for="c-proveedor">Proveedor</label>
            <div class="con-boton">
              <select id="c-proveedor" v-model="form.proveedor_id" class="input">
                <option value="" disabled>Elegir proveedor…</option>
                <option v-for="p in proveedores" :key="p.id" :value="p.id">{{ p.nombre }}</option>
              </select>
              <button v-if="auth.can('proveedores.editar')" class="btn btn-secundario sm" type="button"
                      @click="dialogoProveedores = { elegir: true, nuevo: true }">Nuevo</button>
            </div>
          </div>
          <div class="dos">
            <div class="field"><label for="c-factura">Factura</label>
              <input id="c-factura" v-model="form.factura_numero" class="input" maxlength="40" autocomplete="off"></div>
            <div class="field"><label for="c-fecha">Fecha de la factura</label>
              <input id="c-fecha" v-model="form.fecha_factura" class="input" type="date" :max="hoy()"></div>
          </div>
          <div class="dos">
            <div class="field"><label for="c-pago">Forma de pago</label>
              <select id="c-pago" v-model="form.forma_pago" class="input" @change="cambioFormaPago">
                <option value="contado">Contado</option>
                <option value="credito">Crédito</option>
              </select></div>
            <div v-if="form.forma_pago === 'credito'" class="field"><label for="c-plazo">Plazo (días)</label>
              <input id="c-plazo" v-model="form.plazo_dias" class="input" type="number" min="0" max="365"></div>
          </div>
          <ul class="lista-datos">
            <li v-if="borrador.vence_en"><span>Vence</span><strong>{{ dia(borrador.vence_en) }}</strong></li>
          </ul>
          <p class="etiqueta-seccion">Valores</p>
          <ul class="lista-datos">
            <li><span>Subtotal</span><strong>{{ formatMoney(borrador.totales.subtotal) }}</strong></li>
            <li><span>IVA</span><strong>{{ formatMoney(borrador.totales.impuestos) }}</strong></li>
            <li><span>Total</span><strong>{{ formatMoney(borrador.totales.total) }}</strong></li>
            <li><label for="c-ret">Retenciones de la factura</label>
              <input id="c-ret" v-model="form.retenciones" class="input sm dinero" type="number" min="0" placeholder="0"></li>
            <li v-if="borrador.totales.retenciones"><span>A pagar</span><strong>{{ formatMoney(borrador.totales.a_pagar) }}</strong></li>
          </ul>
          <template v-if="borrador.avisos.length">
            <p class="etiqueta-seccion">Avisos</p>
            <ul class="lista-datos avisos">
              <li v-for="(a, i) in borrador.avisos" :key="i">
                <span>{{ a.texto }}</span>
                <span class="badge" :class="a.nivel === 'info' ? 'azul' : a.nivel === 'aviso' ? 'ambar' : 'ambar'">{{ a.accion }}</span>
              </li>
            </ul>
          </template>
          <div class="acciones">
            <button v-if="puedeRegistrar" class="btn" type="button" :disabled="busy || !borrador.puede_confirmar" :aria-busy="busy" @click="confirmar">
              Confirmar recepción</button>
            <button v-if="puedeRegistrar" class="enlace" type="button" @click="descartar">Descartar compra</button>
          </div>
          <p v-if="!borrador.puede_confirmar && borrador.lineas.length" class="muted">Completa lo que dicen los avisos para confirmar.</p>
        </aside>
      </div>
      <p v-else class="vacio">Cargando la compra…</p>
    </template>

    <!-- ===== Lista de compras ===== -->
    <template v-else>
      <section v-if="lista?.borradores.length" class="tarjeta en-registro" aria-labelledby="t-borradores">
        <h2 id="t-borradores">Compras en registro</h2>
        <ul class="lista-datos">
          <li v-for="b in lista.borradores" :key="b.id">
            <span>{{ b.proveedor || 'Sin proveedor' }}{{ b.factura_numero ? ` · factura ${b.factura_numero}` : '' }} ·
              {{ plural(b.lineas, 'producto', 'productos') }} · {{ b.usuario }}, {{ formatFechaHora(b.actualizado_en) }}</span>
            <button class="btn btn-secundario sm" type="button" @click="router.push({ name: 'compras', query: { b: b.id } })">
              {{ puedeRegistrar ? 'Continuar' : 'Ver' }}</button>
          </li>
        </ul>
      </section>

      <div class="filtros">
        <input v-model="q" class="input buscador" type="search" aria-label="Buscar compras" placeholder="Proveedor o número de factura">
        <div class="chips" role="group" aria-label="Forma de pago">
          <button v-for="[valor, nombre] in FILTROS" :key="valor" class="chip" :class="{ activo: filtro === valor }" type="button"
                  :aria-pressed="filtro === valor" @click="filtro = valor">{{ nombre }}</button>
        </div>
      </div>

      <div class="dos-tercios">
        <section class="tarjeta tarjeta-tabla" aria-label="Compras recibidas">
          <div class="tabla-envoltura">
            <table v-if="lista?.compras.length" class="tabla">
              <thead><tr><th>Recibida</th><th>Proveedor · factura</th><th>Pago</th><th class="num">Total</th><th class="num">Devuelto</th></tr></thead>
              <tbody>
                <tr v-for="c in lista.compras" :key="c.id" :class="{ seleccionada: elegida?.id === c.id }" tabindex="0"
                    @click="router.replace({ name: 'compras', query: { c: c.id } })" @keydown.enter="router.replace({ name: 'compras', query: { c: c.id } })">
                  <td class="nowrap">{{ formatFechaHora(c.recibida_en) }}</td>
                  <td><strong>{{ c.proveedor }}</strong><small class="sub">Factura {{ c.factura_numero }} · {{ plural(c.lineas, 'producto', 'productos') }}</small></td>
                  <td>
                    <span v-if="c.forma_pago === 'contado'" class="badge">Contado</span>
                    <span v-else class="badge" :class="c.vencida ? 'rojo' : 'azul'">Crédito · vence {{ dia(c.vence_en) }}</span>
                  </td>
                  <td class="num">{{ formatMoney(c.total) }}</td>
                  <td class="num">{{ c.devuelto ? formatMoney(c.devuelto) : '—' }}</td>
                </tr>
              </tbody>
            </table>
            <p v-else class="vacio">{{ !lista ? 'Cargando…' : q || filtro !== 'todas' ? 'Ninguna compra con esos filtros.' : 'Todavía no hay compras. Registra la primera con «+ Nueva compra».' }}</p>
          </div>
        </section>

        <aside v-if="elegida" class="tarjeta detalle" aria-labelledby="t-compra">
          <h2 id="t-compra">{{ elegida.proveedor.nombre }} · factura {{ elegida.factura_numero }}</h2>
          <p class="muted">Recibida {{ formatFechaHora(elegida.recibida_en) }} por {{ elegida.usuario }} · NIT {{ elegida.proveedor.nit }}</p>
          <ul class="lista-datos">
            <li><span>Fecha de la factura</span><strong>{{ dia(elegida.fecha_factura) }}</strong></li>
            <li><span>Forma de pago</span><strong>{{ elegida.forma_pago === 'credito' ? `Crédito ${elegida.plazo_dias} días` : 'Contado' }}</strong></li>
            <li v-if="elegida.vence_en"><span>Vence</span><strong>{{ dia(elegida.vence_en) }}</strong></li>
            <li><span>Subtotal</span><strong>{{ formatMoney(elegida.totales.subtotal) }}</strong></li>
            <li><span>IVA</span><strong>{{ formatMoney(elegida.totales.impuestos) }}</strong></li>
            <li v-if="elegida.totales.retenciones"><span>Retenciones</span><strong>{{ formatMoney(elegida.totales.retenciones) }}</strong></li>
            <li><span>Total</span><strong>{{ formatMoney(elegida.totales.total) }}</strong></li>
            <li v-if="elegida.totales.devuelto"><span>Devuelto al proveedor</span><strong>{{ formatMoney(elegida.totales.devuelto) }}</strong></li>
          </ul>
          <p class="etiqueta-seccion">Lo recibido</p>
          <ul class="lista-datos recibido">
            <li v-for="l in elegida.lineas" :key="l.id">
              <span><strong>{{ l.producto }}</strong>
                <small class="sub">{{ l.cantidad }} × {{ l.presentacion }} · {{ l.lote ? `lote ${l.lote} · vence ${dia(l.vence_en)}` : 'sin lote' }} · {{ l.ubicacion }}</small>
                <small v-if="l.devuelto" class="sub">Devueltas {{ l.devuelto }} u</small></span>
              <span class="nowrap">{{ formatMoney(l.subtotal + l.impuesto_valor) }}</span>
            </li>
          </ul>
          <template v-if="elegida.devoluciones.length">
            <p class="etiqueta-seccion">Devoluciones al proveedor</p>
            <ul class="lista-datos">
              <li v-for="d in elegida.devoluciones" :key="d.id"><span>{{ formatFechaHora(d.fecha) }} · {{ d.motivo }}{{ d.observacion ? `: ${d.observacion}` : '' }}</span>
                <strong>{{ formatMoney(d.total) }}</strong></li>
            </ul>
          </template>
          <div class="acciones">
            <button class="btn btn-secundario" type="button" @click="imprimirEtiquetas">Imprimir etiquetas de lo recibido</button>
            <button v-if="puedeDevolver" class="btn btn-secundario" type="button" @click="devolviendo = true">Devolver al proveedor</button>
          </div>
          <p v-if="!verCostos" class="muted">Los costos y márgenes los ven solo los roles con permiso.</p>
        </aside>
      </div>
    </template>

    <ProveedoresDialog v-if="dialogoProveedores" :elegir="dialogoProveedores.elegir" :nuevo="dialogoProveedores.nuevo"
                       @cerrar="dialogoProveedores = null" @elegido="proveedorElegido" @cambio="cargarAuxiliares" />
    <SugerenciaDialog v-if="sugerencia" :sede-id="sedeId" @cerrar="sugerencia = false" />
    <DevolucionProveedorDialog v-if="devolviendo && elegida" :compra="elegida" @cerrar="devolviendo = false" @hecho="devuelta" />
    <EtiquetasImpresion :etiquetas="etiquetas" @impreso="etiquetas = []" />
  </div>
</template>

<style scoped>
.oculto {
  display: none;
}

.banner {
  margin-bottom: 16px;
  padding: 14px 18px;
  border: 1px solid #BFE3D6;
  border-radius: var(--radio-tarjeta, 14px);
  background: var(--verde-fondo);
  color: var(--texto);
  font-size: 14px;
}

.banner strong {
  color: var(--marca);
}

.registro {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 16px;
  align-items: start;
}

.cabeza h2 {
  margin: 0;
  font: 600 17px var(--fuente-titulo);
}

.guardado {
  font-size: 12px;
}

.tabla-compra td {
  vertical-align: top;
}

.producto {
  min-width: 9rem;
}

.producto .badge {
  margin: 4px 4px 0 0;
}

.sub {
  display: block;
  color: var(--texto-apagado);
  font-size: 12px;
}

.sub.sube {
  color: var(--ambar);
}

.sub.baja {
  color: var(--verde);
}

.problema {
  display: block;
  margin-top: 4px;
  color: var(--rojo);
  font-size: 12px;
}

.aviso-linea {
  display: block;
  margin-top: 4px;
  color: var(--ambar);
  font-size: 12px;
}

.sm {
  height: 34px;
  padding: 4px 6px;
  font-size: 13px;
}

.tabla-compra th,
.tabla-compra td {
  padding-right: 6px;
  padding-left: 6px;
}

.tabla-compra th:first-child,
.tabla-compra td:first-child {
  padding-left: 18px;
}

.llega {
  display: flex;
  gap: 4px;
}

.num-input {
  width: 3.4rem;
}

.lote,
.fecha {
  display: block;
  width: 8.2rem;
}

.lote {
  margin-bottom: 4px;
}

.ubicacion {
  width: 8rem;
}

.dinero {
  width: 5.2rem;
}

.falta {
  border-color: var(--ambar);
  background: var(--ambar-fondo);
}

.cambia {
  border-color: var(--marca);
  font-weight: 600;
}

.quitar {
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--texto-apagado);
  font-size: 20px;
  cursor: pointer;
}

.quitar:hover {
  background: var(--rojo-fondo);
  color: var(--rojo);
}

.agregar {
  padding: 14px 18px 18px;
  border-top: 1px solid var(--divisor);
}

.resumen,
.detalle {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.resumen h2,
.detalle h2,
.en-registro h2 {
  margin: 0;
  font: 600 18px var(--fuente-titulo);
}

.dos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.con-boton {
  display: flex;
  gap: 8px;
}

.con-boton .input {
  flex: 1;
  min-width: 0;
}

.dos .input {
  width: 100%;
  min-width: 0;
}

.btn.sm {
  min-height: 0;
  height: 40px;
  padding: 0 12px;
}

.lista-datos li label {
  color: var(--texto-secundario);
}

.avisos li span:first-child {
  color: var(--texto);
}

.recibido li {
  align-items: flex-start;
}

.acciones {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
}

.en-registro {
  margin-bottom: 16px;
}

.filtros {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.buscador {
  width: min(100%, 340px);
}

.num {
  text-align: right;
  white-space: nowrap;
}

.nowrap {
  white-space: nowrap;
}

.tabla tbody tr[tabindex] {
  cursor: pointer;
}

@media (max-width: 1280px) {
  .registro {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
