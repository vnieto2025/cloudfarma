<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useCajaStore } from '@/stores/caja'
import { postData } from '@/services/api'
import { formatMoney, fechaCorta } from '@/utils/format'
import { TIPOS_DOCUMENTO, NOMBRES_CAMPO, faltantes, digitoVerificacion, documentoVisible } from '@/utils/clientes'

// Ventana Cliente (F4, boceto 07, F2-01 §5): documento + Enter busca; si existe se ve la ficha y Enter la asigna; si no,
// el formulario corto con el documento ya escrito. Los campos que exige el documento que va a salir se marcan en rojo.
const props = defineProps({
  open: { type: Boolean, default: false },
  aviso: { type: String, default: '' }, // por qué se abrió (p. ej. "Para la factura electrónica faltan: …")
})
const emit = defineEmits(['cerrar', 'asignado'])
const caja = useCajaStore()

const dialogo = ref(null)
const buscarInput = ref(null)
const nombreInput = ref(null)
const busqueda = ref('')
const encontrado = ref(null) // ficha del cliente existente
const varios = ref([])
const formulario = ref(false)
const form = ref({}) // se llena al buscar
const original = ref('')
const mensaje = ref(null) // { tipo, texto }
const ocupado = ref(false)
const opciones = ref({ responsabilidades: [], listas: [] })

const puedeEditar = computed(() => caja.auth.permisos['clientes.editar'] === 'directo')
const doc = computed(() => caja.documento)
const tipoDoc = computed(() => doc.value?.tipo)
const esFactura = computed(() => tipoDoc.value === 'factura')
const modo = computed(() => caja.contexto?.facturacion.modo)
// Con un cliente vacío, faltantes() devuelve todo lo que exige el documento: esos son los obligatorios
const obligatorios = computed(() => new Set(['documento', 'nombre', ...faltantes({ tipo_documento: form.value.tipo_documento }, tipoDoc.value)]))
const faltan = computed(() => [...obligatorios.value].filter((c) => form.value[c] == null || String(form.value[c]).trim() === ''))
const modificado = computed(() => JSON.stringify(form.value) !== original.value)
const tituloDatos = computed(() => (esFactura.value ? 'Datos para la factura electrónica' : 'Datos del cliente'))

function vacio(documento = '') {
  const soloDigitos = /^[\d.\s]+$/.test(documento)
  const limpio = documento.replace(/[.\s-]/g, '')
  const nit = soloDigitos && limpio.length >= 9 && /^[89]/.test(limpio)
  return {
    tipo_persona: nit ? 'juridica' : 'natural', tipo_documento: nit ? 'NIT' : 'CC', documento: limpio, dv: null, nombre: '', correo: '',
    telefono: '', direccion: '', municipio: caja.contexto?.sede?.municipio || '', responsabilidad_fiscal: esFactura.value ? 'R-99-PN' : '',
    lista_precios_id: '', comprobante_preferido: '', autoriza_comprobante: true, autoriza_promociones: false,
  }
}

function desdeFicha(f) {
  return {
    tipo_persona: f.tipo_persona, tipo_documento: f.tipo_documento, documento: f.documento, dv: f.dv, nombre: f.nombre, correo: f.correo || '',
    telefono: f.telefono || '', direccion: f.direccion || '', municipio: f.municipio || '', responsabilidad_fiscal: f.responsabilidad_fiscal || '',
    lista_precios_id: f.lista_precios_id || '', comprobante_preferido: f.comprobante_preferido || '', autoriza_comprobante: f.autoriza_comprobante,
    autoriza_promociones: f.autoriza_promociones,
  }
}

// El DV del NIT se calcula solo (boceto: "Calculado")
watch(() => [form.value.tipo_documento, form.value.documento], ([tipo, numero]) => {
  form.value.dv = tipo === 'NIT' ? digitoVerificacion(numero) : null
})
watch(() => form.value.tipo_persona, (p) => {
  if (p === 'juridica' && !['NIT', 'NIE'].includes(form.value.tipo_documento)) form.value.tipo_documento = 'NIT'
})

watch(() => props.open, async (abierto) => {
  if (!dialogo.value) return
  if (abierto) {
    mensaje.value = props.aviso ? { tipo: 'error', texto: props.aviso } : null
    varios.value = []
    if (caja.cliente) {
      // Ya hay cliente: se muestra su ficha para completar o cambiar
      busqueda.value = caja.cliente.documento
      await buscar()
    } else {
      busqueda.value = ''
      encontrado.value = null
      formulario.value = false
    }
    if (!dialogo.value.open) dialogo.value.showModal()
    await nextTick()
    buscarInput.value?.focus()
    buscarInput.value?.select()
    if (!opciones.value.listas.length) {
      try { opciones.value = await postData('/cliente/opciones') } catch { /* las listas del contexto bastan */ }
    }
  } else if (dialogo.value.open) {
    dialogo.value.close()
  }
})

async function buscar() {
  const texto = busqueda.value.trim()
  if (texto.replace(/[.\s-]/g, '').length < 3) {
    mensaje.value = { tipo: 'error', texto: 'Escriba la cédula o el NIT (al menos 3 dígitos).' }
    return
  }
  ocupado.value = true
  try {
    const r = await postData('/cliente/buscar', { documento: texto })
    varios.value = r.clientes.length > 1 ? r.clientes : []
    if (r.clientes.length === 1) {
      elegirFicha(r.clientes[0])
    } else if (!r.clientes.length) {
      encontrado.value = null
      form.value = vacio(texto)
      original.value = ''
      formulario.value = true
      mensaje.value = puedeEditar.value
        ? { tipo: 'aviso', texto: esFactura.value ? 'Cliente nuevo: complete los campos en rojo, obligatorios para la factura electrónica.' : 'Cliente nuevo: escriba al menos el nombre.' }
        : { tipo: 'error', texto: 'No existe un cliente con ese documento y su usuario no puede crear clientes.' }
      await nextTick()
      nombreInput.value?.focus()
    } else {
      encontrado.value = null
      formulario.value = false
      mensaje.value = { tipo: 'aviso', texto: 'Hay varios clientes con ese número: elija uno.' }
    }
  } catch (e) {
    mensaje.value = { tipo: 'error', texto: e.message }
  } finally {
    ocupado.value = false
  }
}

function elegirFicha(f) {
  encontrado.value = f
  varios.value = []
  form.value = desdeFicha(f)
  original.value = JSON.stringify(form.value)
  formulario.value = true
  const faltanAqui = faltantes(f, tipoDoc.value)
  mensaje.value = faltanAqui.length
    ? { tipo: 'error', texto: `Para la factura electrónica faltan: ${faltanAqui.map((c) => NOMBRES_CAMPO[c]).join(', ')}.` }
    : { tipo: 'ok', texto: 'Cliente encontrado. Enter lo asigna a la venta.' }
}

async function asignar() {
  if (ocupado.value) return
  if (faltan.value.length) {
    mensaje.value = { tipo: 'error', texto: `Faltan: ${faltan.value.map((c) => NOMBRES_CAMPO[c]).join(', ')}.` }
    return
  }
  let ficha = encontrado.value
  if (!ficha || modificado.value) {
    if (!puedeEditar.value) {
      mensaje.value = { tipo: 'error', texto: 'Su usuario no puede crear ni editar clientes.' }
      return
    }
    ocupado.value = true
    try {
      const cuerpo = { ...form.value, cliente_id: ficha?.id || null }
      for (const k of ['correo', 'telefono', 'direccion', 'municipio', 'responsabilidad_fiscal', 'lista_precios_id', 'comprobante_preferido']) {
        if (cuerpo[k] === '') cuerpo[k] = null
      }
      ficha = await postData('/cliente/save', cuerpo)
    } catch (e) {
      mensaje.value = { tipo: 'error', texto: e.message }
      return
    } finally {
      ocupado.value = false
    }
  }
  const cambiadas = await caja.asignarCliente(ficha)
  emit('asignado', { ficha, cambiadas })
}

async function consumidorFinal() {
  await caja.asignarCliente(null)
  emit('asignado', { ficha: null, cambiadas: 0 })
}

function onKeydown(e) {
  if (e.key !== 'Enter') return
  const t = e.target
  if (t.tagName === 'BUTTON' || t.tagName === 'SELECT' || t.type === 'checkbox' || t.type === 'radio') return
  e.preventDefault()
  if (t === buscarInput.value) {
    // Enter con el mismo documento de la ficha que ya se ve: la asigna
    if (encontrado.value && busqueda.value.replace(/[.\s-]/g, '') === encontrado.value.documento) asignar()
    else buscar()
  } else {
    asignar()
  }
}

function rojo(campo) {
  return obligatorios.value.has(campo) && (form.value[campo] == null || String(form.value[campo]).trim() === '')
}

const iniciales = (n) => (n || '').split(' ').filter(Boolean).slice(0, 2).map((x) => x[0]).join('').toUpperCase()
const listas = computed(() => opciones.value.listas.length ? opciones.value.listas : (caja.contexto?.listas || []))
const listaDefecto = computed(() => listas.value.find((l) => l.defecto)?.nombre || 'Público general')
const CANALES = [['', 'Sin preferencia'], ['impreso', 'Impreso'], ['qr', 'QR en pantalla'], ['whatsapp', 'WhatsApp'], ['correo', 'Correo']]
</script>

<template>
  <dialog ref="dialogo" class="ventana" aria-labelledby="cliente-titulo" @cancel.prevent="emit('cerrar')" @keydown="onKeydown">
    <template v-if="open">
      <header class="cab">
        <div>
          <h2 id="cliente-titulo">Cliente</h2>
          <small class="muted">Busque por documento o cree uno nuevo</small>
        </div>
        <span class="badge documento" :class="esFactura ? 'azul' : 'verde'">Documento: {{ doc?.nombre }}<template v-if="esFactura && modo === 'pos_electronico' && !caja.pideFactura"> (supera 5 UVT)</template></span>
        <button v-if="modo === 'pos_electronico'" type="button" class="btn btn-secundario btn-sm" :class="{ activo: caja.pideFactura }"
                :aria-pressed="caja.pideFactura" @click="caja.pideFactura = !caja.pideFactura">{{ caja.pideFactura ? 'Pide factura ✓' : 'Pide factura' }}</button>
        <button type="button" class="btn btn-secundario btn-sm cerrar" @click="emit('cerrar')">Cerrar <kbd>Esc</kbd></button>
      </header>

      <div class="cuerpo">
        <div class="col">
          <section class="caja-blanca">
            <label for="cliente-buscar" class="etiqueta">Cédula o NIT</label>
            <div class="buscar">
              <input id="cliente-buscar" ref="buscarInput" v-model="busqueda" class="input grande" inputmode="numeric" autocomplete="off"
                     placeholder="Ej.: 52.381.904">
              <button type="button" class="btn" :disabled="ocupado" @click="buscar">Buscar <kbd>Enter</kbd></button>
              <button type="button" class="btn btn-secundario" @click="consumidorFinal">Consumidor final</button>
            </div>
            <p v-if="mensaje" class="mensaje" :class="mensaje.tipo" :role="mensaje.tipo === 'error' ? 'alert' : 'status'">{{ mensaje.texto }}</p>
            <p v-if="modo === 'basico'" class="nota muted">Esta droguería trabaja en modo Básico: no expide factura electrónica. El cliente queda en el comprobante.</p>
            <ul v-if="varios.length" class="varios">
              <li v-for="v in varios" :key="v.id">
                <button type="button" class="btn btn-secundario btn-sm" @click="elegirFicha(v)">{{ v.nombre }} · {{ documentoVisible(v) }}</button>
              </li>
            </ul>
          </section>

          <section v-if="formulario" class="caja-blanca formulario">
            <p class="etiqueta-seccion">{{ tituloDatos }}</p>
            <div class="persona" role="radiogroup" aria-label="Tipo de persona">
              <button type="button" role="radio" :aria-checked="form.tipo_persona === 'natural'" :class="{ activo: form.tipo_persona === 'natural' }"
                      @click="form.tipo_persona = 'natural'">Persona natural</button>
              <button type="button" role="radio" :aria-checked="form.tipo_persona === 'juridica'" :class="{ activo: form.tipo_persona === 'juridica' }"
                      @click="form.tipo_persona = 'juridica'">Persona jurídica</button>
            </div>
            <div class="rejilla tres">
              <div class="campo">
                <label for="cli-tipo">Tipo de documento <b>*</b></label>
                <select id="cli-tipo" v-model="form.tipo_documento" class="input">
                  <option v-for="t in TIPOS_DOCUMENTO" :key="t[0]" :value="t[0]">{{ t[0] }} · {{ t[1] }}</option>
                </select>
              </div>
              <div class="campo">
                <label for="cli-numero">Número <b>*</b></label>
                <input id="cli-numero" v-model.trim="form.documento" class="input" :class="{ rojo: rojo('documento') }" autocomplete="off">
              </div>
              <div v-if="form.tipo_documento === 'NIT'" class="campo dv">
                <label for="cli-dv">DV <b>*</b></label>
                <input id="cli-dv" :value="form.dv ?? ''" class="input" readonly>
                <small class="muted">Calculado</small>
              </div>
            </div>
            <div class="campo">
              <label for="cli-nombre">{{ form.tipo_persona === 'juridica' ? 'Razón social' : 'Nombre completo' }} <b>*</b></label>
              <input id="cli-nombre" ref="nombreInput" v-model="form.nombre" class="input" :class="{ rojo: rojo('nombre') }" autocomplete="off">
              <small v-if="rojo('nombre')" class="error-campo">Obligatorio</small>
            </div>
            <div class="rejilla">
              <div class="campo">
                <label for="cli-correo">Correo{{ esFactura ? ' para la factura' : '' }} <b v-if="obligatorios.has('correo')">*</b></label>
                <input id="cli-correo" v-model.trim="form.correo" class="input" :class="{ rojo: rojo('correo') }" type="email" placeholder="facturas@empresa.com">
                <small v-if="rojo('correo')" class="error-campo">Obligatorio para enviar la factura</small>
              </div>
              <div class="campo">
                <label for="cli-telefono">Teléfono / WhatsApp</label>
                <input id="cli-telefono" v-model.trim="form.telefono" class="input" inputmode="tel">
              </div>
              <div class="campo">
                <label for="cli-direccion">Dirección <b v-if="obligatorios.has('direccion')">*</b></label>
                <input id="cli-direccion" v-model="form.direccion" class="input" :class="{ rojo: rojo('direccion') }">
                <small v-if="rojo('direccion')" class="error-campo">Obligatorio</small>
              </div>
              <div class="campo">
                <label for="cli-municipio">Municipio <b v-if="obligatorios.has('municipio')">*</b></label>
                <input id="cli-municipio" v-model="form.municipio" class="input" :class="{ rojo: rojo('municipio') }" placeholder="Buscar municipio">
                <small v-if="rojo('municipio')" class="error-campo">Obligatorio</small>
              </div>
              <div class="campo">
                <label for="cli-responsabilidad">Responsabilidad fiscal <b v-if="obligatorios.has('responsabilidad_fiscal')">*</b></label>
                <select id="cli-responsabilidad" v-model="form.responsabilidad_fiscal" class="input" :class="{ rojo: rojo('responsabilidad_fiscal') }">
                  <option value="">—</option>
                  <option v-for="r in opciones.responsabilidades" :key="r.codigo" :value="r.codigo">{{ r.codigo }} · {{ r.nombre }}</option>
                </select>
              </div>
              <div class="campo">
                <label for="cli-lista">Tipo de cliente / lista de precios</label>
                <select id="cli-lista" v-model="form.lista_precios_id" class="input">
                  <option value="">{{ listaDefecto }}</option>
                  <option v-for="l in listas.filter((x) => !x.defecto)" :key="l.id" :value="l.id">{{ l.nombre }}</option>
                </select>
              </div>
              <div class="campo">
                <label for="cli-canal">Comprobante preferido</label>
                <select id="cli-canal" v-model="form.comprobante_preferido" class="input">
                  <option v-for="c in CANALES" :key="c[0]" :value="c[0]">{{ c[1] }}</option>
                </select>
              </div>
            </div>
            <div class="autorizaciones">
              <label><input v-model="form.autoriza_comprobante" type="checkbox"> Autoriza enviar comprobantes</label>
              <label><input v-model="form.autoriza_promociones" type="checkbox"> Autoriza recibir promociones (opcional)</label>
            </div>
          </section>
        </div>

        <div class="col">
          <section v-if="encontrado" class="caja-blanca ficha" aria-label="Ficha del cliente">
            <p class="etiqueta-seccion">Cliente existente</p>
            <div class="quien">
              <span class="avatar">{{ iniciales(encontrado.nombre) }}</span>
              <div><strong>{{ encontrado.nombre }}</strong><small class="muted">{{ documentoVisible(encontrado) }}</small></div>
            </div>
            <div class="dato"><span>Tipo de cliente / lista</span><span class="badge azul">{{ encontrado.lista || listaDefecto }}</span></div>
            <div class="dato"><span>Crédito</span><span>{{ encontrado.cupo_credito ? `Cupo ${formatMoney(encontrado.cupo_credito)} · usado ${formatMoney(encontrado.credito_usado)}` : 'Sin cupo' }}</span></div>
            <div class="dato"><span>En mora</span><span class="badge" :class="encontrado.en_mora ? 'rojo' : 'verde'">{{ encontrado.en_mora ? 'Sí' : 'No' }}</span></div>
            <div class="dato"><span>Comprobante preferido</span><strong>{{ CANALES.find((c) => c[0] === (encontrado.comprobante_preferido || ''))?.[1] }}</strong></div>
            <div class="dato"><span>Última compra</span><strong>{{ encontrado.ultima_compra ? `${fechaCorta(encontrado.ultima_compra.fecha)} · ${formatMoney(encontrado.ultima_compra.total)}` : '—' }}</strong></div>
            <div class="dato"><span>Fórmulas registradas</span><strong>{{ encontrado.formulas }}</strong></div>
            <p v-if="encontrado.lista_precios_id" class="nota-verde">Al asignarlo, los precios de la venta se recalculan con su lista y las líneas que cambian se resaltan.</p>
          </section>

          <section class="caja-blanca">
            <p class="etiqueta-seccion">Campos obligatorios según el documento</p>
            <div class="regla" :class="{ actual: tipoDoc === 'comprobante_interno' }"><strong>Comprobante de venta (modo Básico)</strong><small class="muted">Ninguno</small></div>
            <div class="regla" :class="{ actual: tipoDoc === 'tiquete_pos' }"><strong>Tiquete POS electrónico</strong><small class="muted">Ninguno; si se identifica: documento y nombre</small></div>
            <div class="regla" :class="{ actual: tipoDoc === 'factura' }"><strong>Factura electrónica</strong><small class="muted">Tipo de persona, documento con DV, nombre o razón social, correo, dirección, municipio y responsabilidad fiscal</small></div>
          </section>
        </div>
      </div>

      <footer class="pie">
        <span v-if="formulario && faltan.length" class="badge rojo">Falta{{ faltan.length > 1 ? 'n' : '' }} {{ faltan.length }} campo{{ faltan.length > 1 ? 's' : '' }} obligatorio{{ faltan.length > 1 ? 's' : '' }}</span>
        <span class="espacio" />
        <button type="button" class="btn btn-secundario" @click="emit('cerrar')">Cancelar <kbd>Esc</kbd></button>
        <button type="button" class="btn principal" :disabled="!formulario || faltan.length > 0 || ocupado" @click="asignar">
          {{ !encontrado || modificado ? 'Guardar y asignar a la venta' : 'Asignar a la venta' }}
        </button>
      </footer>
    </template>
  </dialog>
</template>

<style scoped>
.ventana {
  width: min(1100px, calc(100vw - 2rem));
  max-height: calc(100dvh - 2rem);
  padding: 0;
  border: none;
  border-radius: 18px;
  background: var(--superficie);
  color: var(--texto);
  box-shadow: 0 24px 60px rgba(15, 42, 36, 0.3);
}

.ventana::backdrop {
  background: rgba(15, 42, 36, 0.55);
}

.cab {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 22px;
  border-bottom: 1px solid var(--divisor);
}

.cab h2 {
  margin: 0;
  font: 600 20px var(--fuente-titulo);
}

.cab small {
  display: block;
}

.documento {
  font-size: 12px;
}

.cab .activo {
  border-color: var(--marca);
  color: var(--marca);
}

.cerrar {
  margin-left: auto;
}

.cuerpo {
  display: grid;
  grid-template-columns: 1.55fr 1fr;
  gap: 14px;
  padding: 16px 22px;
  background: #F4F7F6;
  overflow-y: auto;
  max-height: calc(100dvh - 190px);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.caja-blanca {
  padding: 14px 16px;
  border: 1px solid var(--borde);
  border-radius: 14px;
  background: var(--superficie);
}

.caja-blanca .etiqueta-seccion {
  margin-bottom: 10px;
}

.etiqueta {
  display: block;
  margin-bottom: 4px;
  color: var(--texto-secundario);
  font-size: 13px;
}

.buscar {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 10px;
}

.buscar .btn {
  white-space: nowrap;
}

.input.grande {
  min-height: 50px;
  font: 600 22px var(--fuente);
}

.mensaje {
  margin: 10px 0 0;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
}

.mensaje.aviso {
  background: var(--aviso-fondo);
  color: var(--aviso-texto);
}

.mensaje.error {
  background: var(--rojo-fondo);
  color: var(--rojo-texto);
}

.mensaje.ok {
  background: var(--verde-fondo);
  color: var(--verde);
}

.nota {
  margin: 8px 0 0;
  font-size: 12px;
}

.varios {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.persona {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-bottom: 10px;
}

.persona button {
  min-height: 40px;
  border: 1px solid var(--borde-campo);
  border-radius: 10px;
  background: var(--superficie);
  font: 500 14px var(--fuente);
  cursor: pointer;
}

.persona button.activo {
  border-color: var(--marca-oscuro);
  background: var(--marca-oscuro);
  color: #fff;
  font-weight: 600;
}

.rejilla {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 12px;
}

.rejilla.tres {
  grid-template-columns: 150px 1fr 70px;
}

.campo {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-bottom: 6px;
}

.campo label {
  color: var(--texto-secundario);
  font-size: 13px;
}

.campo b {
  color: var(--rojo-texto);
}

.campo .input {
  min-height: 38px;
}

.input.rojo {
  border-color: var(--rojo-texto);
  background: var(--rojo-fondo);
}

.error-campo {
  color: var(--rojo-texto);
  font-size: 12px;
}

.dv small {
  font-size: 11px;
}

.autorizaciones {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 22px;
  margin-top: 6px;
  font-size: 14px;
}

.quien {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}

.quien small {
  display: block;
}

.avatar {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: var(--verde-fondo);
  color: var(--verde);
  font-weight: 700;
}

.dato {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.nota-verde {
  margin: 8px 0 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--verde-fondo);
  color: var(--verde);
  font-size: 13px;
}

.regla {
  display: flex;
  flex-direction: column;
  padding: 8px 0;
  border-top: 1px solid var(--divisor);
  font-size: 14px;
}

.regla.actual strong {
  color: var(--marca);
}

.pie {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 22px;
  border-top: 1px solid var(--divisor);
}

.espacio {
  flex: 1;
}

.principal {
  min-height: 48px;
  padding: 0 24px;
  font-size: 16px;
}
</style>
