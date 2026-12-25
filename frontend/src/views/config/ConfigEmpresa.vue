<script setup>
import { onMounted, ref } from 'vue'
import { postData, leerBase64, mediaUrl } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useAction } from '@/composables/useAction'
import { formatMoney } from '@/utils/format'
import AppModal from '@/components/AppModal.vue'

// Configuración → Empresa (F1-02 §8 y §9): datos fiscales y parámetros. Un parámetro no se sobrescribe:
// cada cambio es una vigencia nueva desde hoy o desde una fecha futura (RN-PLA-03)
const auth = useAuthStore()
const { busy, attempt, quiet } = useAction()

const empresa = ref(null)
const parametros = ref([])
const datos = ref(null)
const editar = ref(null)

const PLANTILLAS = { administrador: 'Administrador', regente: 'Regente', cajero: 'Cajero', bodega: 'Bodega', contador: 'Contador' }
const CANALES = { impreso: 'Impreso', qr: 'QR en pantalla', whatsapp: 'WhatsApp', correo: 'Correo', ninguno: 'Ninguno' }
const NUMERICOS = ['alerta_vencimiento_dias', 'descuento_manual_umbral_pct', 'arqueo_umbral_diferencia', 'ventas_espera_max', 'formula_antiguedad_dias', 'devolucion_plazo_dias', 'bloque_numeracion', 'compra_variacion_costo_pct', 'sugerencia_ventas_perdidas_dias', 'gasto_soporte_obligatorio_desde', 'promocion_margen_minimo_pct', 'tratamiento_cronico_dias', 'controlados_conteo_dias', 'temperatura_margen_minutos']
// Umbrales de las alertas inteligentes (13.2): la semana contra el promedio de las 4 anteriores
const CAMPOS_ALERTAS = [['mermas_pct', 'Mermas por vencimiento: % sobre el promedio'], ['descuadres_turnos', 'Descuadres: turnos seguidos'],
  ['dejo_de_venderse_pct', 'Dejó de venderse: menos del % de su promedio'], ['dejo_de_venderse_minimo', 'Dejó de venderse: unidades por semana mínimas'],
  ['descuentos_veces', 'Descuentos o anulaciones: veces el promedio'], ['ventas_perdidas_minimo', 'Ventas perdidas: búsquedas en la semana']]
const FOTO_FORMULA = { nunca: 'Nunca', controlados: 'Solo en controlados', siempre: 'Siempre' }
const ETIQUETAS_NUMERO = {
  alerta_vencimiento_dias: 'Días antes del vencimiento', descuento_manual_umbral_pct: 'Porcentaje',
  arqueo_umbral_diferencia: 'Pesos de diferencia (sobrante o faltante)', ventas_espera_max: 'Máximo por caja',
  formula_antiguedad_dias: 'Días desde la expedición (0 = sin límite)', devolucion_plazo_dias: 'Días desde la venta', bloque_numeracion: 'Números por caja',
  compra_variacion_costo_pct: 'Porcentaje frente a la última compra', sugerencia_ventas_perdidas_dias: 'Días hacia atrás',
  gasto_soporte_obligatorio_desde: 'Valor del gasto en pesos (0 = siempre)',
  promocion_margen_minimo_pct: 'Margen mínimo sobre el costo (%)', tratamiento_cronico_dias: 'Días de un tratamiento',
  controlados_conteo_dias: 'Días entre conteos físicos',
  temperatura_margen_minutos: 'Minutos después de la hora de la toma',
}
// Libro de controlados (F4-01 bloque 2): periodicidad del cierre y formato del PDF y del Excel [por verificar con la norma]
const MESES_CIERRE = { 1: 'Cada mes', 2: 'Cada 2 meses', 3: 'Cada trimestre', 4: 'Cada 4 meses', 6: 'Cada semestre', 12: 'Cada año' }
// SISMED (F4-01 bloque 4): formato de los archivos [por verificar con la norma]
const COLUMNAS_SISMED = { nit: 'NIT', periodo: 'Periodo', cum: 'CUM', producto: 'Medicamento', presentacion: 'Presentación',
  nit_proveedor: 'NIT proveedor', proveedor: 'Proveedor', unidades: 'Unidades', valor_total: 'Valor total', precio_minimo: 'Precio mínimo',
  precio_maximo: 'Precio máximo', precio_promedio: 'Precio promedio', documentos: 'Documentos' }
const SEPARADORES = { ',': 'Coma (,)', ';': 'Punto y coma (;)', '|': 'Barra vertical (|)', '\t': 'Tabulador' }
const COLUMNAS_LIBRO = { fecha: 'Fecha', producto: 'Medicamento', concepto: 'Concepto', documento: 'Documento', detalle: 'Detalle',
  lote: 'Lote', entradas: 'Entradas', salidas: 'Salidas', saldo: 'Saldo', usuario: 'Registró' }

async function load() {
  const r = await quiet(() => postData('/empresa/get'))
  if (!r) return
  empresa.value = r.empresa
  parametros.value = r.parametros
  datos.value = { razon_social: r.empresa.razon_social, nombre_comercial: r.empresa.nombre_comercial }
}

function texto(p) {
  const v = p.valor
  if (v == null) return '—'
  switch (p.clave) {
    case 'semaforo_vencimiento': return `Rojo ≤ ${v.rojo_dias} días · ámbar ≤ ${v.ambar_dias} días`
    case 'alertas_inteligentes': return `Mermas +${v.mermas_pct} % · ${v.descuadres_turnos} turnos con descuadre · descuentos ${v.descuentos_veces}×`
    case 'alerta_vencimiento_dias': return `${v.valor} días antes`
    case 'descuento_manual_umbral_pct': return `${v.valor} %`
    case 'precio_cantidades_mixtas': return v.modo === 'optimizar' ? 'El mejor precio para el cliente' : 'Precio por unidad'
    case 'denominaciones': return v.map((d) => formatMoney(d)).join(' · ')
    case 'ubicaciones_activas': return v.valor ? 'Sí' : 'No (todo en General)'
    case '2fa_obligatorio_roles': return v.map((r) => PLANTILLAS[r] || r).join(', ')
    case 'arqueo_umbral_diferencia': return formatMoney(v.valor)
    case 'ventas_espera_max': return `${v.valor} por caja`
    case 'comprobante_defecto': return CANALES[v.canal] || v.canal
    case 'formula_antiguedad_dias': return v.valor ? `${v.valor} días` : 'Sin límite'
    case 'devolucion_plazo_dias': return `${v.valor} días`
    case 'bloque_numeracion': return `${v.valor} números`
    case 'formula_foto': return FOTO_FORMULA[v.valor] || v.valor
    case 'formula_rx_obligatoria': return v.valor ? 'Sí' : 'No (solo los controlados)'
    case 'compra_variacion_costo_pct': return `${v.valor} % o más`
    case 'sugerencia_ventas_perdidas_dias': return `Últimos ${v.valor} días`
    case 'compra_costo_con_iva': return v.valor ? 'Sí' : 'No (el IVA se descuenta)'
    case 'credito_interes': return v.activo ? 'Sí, la tasa se escribe en cada crédito' : 'No'
    case 'gasto_soporte_obligatorio_desde': return v.valor ? `Desde ${formatMoney(v.valor)}` : 'Siempre'
    case 'promocion_margen_minimo_pct': return v.valor ? `Costo + ${v.valor} %` : 'El costo'
    case 'tratamiento_cronico_dias': return `${v.valor} días`
    case 'libro_cierre_meses': return MESES_CIERRE[v.valor] || `${v.valor} meses`
    case 'controlados_conteo_dias': return `${v.valor} días`
    case 'controlados_devolucion_cliente': return v.valor ? 'Sí, entran al libro con su motivo' : 'No'
    case 'temperatura_activa': return v.valor ? 'Activo' : 'Apagado'
    case 'temperatura_margen_minutos': return `${v.valor} minutos`
    case 'sismed_plantilla': return `${MESES_CIERRE[v.periodicidad_meses] || `${v.periodicidad_meses} meses`} · ${SEPARADORES[v.separador] || v.separador} · ${v.nombre}`
    case 'libro_plantilla': return `${v.titulo} · ${v.columnas.length} columnas`
    default: return JSON.stringify(v)
  }
}

async function subirLogo(evento) {
  const archivo = evento.target.files?.[0]
  evento.target.value = ''
  if (!archivo) return
  const r = await attempt(async () => postData('/empresa/logo', { archivo: await leerBase64(archivo) }), { success: 'Logo guardado.' })
  if (r) await Promise.all([load(), auth.recargar()])
}

async function quitarLogo() {
  if (await attempt(() => postData('/empresa/logo', { quitar: true }), { success: 'Logo quitado.' }) !== undefined) await Promise.all([load(), auth.recargar()])
}

async function guardarDatos() {
  const r = await attempt(() => postData('/empresa/update', datos.value), { success: 'Datos de la empresa actualizados.' })
  if (r !== undefined) {
    await Promise.all([load(), auth.recargar()])
  }
}

function abrir(p) {
  const v = p.valor
  editar.value = {
    clave: p.clave, nombre: p.nombre, vigente_desde: '',
    valor: p.clave === 'denominaciones' ? v.join(', ') : p.clave === '2fa_obligatorio_roles' ? [...v]
      : p.clave === 'libro_plantilla' ? { titulo: v.titulo, pie: v.pie || '', columnas: [...v.columnas] }
        : p.clave === 'sismed_plantilla' ? { ...v, columnas_ventas: [...v.columnas_ventas], columnas_compras: [...v.columnas_compras] } : { ...v },
  }
}

async function guardarParametro() {
  const { clave, valor, vigente_desde: desde } = editar.value
  let enviar = valor
  if (clave === 'denominaciones') enviar = String(valor).split(/[,\s]+/).filter(Boolean).map((d) => Number(d.replace(/\D/g, '')))
  if (NUMERICOS.includes(clave)) enviar = { valor: Number(valor.valor) }
  if (clave === 'semaforo_vencimiento') enviar = { rojo_dias: Number(valor.rojo_dias), ambar_dias: Number(valor.ambar_dias) }
  if (clave === 'libro_cierre_meses') enviar = { valor: Number(valor.valor) }
  if (clave === 'libro_plantilla') enviar = { titulo: valor.titulo.trim(), pie: valor.pie.trim(), columnas: Object.keys(COLUMNAS_LIBRO).filter((c) => valor.columnas.includes(c)) }
  if (clave === 'sismed_plantilla') {
    const orden = Object.keys(COLUMNAS_SISMED)
    enviar = { ...valor, periodicidad_meses: Number(valor.periodicidad_meses), decimales: Number(valor.decimales),
               columnas_ventas: orden.filter((c) => valor.columnas_ventas.includes(c)), columnas_compras: orden.filter((c) => valor.columnas_compras.includes(c)) }
  }
  if (clave === 'alertas_inteligentes') enviar = Object.fromEntries(CAMPOS_ALERTAS.map(([k]) => [k, Number(valor[k])]))
  const r = await attempt(() => postData('/empresa/guardar_parametro', { clave, valor: enviar, vigente_desde: desde || null }),
    { success: 'Parámetro guardado.' })
  if (r === undefined) return
  editar.value = null
  // Prender o apagar un módulo cambia el menú y los permisos de la sesión
  await Promise.all([load(), clave === 'temperatura_activa' ? auth.recargar() : null])
}

onMounted(load)
</script>

<template>
  <div v-if="empresa" class="dos-tercios">
    <section class="tarjeta" aria-labelledby="t-param">
      <h2 id="t-param">Parámetros</h2>
      <p class="muted">Cada cambio queda con su fecha de vigencia; el historial no se borra.</p>
      <ul class="lista-datos">
        <li v-for="p in parametros" :key="p.clave">
          <span>{{ p.nombre }}</span>
          <span class="valor">
            <strong>{{ texto(p) }}</strong>
            <small v-if="p.programado" class="badge azul">Cambia el {{ p.programado.vigente_desde }}</small>
            <button class="btn btn-secundario btn-sm" type="button" :aria-label="`Cambiar ${p.nombre}`" @click="abrir(p)">Cambiar</button>
          </span>
        </li>
      </ul>
    </section>

    <aside class="tarjeta" aria-labelledby="t-empresa">
      <h2 id="t-empresa">Datos de la empresa</h2>
      <ul class="lista-datos">
        <li><span>NIT</span><strong>{{ empresa.nit }}-{{ empresa.dv }}</strong></li>
        <li><span>Plan</span><strong>{{ empresa.plan }}</strong></li>
        <li><span>Estado</span><span class="badge" :class="empresa.estado === 'activa' ? 'verde' : 'ambar'">
          {{ empresa.estado === 'prueba' ? `En prueba hasta ${empresa.prueba_hasta}` : empresa.estado }}</span></li>
      </ul>
      <div class="logo">
        <img v-if="empresa.logo_url" :src="mediaUrl(empresa.logo_url)" alt="Logo de la empresa">
        <span v-else class="muted">Sin logo. Horizontal, tamaño sugerido 600 × 200 px.</span>
        <div class="acciones-logo">
          <label class="btn btn-secundario btn-sm subir">{{ empresa.logo_url ? 'Cambiar logo' : 'Subir logo' }}
            <input type="file" accept="image/png,image/jpeg,image/webp" class="visually-hidden" :disabled="busy" @change="subirLogo"></label>
          <button v-if="empresa.logo_url" class="btn btn-secundario btn-sm" type="button" :disabled="busy" @click="quitarLogo">Quitar</button>
        </div>
      </div>
      <form class="datos" @submit.prevent="guardarDatos">
        <div class="field">
          <label for="e-razon">Razón social</label>
          <input id="e-razon" v-model="datos.razon_social" class="input" required maxlength="150">
        </div>
        <div class="field">
          <label for="e-comercial">Nombre comercial</label>
          <input id="e-comercial" v-model="datos.nombre_comercial" class="input" required maxlength="80">
        </div>
        <div class="form-actions">
          <button class="btn" type="submit" :disabled="busy">Guardar datos</button>
        </div>
      </form>
    </aside>

    <AppModal :open="!!editar" :title="editar?.nombre || ''" width="30rem" @close="editar = null">
      <form v-if="editar" @submit.prevent="guardarParametro">
        <div class="form-grid">
          <template v-if="editar.clave === 'semaforo_vencimiento'">
            <div class="field"><label for="p-rojo">Rojo: faltan hasta (días)</label>
              <input id="p-rojo" v-model="editar.valor.rojo_dias" class="input" type="number" min="1" required></div>
            <div class="field"><label for="p-ambar">Ámbar: faltan hasta (días)</label>
              <input id="p-ambar" v-model="editar.valor.ambar_dias" class="input" type="number" min="2" required></div>
          </template>
          <template v-else-if="editar.clave === 'alertas_inteligentes'">
            <div v-for="[k, etiqueta] in CAMPOS_ALERTAS" :key="k" class="field"><label :for="`p-${k}`">{{ etiqueta }}</label>
              <input :id="`p-${k}`" v-model="editar.valor[k]" class="input" type="number" min="1" required></div>
          </template>
          <div v-else-if="NUMERICOS.includes(editar.clave)" class="field">
            <label for="p-valor">{{ ETIQUETAS_NUMERO[editar.clave] }}</label>
            <input id="p-valor" v-model="editar.valor.valor" class="input" type="number" min="0" required>
          </div>
          <div v-else-if="editar.clave === 'comprobante_defecto'" class="field">
            <label for="p-canal">Cómo se entrega el comprobante si el cliente no dice nada</label>
            <select id="p-canal" v-model="editar.valor.canal" class="input">
              <option v-for="(nombre, canal) in CANALES" :key="canal" :value="canal">{{ nombre }}</option>
            </select>
          </div>
          <div v-else-if="editar.clave === 'precio_cantidades_mixtas'" class="field">
            <label for="p-modo">Cuando se venden cantidades mixtas</label>
            <select id="p-modo" v-model="editar.valor.modo" class="input">
              <option value="optimizar">El mejor precio para el cliente</option>
              <option value="unidad">Precio por unidad</option>
            </select>
          </div>
          <div v-else-if="editar.clave === 'denominaciones'" class="field">
            <label for="p-denom">Denominaciones (separadas por coma)</label>
            <input id="p-denom" v-model="editar.valor" class="input" required>
          </div>
          <div v-else-if="editar.clave === 'formula_foto'" class="field">
            <label for="p-foto">Cuándo se exige la foto de la fórmula</label>
            <select id="p-foto" v-model="editar.valor.valor" class="input">
              <option v-for="(nombre, valor) in FOTO_FORMULA" :key="valor" :value="valor">{{ nombre }}</option>
            </select>
          </div>
          <label v-else-if="editar.clave === 'formula_rx_obligatoria'" class="check">
            <input v-model="editar.valor.valor" type="checkbox"> Pedir la fórmula para vender productos Rx (los controlados siempre la piden)
          </label>
          <div v-else-if="editar.clave === 'libro_cierre_meses'" class="field">
            <label for="p-meses">Cada cuánto se cierra el libro</label>
            <select id="p-meses" v-model="editar.valor.valor" class="input">
              <option v-for="(nombre, meses) in MESES_CIERRE" :key="meses" :value="Number(meses)">{{ nombre }}</option>
            </select>
            <small class="muted">Por verificar con la norma de medicamentos de control especial.</small>
          </div>
          <label v-else-if="editar.clave === 'controlados_devolucion_cliente'" class="check">
            <input v-model="editar.valor.valor" type="checkbox"> Recibir devoluciones de clientes de medicamentos controlados (por verificar con la norma; la anulación en el mismo turno siempre se permite)
          </label>
          <label v-else-if="editar.clave === 'temperatura_activa'" class="check">
            <input v-model="editar.valor.valor" type="checkbox"> Llevar el registro de temperatura y humedad (planilla, alertas de tomas pendientes)
          </label>
          <template v-else-if="editar.clave === 'sismed_plantilla'">
            <div class="field"><label for="p-sis-meses">Periodicidad</label>
              <select id="p-sis-meses" v-model="editar.valor.periodicidad_meses" class="input">
                <option v-for="(nombre, meses) in MESES_CIERRE" :key="meses" :value="Number(meses)">{{ nombre }}</option>
              </select></div>
            <div class="field"><label for="p-sis-sep">Separador</label>
              <select id="p-sis-sep" v-model="editar.valor.separador" class="input">
                <option v-for="(nombre, sep) in SEPARADORES" :key="sep" :value="sep">{{ nombre }}</option>
              </select></div>
            <div class="field"><label for="p-sis-dec">Decimales</label>
              <input id="p-sis-dec" v-model="editar.valor.decimales" class="input" type="number" min="0" max="4" required></div>
            <div class="field"><label for="p-sis-nombre">Nombre del archivo</label>
              <input id="p-sis-nombre" v-model="editar.valor.nombre" class="input" maxlength="80" required>
              <small class="muted">Admite {tipo}, {nit} y {periodo}.</small></div>
            <label class="check"><input v-model="editar.valor.encabezado" type="checkbox"> Primera línea con los títulos</label>
            <label class="check"><input v-model="editar.valor.compras_con_iva" type="checkbox"> Valores de compra con IVA</label>
            <fieldset v-for="tipo in ['ventas', 'compras']" :key="tipo" class="roles">
              <legend>Columnas de {{ tipo }}</legend>
              <label v-for="(nombre, col) in COLUMNAS_SISMED" v-show="tipo === 'compras' || !['nit_proveedor', 'proveedor'].includes(col)" :key="col" class="check">
                <input v-model="editar.valor[`columnas_${tipo}`]" type="checkbox" :value="col" :disabled="col === 'cum' || col === 'unidades'"> {{ nombre }}
              </label>
            </fieldset>
            <small class="muted">Por verificar con la norma vigente del reporte SISMED.</small>
          </template>
          <template v-else-if="editar.clave === 'libro_plantilla'">
            <div class="field"><label for="p-titulo">Título del libro</label>
              <input id="p-titulo" v-model="editar.valor.titulo" class="input" maxlength="120" required></div>
            <fieldset class="roles">
              <legend>Columnas</legend>
              <label v-for="(nombre, col) in COLUMNAS_LIBRO" :key="col" class="check">
                <input v-model="editar.valor.columnas" type="checkbox" :value="col" :disabled="col === 'saldo'"> {{ nombre }}
              </label>
            </fieldset>
            <div class="field"><label for="p-pie">Pie (por ejemplo, la firma)</label>
              <input id="p-pie" v-model="editar.valor.pie" class="input" maxlength="200"></div>
          </template>
          <label v-else-if="editar.clave === 'compra_costo_con_iva'" class="check">
            <input v-model="editar.valor.valor" type="checkbox"> Sumar el IVA de las compras al costo del inventario (pregúntale a tu contador)
          </label>
          <label v-else-if="editar.clave === 'credito_interes'" class="check">
            <input v-model="editar.valor.activo" type="checkbox"> Permitir cobrar interés en los créditos (la tasa no se valida contra la de usura: confírmala con tu contador)
          </label>
          <label v-else-if="editar.clave === 'ubicaciones_activas'" class="check">
            <input v-model="editar.valor.valor" type="checkbox"> Usar ubicaciones (estantes, vitrinas, neveras)
          </label>
          <fieldset v-else-if="editar.clave === '2fa_obligatorio_roles'" class="roles">
            <legend>Roles que deben usar verificación en dos pasos</legend>
            <label v-for="(nombre, plantilla) in PLANTILLAS" :key="plantilla" class="check">
              <input v-model="editar.valor" type="checkbox" :value="plantilla" :disabled="plantilla === 'administrador'"> {{ nombre }}
            </label>
          </fieldset>
          <div class="field">
            <label for="p-desde">Vigente desde (vacío = hoy)</label>
            <input id="p-desde" v-model="editar.vigente_desde" class="input" type="date">
          </div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secundario" type="button" @click="editar = null">Cancelar</button>
          <button class="btn" type="submit" :disabled="busy">Guardar</button>
        </div>
      </form>
    </AppModal>
  </div>
</template>

<style scoped>
.valor {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  text-align: right;
}

.logo {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
}

.logo img {
  max-width: 100%;
  max-height: 4rem;
  object-fit: contain;
  align-self: flex-start;
}

.acciones-logo {
  display: flex;
  gap: 8px;
}

.subir {
  cursor: pointer;
}

.datos {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 14px;
}

.roles {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 0;
  border: 0;
}

.roles legend {
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
}
</style>
