<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'

// Comprobante digital público (/c/{token}, F2-01 §3.6 y F2-00 §6.2): lo que el cliente ve al escanear el QR del tiquete.
// Muestra el estado del documento y, cuando la DIAN lo valida, el CUFE/CUDE y su enlace de verificación.
const route = useRoute()
const datos = ref(null)
const error = ref('')

onMounted(async () => {
  try {
    datos.value = await postData('/comprobante/ver', { token: String(route.params.token || '') })
  } catch (e) {
    error.value = e.status === 404 ? 'Este comprobante no existe o el enlace está incompleto.' : e.message
  }
})

function fecha(valor) {
  return valor ? new Date(valor).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Bogota' }) : ''
}
</script>

<template>
  <main class="comprobante-publico">
    <article v-if="datos" class="papel" aria-label="Comprobante">
      <header class="c">
        <h1>{{ datos.empresa.nombre }}</h1>
        <p>{{ datos.empresa.razon_social }} · NIT {{ datos.empresa.nit }}</p>
        <p>{{ [datos.sede.nombre, datos.sede.direccion].filter(Boolean).join(' · ') }}</p>
      </header>
      <hr>
      <p class="c b">{{ datos.documento.nombre }}<template v-if="datos.documento.numero"> · No. {{ datos.documento.numero }}</template></p>
      <p v-if="datos.documento.estado_texto" class="c estado" :class="datos.documento.estado">{{ datos.documento.estado_texto }}</p>
      <p v-if="datos.estado_venta === 'anulada'" class="c estado rechazado">Venta anulada</p>
      <p class="c">{{ fecha(datos.fecha) }} · {{ datos.caja }}</p>
      <p v-if="datos.cliente" class="c">Cliente: {{ datos.cliente.nombre }} · {{ datos.cliente.tipo_documento }} {{ datos.cliente.documento }}</p>
      <hr>
      <ul class="lineas">
        <li v-for="(l, i) in datos.lineas" :key="i">
          <span>{{ l.descripcion }}</span>
          <span class="fila"><small>{{ l.cantidad }} × {{ formatMoney(l.precio_unitario) }}</small><strong>{{ formatMoney(l.bruto) }}</strong></span>
          <span v-if="l.descuento" class="fila"><small>Descuento</small><small>−{{ formatMoney(l.descuento) }}</small></span>
        </li>
      </ul>
      <hr>
      <p class="fila"><span>Subtotal</span><span>{{ formatMoney(datos.subtotal) }}</span></p>
      <p v-if="datos.descuentos" class="fila"><span>Descuentos</span><span>−{{ formatMoney(datos.descuentos) }}</span></p>
      <p v-if="datos.impuestos" class="fila"><span>Impuestos incluidos</span><span>{{ formatMoney(datos.impuestos) }}</span></p>
      <p class="fila total"><span>Total</span><strong>{{ formatMoney(datos.total) }}</strong></p>
      <p v-for="p in datos.pagos" :key="p.metodo" class="fila"><span>{{ p.metodo }}</span><span>{{ formatMoney(p.valor) }}</span></p>
      <template v-if="datos.documento.cufe">
        <hr>
        <p class="cufe"><span class="b">CUFE/CUDE:</span> {{ datos.documento.cufe }}</p>
        <p v-if="datos.documento.qr_dian" class="c"><a :href="datos.documento.qr_dian" target="_blank" rel="noopener">Verificar en la DIAN</a></p>
      </template>
      <hr>
      <p v-for="x in datos.leyendas" :key="x" class="c b leyenda">{{ x }}</p>
    </article>
    <p v-else-if="error" class="papel error" role="alert">{{ error }}</p>
    <p v-else class="papel muted">Cargando el comprobante…</p>
  </main>
</template>

<style scoped>
.comprobante-publico {
  display: flex;
  justify-content: center;
  min-height: 100dvh;
  padding: 24px 16px;
  background: var(--fondo);
}

.papel {
  width: 100%;
  max-width: 420px;
  height: fit-content;
  padding: 22px 20px;
  border: 1px solid var(--borde);
  border-radius: 14px;
  background: var(--superficie);
  font-size: 14px;
}

.papel p {
  margin: 2px 0;
}

h1 {
  margin: 0 0 4px;
  font: 700 20px var(--fuente-titulo);
}

.c {
  text-align: center;
}

.b {
  font-weight: 700;
}

hr {
  margin: 10px 0;
  border: 0;
  border-top: 1px dashed var(--borde-campo);
}

.estado {
  color: var(--ambar);
  font-weight: 600;
}

.estado.validado {
  color: var(--verde);
}

.estado.rechazado {
  color: var(--rojo-texto);
}

.lineas {
  margin: 0;
  padding: 0;
  list-style: none;
}

.lineas li {
  display: flex;
  flex-direction: column;
  padding: 4px 0;
}

.fila {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.total {
  margin-top: 6px;
  font-size: 18px;
}

.cufe {
  font-size: 11px;
  word-break: break-all;
}

.leyenda {
  font-size: 13px;
}

.error {
  color: var(--rojo-texto);
}
</style>
