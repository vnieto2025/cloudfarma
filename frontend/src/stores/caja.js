import { ref, computed, watch, nextTick } from 'vue'
import { defineStore } from 'pinia'
import { post, postData, ApiError } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { calcularLinea, totales as sumarTotales, elegirTipoDocumento, NOMBRES_DOCUMENTO, descuentoTotalDe, repartir } from '@/utils/precios'
import { crearIndice, buscar as buscarEnIndice, leerPrefijo, presentacionDePrefijo, presentacionPorDefecto } from '@/utils/busqueda'
import { simularCarrito, totalVendible, formatoExistencia, factorMostrar } from '@/utils/existencias'
import { aplicar as aplicarPromociones, momentoActual, diasParaVencer, porcentajeLiquidacion } from '@/utils/promociones'
import { pareceGs1, analizarGs1 } from '@/utils/gs1'
import { formatMoney, nuevaClave } from '@/utils/format'
import { faltantes } from '@/utils/clientes'
import * as almacen from '@/utils/almacen'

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
  const promociones = ref([]) // activas de la empresa; viajan con el catálogo (ADR-032)
  const sedeCatalogo = ref(null)
  const reloj = ref(momentoActual()) // las promociones por día u hora cambian con la hora de la caja
  if (typeof window !== 'undefined') setInterval(() => { reloj.value = momentoActual() }, 60000)

  let inicioAtencion = null // primer producto de la venta (F4-04: velocidad de la caja)
  const ventaId = ref(nuevaClave())
  const lineas = ref([]) // { key, producto_id, presentacion_id, cantidad, lote_id, elegido, descuento }
  // Descuento al total de la venta (F3-01 tarea 5.7): { tipo, valor, motivo }. Se reparte entre las líneas como en el servidor
  const descuentoTotal = ref(null)
  const seleccion = ref(-1)
  const listaId = ref(null)
  const vendedorId = ref(null)
  const pideFactura = ref(false)
  const resaltada = ref(null)
  const errorLinea = ref({}) // key → mensaje del servidor (p. ej. otra caja vendió la última unidad)
  const agotado = ref(null) // aviso de agotado con equivalentes (09-caja §9.3)
  const ultimaVenta = ref(null)
  const cliente = ref(null) // resumen del cliente asignado (F4); null = Consumidor final
  const cambiadas = ref([]) // líneas cuyo precio cambió al asignar el cliente (se resaltan un momento)
  const consulta = ref(false) // F3: el próximo producto solo se consulta
  const parcial = ref(null) // existencia parcial: { producto, presentacion, cantidad, disponible }
  const noEncontrado = ref(null) // código leído que no está en el catálogo de la sede
  // Fórmulas de la venta (F2-01 §4). Dato sensible: solo en memoria, nunca en el borrador que se respalda en el servidor
  // { id, paciente, medico, numero, fecha, entidad, foto, lineas: { [key]: { formulada, recetario } } }
  const formulas = ref([])

  // ---------- Carga ----------

  // ---------- Sin conexión (09-caja §9.14, F2-01 §9) ----------

  const enLinea = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
  const desdeCopia = ref(false) // la caja abrió con la copia guardada en el navegador
  const cola = ref([]) // ventas por sincronizar de este usuario
  const sincronizando = ref(false)
  const colaErrores = computed(() => cola.value.filter((x) => x.estado === 'error'))
  let reservasLocales = []

  function llave(nombre) {
    return `${nombre}:${auth.usuario?.id || ''}`
  }

  async function guardarCopia() {
    await almacen.guardar(llave('contexto'), contexto.value)
    await almacen.guardar(llave('catalogo'), { productos: productos.value, generado_en: catalogoEn.value, promociones: promociones.value,
                                                sede_id: sedeCatalogo.value })
  }

  async function leerCola() {
    cola.value = await almacen.colaListar(auth.usuario?.id)
  }

  async function reservarNumeros() {
    try {
      const r = await postData('/caja/reservar_numeracion')
      reservasLocales = r.reservas
      await almacen.guardar(llave('reservas'), reservasLocales)
    } catch {
      // Sin conexión o sin terminal: se usan las que ya estaban guardadas
    }
  }

  // Número del bloque reservado para el documento que va a salir (F2-00 §8); se marca como usado en el navegador
  async function tomarNumero(tipo) {
    if (!reservasLocales.length) reservasLocales = (await almacen.leer(llave('reservas'))) || []
    const reserva = reservasLocales.find((r) => r.tipo === tipo && r.libres.length)
    if (!reserva) return null
    const numero = reserva.libres.shift()
    await almacen.guardar(llave('reservas'), reservasLocales)
    return { reserva_id: reserva.reserva_id, numero, prefijo: reserva.prefijo }
  }

  async function cargar() {
    cargando.value = true
    try {
      let ctx
      let cat
      try {
        [ctx, cat] = await Promise.all([postData('/caja/contexto'), postData('/caja/catalogo')])
        desdeCopia.value = false
      } catch (error) {
        // Sin internet: la caja abre con la copia del catálogo y del contexto guardada en el navegador
        if (!(error instanceof ApiError) || error.status !== 0) throw error
        ctx = await almacen.leer(llave('contexto'))
        cat = await almacen.leer(llave('catalogo'))
        if (!ctx || !cat) throw new ApiError('Sin conexión y sin una copia del catálogo en este equipo: conéctese una vez para preparar la caja.', 0)
        desdeCopia.value = true
        enLinea.value = false
      }
      contexto.value = ctx
      recibirCatalogo(cat)
      if (!desdeCopia.value) {
        guardarCopia()
        if (ctx.caja) reservarNumeros()
      }
      await leerCola()
      if (enLinea.value && cola.value.length) sincronizar()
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
    guardarCopia()
  }

  async function recargarCatalogo() {
    recibirCatalogo(await postData('/caja/catalogo'))
    guardarCopia()
  }

  function recibirCatalogo(cat) {
    productos.value = cat.productos
    indice.value = crearIndice(cat.productos)
    catalogoEn.value = cat.generado_en
    promociones.value = cat.promociones || []
    sedeCatalogo.value = cat.sede_id || null
  }

  // ---------- Precios y simulación ----------

  const listaDefecto = computed(() => contexto.value?.listas.find((l) => l.id === listaId.value)?.defecto !== false)

  function precioDe(presentacion) {
    if (!listaDefecto.value && presentacion.precios?.[listaId.value] != null) return presentacion.precios[listaId.value]
    return presentacion.precio
  }

  const SIN_PROMOCION = { descuento: 0, promocion_id: null, nombre: null, liquidacion: 0, aplicadas: [] }

  function promocionDe(l, sim, base) {
    if (!promociones.value.length) return SIN_PROMOCION
    const p = l.producto
    const lotes = (sim.asignaciones || []).map((a) => ({ unidades: a.tomar, dias: diasParaVencer(a.vence_en, reloj.value.fecha), vence_en: a.vence_en }))
    const linea = {
      producto_id: p.id, presentacion_id: l.presentacion.id, laboratorio_id: p.laboratorio_id ?? 'None', categoria_id: p.categoria_id ?? 'None',
      poblacion: p.poblacion ?? 'None', controlado: p.tipo_venta === 'controlado', sede_id: sedeCatalogo.value, cantidad: l.cantidad,
      unidades: base.unidades, bruto: base.bruto, lotes,
    }
    const r = aplicarPromociones(linea, promociones.value, reloj.value)
    if (!r.descuento) return SIN_PROMOCION
    // RN-PRM-06: el lote en liquidación vence antes de lo que dura el tratamiento de un producto de uso crónico (aviso, no bloqueo)
    const tratamiento = contexto.value?.parametros?.tratamiento_cronico_dias || 30
    const corto = r.liquidacion && p.uso_cronico && lotes.some((x) => x.dias !== null && x.dias < tratamiento)
    // Texto de la línea (09-caja): "Liquidación por vencimiento −30 % ($4.200 menos)"
    const principal = promociones.value.find((x) => x.id === r.promocion_id)
    let porcentaje = null
    if (principal?.tipo === 'descuento') porcentaje = principal.porcentaje
    if (principal?.tipo === 'liquidacion') porcentaje = Math.max(0, ...lotes.map((x) => porcentajeLiquidacion(principal.escalones, x.dias)))
    const titulo = principal?.tipo === 'liquidacion' ? 'Liquidación por vencimiento' : r.nombre
    return { ...r, texto: `${titulo}${porcentaje ? ` −${porcentaje} %` : ''}`, aviso_cronico: corto ? `Vence en menos de ${tratamiento} días: si es para un tratamiento continuo, confírmelo con el cliente.` : null }
  }

  const detalleBase = computed(() => {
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
      let argumentos = null
      let promo = SIN_PROMOCION
      if (precio == null) {
        error = 'Sin precio: defínelo en Productos.'
      } else {
        const opciones = l.producto.presentaciones.filter((p) => precioDe(p) != null).map((p) => [p.factor, precioDe(p)])
        const imp = l.producto.impuesto
        argumentos = [l.cantidad, l.presentacion.factor, precio, opciones, modo, l.descuento || null, imp?.porcentaje_bp || 0,
          l.producto.incluye_impuesto, imp?.valor_fijo || null]
        // Promociones (utils/promociones.js = Utils/promociones.py) sobre el bruto, con los lotes de los que sale la línea
        const base = calcularLinea(...argumentos.slice(0, 5))
        promo = promocionDe(l, sim[i], base)
        try {
          calculo = calcularLinea(...argumentos, 0, promo.descuento)
        } catch (e) {
          // Descuento que ya no cabe (p. ej. se bajó la cantidad): la línea se cobra sin él hasta corregirlo
          argumentos[5] = null
          calculo = calcularLinea(...argumentos, 0, promo.descuento)
          error = e.message
        }
      }
      const s = sim[i]
      return {
        ...l, ...s, calculo, argumentos, promocion: promo, descuentoTotal: 0, error: error || errorLinea.value[l.key] || null,
        total: calculo?.total ?? 0,
        quedanTexto: s.quedan == null ? null : formatoExistencia(s.quedan, factorMostrar(l.producto)),
      }
    })
  })

  // El descuento al total se reparte por residuo mayor sobre lo que queda de cada línea (utils/precios.js = Utils/precios.py)
  const conDescuentoTotal = computed(() => {
    const filas = detalleBase.value
    const d = descuentoTotal.value
    const conCalculo = filas.filter((l) => l.calculo)
    if (!d || !conCalculo.length) return { filas, valor: 0, error: '' }
    const netos = conCalculo.map((l) => l.calculo.bruto - l.calculo.descuento)
    let valor = 0
    try {
      valor = descuentoTotalDe(netos.reduce((a, b) => a + b, 0), d)
    } catch (e) {
      return { filas, valor: 0, error: e.message }
    }
    const partes = new Map(conCalculo.map((l, i) => [l.key, repartir(valor, netos)[i]]))
    return {
      valor, error: '',
      filas: filas.map((l) => {
        const parte = partes.get(l.key)
        if (!parte) return l
        const calculo = calcularLinea(...l.argumentos, parte, l.promocion.descuento)
        return { ...l, calculo, descuentoTotal: parte, total: calculo.total }
      }),
    }
  })

  // Las líneas tal como se cobran (con su parte del descuento al total)
  const detalle = computed(() => conDescuentoTotal.value.filas)
  const totales = computed(() => ({
    ...sumarTotales(detalle.value.filter((l) => l.calculo).map((l) => ({ ...l.calculo, cantidad: l.cantidad }))),
    descuento_total: conDescuentoTotal.value.valor,
    promociones: detalle.value.reduce((s, l) => s + (l.calculo ? l.promocion.descuento : 0), 0),
  }))
  const errorDescuentoTotal = computed(() => conDescuentoTotal.value.error)

  const documento = computed(() => {
    const f = contexto.value?.facturacion
    if (!f) return null
    const tipo = elegirTipoDocumento(f.modo, totales.value.total, f.uvt, f.tope_pos_uvt, pideFactura.value)
    return { tipo, nombre: NOMBRES_DOCUMENTO[tipo], modo: f.modo, tope: f.tope_pos }
  })

  // Datos del cliente que exige el documento que va a salir (F2-01 §5.2): en POS, al cruzar a factura hay que identificarlo
  const faltanCliente = computed(() => {
    const d = documento.value
    if (!d || d.tipo !== 'factura') return []
    if (!cliente.value) return d.modo === 'factura_electronica' ? [] : ['cliente']
    return faltantes(cliente.value, 'factura')
  })

  const turnoListo = computed(() => Boolean(contexto.value?.turno?.en_esta_caja))
  const puedeVender = computed(() => Boolean(contexto.value?.terminal.autorizada && contexto.value?.caja && turnoListo.value))
  function formulaDe(key) {
    return formulas.value.find((f) => f.lineas[key]) || null
  }
  // Líneas con fórmula o controladas que aún no tienen sus datos (F2-01 §2.4 y §4.1)
  const sinFormula = computed(() => detalle.value.filter((l) => ['formula', 'controlado'].includes(l.producto.tipo_venta) && !formulaDe(l.key)))
  const conFormula = computed(() => sinFormula.value.filter((l) => l.producto.tipo_venta === 'formula').length)
  const conControlado = computed(() => sinFormula.value.filter((l) => l.producto.tipo_venta === 'controlado').length)
  const formulaPendiente = computed(() => {
    const rxObligatoria = contexto.value?.parametros.formula?.rx_obligatoria !== false
    return sinFormula.value.filter((l) => l.producto.tipo_venta === 'controlado' || rxObligatoria)
  })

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
    // F3: el producto solo se consulta, no entra a la venta
    if (consulta.value) {
      consulta.value = false
      return { ok: true, consultado: producto }
    }
    errorLinea.value = {}
    noEncontrado.value = null
    if (producto.tipo !== 'servicio') {
      const disponible = totalVendible(producto) - unidadesEnCarrito(producto.id)
      if (disponible <= 0 && !unidadesEnCarrito(producto.id)) {
        agotado.value = { producto, presentacion, cantidad }
        parcial.value = null
        return { ok: false, mensaje: `${producto.nombre} está agotado.` }
      }
      if (cantidad * presentacion.factor > disponible) {
        // Existencia parcial: se avisa "Hay N" y se ofrece vender lo que hay (F2-01 §2.4)
        parcial.value = disponible > 0 ? { producto, presentacion, cantidad, disponible, texto: formatoExistencia(disponible, factorMostrar(producto)) } : null
        return { ok: false, mensaje: `Solo hay ${formatoExistencia(Math.max(0, disponible), factorMostrar(producto))} de ${producto.nombre}.` }
      }
    }
    agotado.value = null
    parcial.value = null
    const candidata = lineas.value[seleccion.value] ?? lineas.value.at(-1)
    if (candidata && candidata.producto_id === producto.id && candidata.presentacion_id === presentacion.id && (candidata.lote_id || null) === lote_id) {
      candidata.cantidad += cantidad
      seleccion.value = lineas.value.indexOf(candidata)
      resaltar(candidata.key)
      return { ok: true }
    }
    const key = nuevaClave()
    if (!lineas.value.length) inicioAtencion = Date.now()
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
    if (!hallado) {
      // No se abre una ventana sola (F2-01 §0.3): queda un aviso para resolverlo cuando el cajero quiera
      if (!consulta.value) noEncontrado.value = limpio
      return { ok: false, mensaje: `El código ${limpio} no está en el catálogo de la sede.`, noEncontrado: limpio }
    }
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

  function ponerDescuento(i, descuento) {
    const l = lineas.value[i]
    if (!l) return { ok: false }
    l.descuento = descuento && Number(descuento.valor) > 0 ? { tipo: descuento.tipo, valor: Math.trunc(Number(descuento.valor)) } : null
    return { ok: true }
  }

  function ponerDescuentoTotal(d) {
    descuentoTotal.value = d && Number(d.valor) > 0 ? { tipo: d.tipo, valor: Math.trunc(Number(d.valor)), motivo: (d.motivo || '').trim() } : null
  }

  function guardarFormula(formula) {
    const resto = formulas.value.filter((f) => f.id !== formula.id)
    // Una línea va en una sola fórmula
    for (const f of resto) for (const key of Object.keys(formula.lineas)) delete f.lineas[key]
    formulas.value = [...resto.filter((f) => Object.keys(f.lineas).length), formula]
  }

  function quitar(i) {
    const key = lineas.value[i]?.key
    if (key) {
      for (const f of formulas.value) delete f.lineas[key]
      formulas.value = formulas.value.filter((f) => Object.keys(f.lineas).length)
    }
    lineas.value.splice(i, 1)
    seleccion.value = Math.min(seleccion.value, lineas.value.length - 1)
    return { ok: true }
  }

  function limpiar() {
    inicioAtencion = null
    ventaId.value = nuevaClave()
    lineas.value = []
    descuentoTotal.value = null
    seleccion.value = -1
    pideFactura.value = false
    errorLinea.value = {}
    agotado.value = null
    parcial.value = null
    noEncontrado.value = null
    cliente.value = null
    formulas.value = []
    vendedorId.value = contexto.value?.usuario.id || null
    listaId.value = contexto.value?.listas.find((l) => l.defecto)?.id || null
  }

  function restaurar(id, carrito) {
    inicioAtencion = null // estuvo en espera o viene de otra pestaña: su tiempo no mide la atención
    ventaId.value = id
    lineas.value = (carrito?.lineas || []).filter((l) => porId.value.has(l.producto_id)).map((l) => ({ ...l, key: l.key || nuevaClave() }))
    listaId.value = carrito?.lista_precios_id || listaId.value
    vendedorId.value = carrito?.vendedor_id || vendedorId.value
    pideFactura.value = Boolean(carrito?.pide_factura)
    cliente.value = carrito?.cliente || null
    descuentoTotal.value = carrito?.descuento_total || null
    seleccion.value = lineas.value.length - 1
  }

  function carrito() {
    return {
      lineas: lineas.value.map(({ key, producto_id, presentacion_id, cantidad, lote_id, elegido, descuento }) => ({
        key, producto_id, presentacion_id, cantidad, lote_id, elegido, descuento: descuento || null,
      })),
      total: totales.value.total, lista_precios_id: listaId.value, vendedor_id: vendedorId.value, pide_factura: pideFactura.value,
      cliente: cliente.value, descuento_total: descuentoTotal.value,
    }
  }

  // ---------- Respaldo del borrador en el servidor ----------

  let temporizador = null
  let ultimoRespaldo = ''
  let cobrando = false // mientras se finaliza no se respalda: la venta deja de estar abierta en el servidor
  let respaldoEnCurso = null
  function programarRespaldo() {
    clearTimeout(temporizador)
    temporizador = setTimeout(respaldar, 1500)
  }

  async function respaldar() {
    if (!contexto.value?.terminal.autorizada || !contexto.value?.caja || cobrando) return
    const cuerpo = { venta_id: ventaId.value, estado: 'borrador', carrito: carrito(), cliente_id: cliente.value?.id || null }
    const firma = JSON.stringify(cuerpo)
    if (firma === ultimoRespaldo || (!lineas.value.length && !ultimoRespaldo)) return
    try {
      respaldoEnCurso = post('/venta/guardar_abierta', cuerpo)
      await respaldoEnCurso
      ultimoRespaldo = firma
    } catch {
      // Sin conexión: el borrador sigue en pantalla; se intenta de nuevo con el próximo cambio
    }
  }

  watch([lineas, listaId, vendedorId, pideFactura, cliente], programarRespaldo, { deep: true })

  // ---------- Ventas en espera (F6, F2-01 §6) ----------

  async function ponerEnEspera(nombre) {
    clearTimeout(temporizador)
    await postData('/venta/guardar_abierta', { venta_id: ventaId.value, estado: 'en_espera', nombre: nombre || cliente.value?.nombre?.slice(0, 40) || null,
                                               carrito: carrito(), cliente_id: cliente.value?.id || null })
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
  let segundosCobro = null // se fija con la llave: un reintento manda exactamente el mismo cuerpo
  let cuerpoCobro = ''

  function formulasParaCobrar() {
    const numeros = new Map(lineas.value.map((l, i) => [l.key, i + 1]))
    return formulas.value.map((f) => ({
      paciente: f.paciente, ...(f.medico.id ? { medico_id: f.medico.id } : { medico: f.medico }), numero: f.numero || null, fecha: f.fecha,
      entidad: f.entidad || null, foto: f.foto?.token || null,
      lineas: Object.entries(f.lineas).filter(([key]) => numeros.has(key))
        .map(([key, d]) => ({ linea: numeros.get(key), formulada: d.formulada, ...(d.recetario ? { recetario: d.recetario } : {}) })),
    })).filter((f) => f.lineas.length)
  }

  function promocionOffline(p) {
    if (!p) return { descuento: 0, promocion_id: null, aplicadas: [] }
    return { descuento: p.descuento, promocion_id: p.promocion_id, nombre: p.nombre, aplicadas: p.aplicadas }
  }

  async function finalizar({ pagos, canal, destino, credito = null }) {
    const precios = new Map(detalle.value.map((l) => [l.key, l.calculo?.precio_unitario]))
    const promos = new Map(detalle.value.map((l) => [l.key, l.promocion]))
    const cuerpo = {
      venta_id: ventaId.value,
      lineas: lineas.value.map((l) => ({
        presentacion_id: l.presentacion_id, cantidad: l.cantidad, ...(l.lote_id ? { lote_id: l.lote_id } : {}), ...(l.descuento ? { descuento: l.descuento } : {}),
        // Precio con el que se cobró, por si la venta termina saliendo sin conexión
        precio_offline: precios.get(l.key) ?? null,
        // Y la promoción con la que se cobró: sin conexión el servidor la respeta (ADR-032)
        promocion_offline: promocionOffline(promos.get(l.key)),
      })),
      lista_precios_id: listaId.value, total_esperado: totales.value.total, pagos, pide_factura: pideFactura.value, cliente_id: cliente.value?.id || null,
      formulas: formulasParaCobrar(),
      vendedor_id: vendedorId.value, comprobante: { canal, ...(destino ? { destino } : {}) },
      ...(credito ? { credito } : {}),
      ...(descuentoTotal.value ? { descuento_total: descuentoTotal.value } : {}),
    }
    // Crédito y saldo a favor necesitan el cupo y el saldo reales del servidor: sin conexión no se venden así (F3 tarea 3.8)
    const sinDinero = credito || pagos.some((p) => ['credito', 'saldo_favor'].includes(contexto.value?.metodos.find((m) => m.id === p.metodo_pago_id)?.tipo))
    if (sinDinero && !enLinea.value) {
      throw new ApiError('Sin conexión no se vende a crédito ni con saldo a favor: cobre con otro medio o espere a que vuelva el internet.', 409)
    }
    // Misma venta reintentada (doble clic, red caída) = misma llave: el servidor no la registra dos veces
    const firma = JSON.stringify(cuerpo)
    if (firma !== cuerpoCobro) {
      claveCobro = nuevaClave()
      cuerpoCobro = firma
      segundosCobro = inicioAtencion ? Math.round((Date.now() - inicioAtencion) / 1000) : null
    }
    if (segundosCobro) cuerpo.segundos_atencion = segundosCobro
    clearTimeout(temporizador)
    cobrando = true
    // Un respaldo que ya salió termina antes de finalizar (si no, llegaría después y la venta ya no estaría abierta)
    await respaldoEnCurso?.catch(() => {})
    try {
      if (!enLinea.value) return await finalizarSinConexion(cuerpo)
      let respuesta
      try {
        respuesta = await post('/venta/finalizar', cuerpo, { headers: { 'Idempotency-Key': claveCobro }, entidad: 'venta', entidadId: ventaId.value })
      } catch (error) {
        // Se cayó la red al cobrar: la venta sigue sin conexión con la misma llave (el servidor nunca la duplica)
        if (error instanceof ApiError && error.status === 0) {
          enLinea.value = false
          if (sinDinero) throw new ApiError('Se perdió la conexión: sin internet no se vende a crédito ni con saldo a favor. Cobre con otro medio.', 409)
          return await finalizarSinConexion(cuerpo)
        }
        throw error
      }
      const { data } = respuesta
      clearTimeout(temporizador)
      ultimoRespaldo = ''
      ultimaVenta.value = data
      limpiar()
      claveCobro = null
      cuerpoCobro = ''
      // Las existencias cambiaron: el catálogo se refresca sin frenar la caja; la venta usó un número del bloque de la caja
      recargarCatalogo().catch(() => {})
      reservarNumeros()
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
          // Otra caja vendió lo último: se ofrecen equivalentes (F2-01 §11)
          if (error.data.codigo === 'existencia_insuficiente' && !error.data.disponible) {
            const producto = porId.value.get(l.producto_id)
            if (producto) agotado.value = { producto, presentacion: producto.presentaciones.find((x) => x.id === l.presentacion_id), cantidad: l.cantidad }
          }
        }
        await recargarCatalogo().catch(() => {})
      }
      if (error.data?.codigo === 'sin_turno' || error.data?.codigo === 'turno_otra_caja') {
        await recargarContexto().catch(() => {})
      }
      throw error
    } finally {
      cobrando = false
    }
  }

  function tokenLocal() {
    const bytes = crypto.getRandomValues(new Uint8Array(24))
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  }

  /* La venta ya ocurrió: queda en la cola del navegador con su llave, hora, número reservado y enlace del QR.
     Lo que no se puede sin conexión se avisa antes de guardar (F2-01 §9.3) */
  async function finalizarSinConexion(cuerpo) {
    if (cuerpo.formulas?.length || formulaPendiente.value.length) {
      throw new ApiError('Sin conexión no se venden productos con fórmula: espere a que vuelva el internet o quite esas líneas.', 409)
    }
    const doc = documento.value
    const numero = await tomarNumero(doc.tipo)
    const token = tokenLocal()
    const vendidaEn = new Date().toISOString()
    const item = {
      id: cuerpo.venta_id, orden: Date.now(), clave: claveCobro, usuario_id: auth.usuario?.id, estado: 'pendiente', error: null,
      total: totales.value.total, creado_en: vendidaEn,
      cuerpo: { ...cuerpo, sin_conexion: true, vendida_en: vendidaEn, token_publico: token, ...(numero ? { numero_reservado: { reserva_id: numero.reserva_id, numero: numero.numero } } : {}) },
    }
    await almacen.colaAgregar(item)
    // Las existencias del navegador bajan como si el servidor ya lo supiera
    for (const l of detalle.value) {
      for (const a of l.asignaciones || []) {
        const e = l.producto.existencias.find((x) => x.lote_id === a.lote_id && x.ubicacion_id === a.ubicacion_id)
        if (e) {
          e.unidades -= a.tomar
          e.caja_abierta = l.producto.factor_caja ? Math.max(0, e.unidades) % l.producto.factor_caja : 0
        }
      }
    }
    productos.value = [...productos.value]
    guardarCopia()
    const efectivo = cuerpo.pagos.filter((p) => contexto.value?.metodos.find((m) => m.id === p.metodo_pago_id)?.tipo === 'efectivo')
      .reduce((s, p) => s + p.valor, 0)
    const electronicos = cuerpo.pagos.reduce((s, p) => s + p.valor, 0) - efectivo
    const resultado = {
      venta_id: cuerpo.venta_id, total: item.total, sin_conexion: true, token, enlace: `${window.location.origin}/c/${token}`, qr: null,
      recibido_efectivo: efectivo || null, cambio: efectivo ? efectivo - (item.total - electronicos) : null, abrir_cajon: efectivo > 0,
      documento: { tipo: doc.tipo, nombre: doc.nombre, numero: numero ? `${numero.prefijo}-${numero.numero}` : null, estado: 'sin_conexion', modo: doc.modo },
      local: datosLocalesDelTiquete(cuerpo, numero, vendidaEn, token),
    }
    ultimoRespaldo = ''
    ultimaVenta.value = resultado
    limpiar()
    claveCobro = null
    cuerpoCobro = ''
    await leerCola()
    return resultado
  }

  // Tiquete impreso sin conexión: lo mismo que arma el servidor, con lo que hay en el navegador
  function datosLocalesDelTiquete(cuerpo, numero, vendidaEn, token) {
    const ctx = contexto.value
    const doc = documento.value
    return {
      empresa: { nombre: auth.usuario?.empresa?.nombre || '', razon_social: auth.usuario?.empresa?.razon_social || '', nit: auth.usuario?.empresa?.nit || '' },
      sede: { nombre: ctx?.sede?.nombre || '', direccion: ctx?.sede?.direccion || '' }, caja: ctx?.caja?.nombre, cajero: ctx?.usuario?.nombre,
      fecha: vendidaEn, cliente: cliente.value ? { nombre: cliente.value.nombre, tipo_documento: cliente.value.tipo_documento, documento: '' } : null,
      documento: { nombre: doc.nombre, numero: numero ? `${numero.prefijo}-${numero.numero}` : null, estado_texto: 'Sin conexión: se sincroniza al volver el internet' },
      lineas: detalle.value.map((l) => ({ descripcion: `${l.producto.nombre} · ${l.presentacion.nombre}`, cantidad: l.cantidad,
                                          precio_unitario: l.calculo?.precio_unitario || 0, bruto: l.calculo?.bruto || 0, descuento: l.calculo?.descuento || 0,
                                          lotes: (l.asignaciones || []).filter((a) => a.lote && a.lote !== 'SIN-LOTE').map((a) => ({ numero: a.lote, vence_en: a.vence_en })) })),
      subtotal: totales.value.subtotal, descuentos: totales.value.descuentos, impuestos: totales.value.impuestos, total: totales.value.total,
      pagos: cuerpo.pagos.map((p) => ({ metodo: ctx?.metodos.find((m) => m.id === p.metodo_pago_id)?.nombre || '', valor: p.valor })),
      recibido_efectivo: null, cambio: null, leyendas: doc.modo === 'basico' ? [ctx?.facturacion?.leyenda].filter(Boolean) : [],
      enlace: `${window.location.origin}/c/${token}`, qr: null,
    }
  }

  /* Envía la cola en orden, una por una, con su llave de idempotencia. Un error de negocio deja la venta marcada y sigue
     con las demás; sin red se detiene y espera */
  async function sincronizar() {
    if (sincronizando.value) return
    // La caja abrió sin internet con la sesión local: primero se renueva la sesión real
    // Sin red la renovación falla: se reintenta en el siguiente pulso, sin dejar errores sueltos en la página
    if (!auth.token && !(await auth.renovar().catch(() => false))) return 0
    sincronizando.value = true
    let enviadas = 0
    try {
      await leerCola()
      for (const item of cola.value.filter((x) => x.estado !== 'error')) {
        try {
          await post('/venta/finalizar', item.cuerpo, { headers: { 'Idempotency-Key': item.clave } })
          await almacen.colaQuitar(item.id)
          enviadas += 1
          enLinea.value = true
        } catch (error) {
          if (error instanceof ApiError && error.status === 0) {
            enLinea.value = false
            break
          }
          await almacen.colaActualizar({ ...item, estado: 'error', error: error.message })
        }
      }
    } finally {
      await leerCola()
      sincronizando.value = false
    }
    if (enviadas) {
      recargarCatalogo().catch(() => {})
      recargarContexto().catch(() => {})
      reservarNumeros()
    }
    return enviadas
  }

  async function reintentarError(item) {
    await almacen.colaActualizar({ ...item, estado: 'pendiente', error: null })
    return sincronizar()
  }

  function alCambiarConexion(conectado) {
    enLinea.value = conectado
    if (conectado) {
      sincronizar()
      if (desdeCopia.value) cargar().catch(() => {})
    }
  }

  async function comprobante(ventaIdBuscada) {
    return postData('/venta/comprobante', { venta_id: ventaIdBuscada })
  }

  async function ultimo() {
    return postData('/venta/ultima')
  }

  // ---------- Cliente (F4, F2-01 §5) ----------

  function resumenCliente(f) {
    const campos = ['id', 'nombre', 'tipo_persona', 'tipo_documento', 'documento', 'dv', 'correo', 'telefono', 'direccion', 'municipio',
      'responsabilidad_fiscal', 'lista_precios_id', 'lista', 'comprobante_preferido', 'autoriza_comprobante']
    return Object.fromEntries(campos.map((k) => [k, f[k] ?? null]))
  }

  /* Asigna (o quita con null) el cliente. Si tiene lista de precios la venta se recalcula y las líneas que cambian se resaltan */
  async function asignarCliente(ficha) {
    const antes = new Map(detalle.value.map((l) => [l.key, l.total]))
    cliente.value = ficha ? resumenCliente(ficha) : null
    const defecto = contexto.value?.listas.find((l) => l.defecto)?.id || null
    listaId.value = (ficha?.lista_precios_id && contexto.value?.listas.some((l) => l.id === ficha.lista_precios_id)) ? ficha.lista_precios_id : defecto
    await nextTick()
    cambiadas.value = detalle.value.filter((l) => antes.has(l.key) && antes.get(l.key) !== l.total).map((l) => l.key)
    if (cambiadas.value.length) setTimeout(() => { cambiadas.value = [] }, 1500)
    return cambiadas.value.length
  }

  // ---------- Venta perdida (F2-01 §2.4) ----------

  async function ventaPerdida({ producto, presentacion = null, cantidad = 1, resultado = 'nada', equivalente = null }) {
    try {
      await post('/caja/venta_perdida', {
        producto_id: producto.id, presentacion_id: presentacion?.id || null, cantidad, resultado, equivalente_id: equivalente?.id || null,
      })
      return true
    } catch {
      // Es información para compras: si falla no se frena la venta
      return false
    }
  }

  /* Vender lo que hay y dejar el faltante como venta perdida parcial */
  function venderLoQueHay() {
    const p = parcial.value
    if (!p) return { ok: false }
    parcial.value = null
    const pedidas = p.cantidad * p.presentacion.factor
    let pres = p.presentacion
    let cantidad = Math.floor(p.disponible / pres.factor)
    if (cantidad < 1) {
      pres = p.producto.presentaciones.find((x) => x.factor === 1) || null
      cantidad = pres ? p.disponible : 0
    }
    if (!pres || cantidad < 1) return { ok: false, mensaje: `No se puede vender ${p.producto.nombre} en lo que queda.` }
    const r = agregar(p.producto, pres, cantidad)
    if (r.ok) ventaPerdida({ producto: p.producto, cantidad: pedidas - cantidad * pres.factor, resultado: 'parcial' })
    return r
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
    contexto, productos, porId, indice, cargando, catalogoEn, promociones, ventaId, lineas, seleccion, listaId, vendedorId, pideFactura, resaltada,
    agotado, ultimaVenta, detalle, totales, documento, turnoListo, puedeVender, conFormula, conControlado, cliente, cambiadas, consulta,
    parcial, noEncontrado, faltanCliente, formulas, sinFormula, formulaPendiente, formulaDe, guardarFormula,
    cargar, recargarContexto, recargarCatalogo, precioDe, agregar, escanear, agregarConPrefijo, buscar, cambiarCantidad,
    cambiarPresentacion, elegirLote, ponerDescuento, descuentoTotal, ponerDescuentoTotal, errorDescuentoTotal, quitar, limpiar, asignarCliente, ventaPerdida, venderLoQueHay, respaldar, ponerEnEspera, enEspera, retomar, descartar, finalizar, comprobante,
    ultimo, abrirTurno, movimiento, auth, formatMoney,
    enLinea, desdeCopia, cola, colaErrores, sincronizando, sincronizar, reintentarError, alCambiarConexion,
  }
})
