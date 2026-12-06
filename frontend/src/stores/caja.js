import { ref, computed, watch } from 'vue'
import { defineStore } from 'pinia'
import { post, postData, ApiError } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { calcularLinea, totales as sumarTotales, elegirTipoDocumento, NOMBRES_DOCUMENTO } from '@/utils/precios'
import { crearIndice, buscar as buscarEnIndice, leerPrefijo, presentacionDePrefijo, presentacionPorDefecto } from '@/utils/busqueda'
import { simularCarrito, totalVendible, formatoExistencia, factorMostrar } from '@/utils/existencias'
import { pareceGs1, analizarGs1 } from '@/utils/gs1'
import { formatMoney } from '@/utils/format'

// Estado de la pantalla de caja (09-caja, F2-01). El borrador vive en el navegador y se respalda en el servidor como
// "venta abierta" para recuperarlo si se cierra la pestaña; solo /venta/finalizar mueve inventario y dinero.
export const useCajaStore = defineStore('caja', () => {
  const auth = useAuthStore()
  const contexto = ref(null)
  const productos = ref([])
  const indice = ref({ porCodigo: new Map(), entradas: [] })
  const porId = computed(() => new Map(productos.value.map((p) => [p.id, p])))
  const cargando = ref(false)
  const catalogoEn = ref(null)

  const ventaId = ref(crypto.randomUUID())
  const lineas = ref([]) // { key, producto_id, presentacion_id, cantidad, lote_id, elegido }
  const seleccion = ref(-1)
  const listaId = ref(null)
  const vendedorId = ref(null)
  const pideFactura = ref(false)
  const resaltada = ref(null)
  const errorLinea = ref({}) // key → mensaje del servidor (p. ej. otra caja vendió la última unidad)
  const agotado = ref(null) // aviso de agotado con equivalentes (09-caja §9.3)
  const ultimaVenta = ref(null)

  // ---------- Carga ----------

  async function cargar() {
    cargando.value = true
    try {
      const [ctx, cat] = await Promise.all([postData('/caja/contexto'), postData('/caja/catalogo')])
      contexto.value = ctx
      recibirCatalogo(cat)
      listaId.value ??= ctx.listas.find((l) => l.defecto)?.id || ctx.listas[0]?.id || null
      vendedorId.value ??= ctx.usuario.id
      // Borrador que quedó de una pestaña cerrada: se recupera tal cual (F2-01 §0.1)
      if (ctx.borrador && !lineas.value.length) restaurar(ctx.borrador.id, ctx.borrador.carrito)
    } finally {
      cargando.value = false
    }
  }

  async function recargarContexto() {
    contexto.value = await postData('/caja/contexto')
  }

  async function recargarCatalogo() {
    recibirCatalogo(await postData('/caja/catalogo'))
  }

  function recibirCatalogo(cat) {
    productos.value = cat.productos
    indice.value = crearIndice(cat.productos)
    catalogoEn.value = cat.generado_en
  }

  // ---------- Precios y simulación ----------

  const listaDefecto = computed(() => contexto.value?.listas.find((l) => l.id === listaId.value)?.defecto !== false)

  function precioDe(presentacion) {
    if (!listaDefecto.value && presentacion.precios?.[listaId.value] != null) return presentacion.precios[listaId.value]
    return presentacion.precio
  }

  const detalle = computed(() => {
    const modo = contexto.value?.parametros.precio_cantidades_mixtas || 'optimizar'
    const base = []
    for (const l of lineas.value) {
      const producto = porId.value.get(l.producto_id)
      const presentacion = producto?.presentaciones.find((p) => p.id === l.presentacion_id)
      if (!producto || !presentacion) continue
      base.push({ ...l, producto, presentacion })
    }
    const sim = simularCarrito(base)
    return base.map((l, i) => {
      const precio = precioDe(l.presentacion)
      let calculo = null
      let error = null
      if (precio == null) {
        error = 'Sin precio: defínelo en Productos.'
      } else {
        const opciones = l.producto.presentaciones.filter((p) => precioDe(p) != null).map((p) => [p.factor, precioDe(p)])
        const imp = l.producto.impuesto
        calculo = calcularLinea(l.cantidad, l.presentacion.factor, precio, opciones, modo, null, imp?.porcentaje_bp || 0,
          l.producto.incluye_impuesto, imp?.valor_fijo || null)
      }
      const s = sim[i]
      return {
        ...l, ...s, calculo, error: error || errorLinea.value[l.key] || null,
        total: calculo?.total ?? 0,
        quedanTexto: s.quedan == null ? null : formatoExistencia(s.quedan, factorMostrar(l.producto)),
      }
    })
  })

  const totales = computed(() => sumarTotales(detalle.value.filter((l) => l.calculo).map((l) => ({ ...l.calculo, cantidad: l.cantidad }))))

  const documento = computed(() => {
    const f = contexto.value?.facturacion
    if (!f) return null
    const tipo = elegirTipoDocumento(f.modo, totales.value.total, f.uvt, f.tope_pos_uvt, pideFactura.value)
    return { tipo, nombre: NOMBRES_DOCUMENTO[tipo], modo: f.modo, tope: f.tope_pos }
  })

  const turnoListo = computed(() => Boolean(contexto.value?.turno?.en_esta_caja))
  const puedeVender = computed(() => Boolean(contexto.value?.terminal.autorizada && contexto.value?.caja && turnoListo.value))
  const conFormula = computed(() => detalle.value.filter((l) => l.producto.tipo_venta === 'formula').length)
  const conControlado = computed(() => detalle.value.filter((l) => l.producto.tipo_venta === 'controlado').length)

  // ---------- Agregar ----------

  function resaltar(key) {
    resaltada.value = key
    setTimeout(() => { if (resaltada.value === key) resaltada.value = null }, 700)
  }

  function unidadesEnCarrito(productoId, salvoKey = null) {
    return detalle.value.filter((l) => l.producto_id === productoId && l.key !== salvoKey).reduce((s, l) => s + l.cantidad * l.presentacion.factor, 0)
  }

  /*
    Agrega una presentación. Si la línea seleccionada (o la última) es del mismo producto, presentación y lote, suma
    (agrupar escaneos repetidos, F2-01 §2.1.5). Devuelve { ok, mensaje }.
  */
  function agregar(producto, presentacion, cantidad = 1, { lote_id = null } = {}) {
    errorLinea.value = {}
    if (producto.tipo !== 'servicio') {
      const disponible = totalVendible(producto) - unidadesEnCarrito(producto.id)
      if (disponible <= 0 && !unidadesEnCarrito(producto.id)) {
        agotado.value = { producto }
        return { ok: false, mensaje: `${producto.nombre} está agotado.` }
      }
      if (cantidad * presentacion.factor > disponible) {
        return { ok: false, mensaje: `Solo hay ${formatoExistencia(Math.max(0, disponible), factorMostrar(producto))} de ${producto.nombre}.` }
      }
    }
    agotado.value = null
    const candidata = lineas.value[seleccion.value] ?? lineas.value.at(-1)
    if (candidata && candidata.producto_id === producto.id && candidata.presentacion_id === presentacion.id && (candidata.lote_id || null) === lote_id) {
      candidata.cantidad += cantidad
      seleccion.value = lineas.value.indexOf(candidata)
      resaltar(candidata.key)
      return { ok: true }
    }
    const key = crypto.randomUUID()
    lineas.value.push({ key, producto_id: producto.id, presentacion_id: presentacion.id, cantidad, lote_id, elegido: Boolean(lote_id) })
    seleccion.value = lineas.value.length - 1
    resaltar(key)
    return { ok: true }
  }

  // Escaneo o Enter en el buscador con un código exacto. texto: lo que hay en el buscador (para leer el prefijo)
  function escanear(codigo, texto = '', cantidadCampo = 1) {
    // El prefijo solo se lee de lo escrito antes del código en el buscador (un código nunca se interpreta como prefijo)
    const prefijo = texto && texto !== codigo ? leerPrefijo(texto) : { cantidad: null, tipo: null, resto: codigo }
    if (!prefijo.cantidad && cantidadCampo > 1) prefijo.cantidad = cantidadCampo
    let limpio = (prefijo.resto || codigo).trim()
    let lote = null
    if (pareceGs1(limpio)) {
      const gs1 = analizarGs1(limpio)
      if (gs1) {
        limpio = gs1.ean13
        lote = gs1.lote
      }
    }
    const hallado = indice.value.porCodigo.get(limpio) || indice.value.porCodigo.get(limpio.replace(/^0+/, ''))
    if (!hallado) return { ok: false, mensaje: `El código ${limpio} no está en el catálogo de la sede.`, noEncontrado: limpio }
    return agregarConPrefijo(hallado.producto, hallado.presentacion, prefijo, lote)
  }

  function agregarConPrefijo(producto, presentacion, prefijo, numeroLote = null) {
    let pres = presentacion || presentacionPorDefecto(producto)
    let cantidad = prefijo.cantidad || 1
    if (prefijo.tipo && prefijo.tipo !== '*') {
      const otra = presentacionDePrefijo(producto, prefijo.tipo)
      if (!otra) {
        const nombres = { u: 'unidad suelta', b: 'blíster', c: 'caja' }
        return { ok: false, mensaje: `${producto.nombre} no se vende por ${nombres[prefijo.tipo]}.` }
      }
      pres = otra
    }
    // DataMatrix con lote: se descuenta exactamente ese lote si está a la venta (F2-01 §2.1.6)
    let loteId = null
    if (numeroLote) {
      loteId = producto.existencias.find((e) => e.lote === numeroLote)?.lote_id || null
    }
    return agregar(producto, pres, cantidad, { lote_id: loteId })
  }

  function buscar(texto) {
    const { resto } = leerPrefijo(texto)
    return resto.length >= 2 ? buscarEnIndice(indice.value, resto) : []
  }

  // ---------- Editar líneas ----------

  function cambiarCantidad(i, nueva) {
    const l = lineas.value[i]
    if (!l) return { ok: false }
    if (nueva <= 0) return quitar(i)
    const producto = porId.value.get(l.producto_id)
    const pres = producto.presentaciones.find((p) => p.id === l.presentacion_id)
    if (producto.tipo !== 'servicio' && nueva > l.cantidad) {
      const disponible = totalVendible(producto) - unidadesEnCarrito(producto.id, l.key)
      if (nueva * pres.factor > disponible) {
        return { ok: false, mensaje: `Solo hay ${formatoExistencia(Math.max(0, disponible), factorMostrar(producto))} de ${producto.nombre}.` }
      }
    }
    l.cantidad = nueva
    delete errorLinea.value[l.key]
    return { ok: true }
  }

  function cambiarPresentacion(i, presentacionId) {
    const l = lineas.value[i]
    if (!l || l.presentacion_id === presentacionId) return { ok: true }
    const producto = porId.value.get(l.producto_id)
    const pres = producto.presentaciones.find((p) => p.id === presentacionId)
    const disponible = totalVendible(producto) - unidadesEnCarrito(producto.id, l.key)
    if (producto.tipo !== 'servicio' && l.cantidad * pres.factor > disponible) {
      return { ok: false, mensaje: `Solo hay ${formatoExistencia(Math.max(0, disponible), factorMostrar(producto))} de ${producto.nombre}.` }
    }
    l.presentacion_id = presentacionId
    return { ok: true }
  }

  function elegirLote(i, loteId) {
    const l = lineas.value[i]
    if (!l) return
    l.lote_id = loteId
    l.elegido = Boolean(loteId)
  }

  function quitar(i) {
    lineas.value.splice(i, 1)
    seleccion.value = Math.min(seleccion.value, lineas.value.length - 1)
    return { ok: true }
  }

  function limpiar() {
    ventaId.value = crypto.randomUUID()
    lineas.value = []
    seleccion.value = -1
    pideFactura.value = false
    errorLinea.value = {}
    agotado.value = null
    vendedorId.value = contexto.value?.usuario.id || null
    listaId.value = contexto.value?.listas.find((l) => l.defecto)?.id || null
  }

  function restaurar(id, carrito) {
    ventaId.value = id
    lineas.value = (carrito?.lineas || []).filter((l) => porId.value.has(l.producto_id)).map((l) => ({ ...l, key: l.key || crypto.randomUUID() }))
    listaId.value = carrito?.lista_precios_id || listaId.value
    vendedorId.value = carrito?.vendedor_id || vendedorId.value
    pideFactura.value = Boolean(carrito?.pide_factura)
    seleccion.value = lineas.value.length - 1
  }

  function carrito() {
    return {
      lineas: lineas.value.map(({ key, producto_id, presentacion_id, cantidad, lote_id, elegido }) => ({ key, producto_id, presentacion_id, cantidad, lote_id, elegido })),
      total: totales.value.total, lista_precios_id: listaId.value, vendedor_id: vendedorId.value, pide_factura: pideFactura.value,
    }
  }

  // ---------- Respaldo del borrador en el servidor ----------

  let temporizador = null
  let ultimoRespaldo = ''
  function programarRespaldo() {
    clearTimeout(temporizador)
    temporizador = setTimeout(respaldar, 1500)
  }

  async function respaldar() {
    if (!contexto.value?.terminal.autorizada || !contexto.value?.caja) return
    const cuerpo = { venta_id: ventaId.value, estado: 'borrador', carrito: carrito() }
    const firma = JSON.stringify(cuerpo)
    if (firma === ultimoRespaldo || (!lineas.value.length && !ultimoRespaldo)) return
    try {
      await post('/venta/guardar_abierta', cuerpo)
      ultimoRespaldo = firma
    } catch {
      // Sin conexión: el borrador sigue en pantalla; se intenta de nuevo con el próximo cambio
    }
  }

  watch([lineas, listaId, vendedorId, pideFactura], programarRespaldo, { deep: true })

  // ---------- Ventas en espera (F6, F2-01 §6) ----------

  async function ponerEnEspera(nombre) {
    clearTimeout(temporizador)
    await postData('/venta/guardar_abierta', { venta_id: ventaId.value, estado: 'en_espera', nombre: nombre || null, carrito: carrito() })
    ultimoRespaldo = ''
    limpiar()
    await recargarContexto()
    return true
  }

  async function enEspera() {
    return postData('/venta/abiertas', { estado: 'en_espera' })
  }

  async function retomar(venta) {
    const r = await postData('/venta/retomar', { venta_id: venta.id })
    restaurar(r.id, r.carrito)
    await recargarContexto()
    // No reservan inventario: al retomar se revisa la existencia (F2-01 §6.4)
    return detalle.value.filter((l) => l.faltan > 0).map((l) => l.producto.nombre)
  }

  async function descartar(venta, motivo) {
    await postData('/venta/descartar', { venta_id: venta.id, motivo: motivo || null })
    await recargarContexto()
    return true
  }

  // ---------- Cobro ----------

  let claveCobro = null
  let cuerpoCobro = ''

  async function finalizar({ pagos, canal, destino }) {
    const cuerpo = {
      venta_id: ventaId.value,
      lineas: lineas.value.map((l) => ({ presentacion_id: l.presentacion_id, cantidad: l.cantidad, ...(l.lote_id ? { lote_id: l.lote_id } : {}) })),
      lista_precios_id: listaId.value, total_esperado: totales.value.total, pagos, pide_factura: pideFactura.value,
      vendedor_id: vendedorId.value, comprobante: { canal, ...(destino ? { destino } : {}) },
    }
    // Misma venta reintentada (doble clic, red caída) = misma llave: el servidor no la registra dos veces
    const firma = JSON.stringify(cuerpo)
    if (firma !== cuerpoCobro) {
      claveCobro = crypto.randomUUID()
      cuerpoCobro = firma
    }
    try {
      const { data } = await post('/venta/finalizar', cuerpo, { headers: { 'Idempotency-Key': claveCobro }, entidad: 'venta', entidadId: ventaId.value })
      clearTimeout(temporizador)
      ultimoRespaldo = ''
      ultimaVenta.value = data
      limpiar()
      claveCobro = null
      cuerpoCobro = ''
      // Las existencias cambiaron: el catálogo se refresca sin frenar la caja
      recargarCatalogo().catch(() => {})
      return data
    } catch (error) {
      if (error instanceof ApiError && error.status !== 0) {
        claveCobro = null
        cuerpoCobro = ''
      }
      if (error.data?.codigo === 'precios_cambiaron') {
        await recargarCatalogo().catch(() => {})
      }
      if (error.data?.linea) {
        const l = lineas.value[error.data.linea - 1]
        if (l) {
          errorLinea.value = { [l.key]: error.message.replace(/^Línea \d+: /, '') }
          seleccion.value = error.data.linea - 1
        }
        await recargarCatalogo().catch(() => {})
      }
      if (error.data?.codigo === 'sin_turno' || error.data?.codigo === 'turno_otra_caja') {
        await recargarContexto().catch(() => {})
      }
      throw error
    }
  }

  async function comprobante(ventaIdBuscada) {
    return postData('/venta/comprobante', { venta_id: ventaIdBuscada })
  }

  async function ultimo() {
    return postData('/venta/ultima')
  }

  // ---------- Turno y efectivo ----------

  async function abrirTurno(base, nota) {
    await postData('/turno/abrir', { base, nota: nota || null })
    await recargarContexto()
    return true
  }

  async function movimiento(tipo, valor, motivo) {
    return postData('/turno/movimiento', { tipo, valor: valor ?? null, motivo })
  }

  return {
    contexto, productos, porId, indice, cargando, catalogoEn, ventaId, lineas, seleccion, listaId, vendedorId, pideFactura, resaltada,
    agotado, ultimaVenta, detalle, totales, documento, turnoListo, puedeVender, conFormula, conControlado,
    cargar, recargarContexto, recargarCatalogo, precioDe, agregar, escanear, agregarConPrefijo, buscar, cambiarCantidad,
    cambiarPresentacion, elegirLote, quitar, limpiar, respaldar, ponerEnEspera, enEspera, retomar, descartar, finalizar, comprobante,
    ultimo, abrirTurno, movimiento, auth, formatMoney,
  }
})
