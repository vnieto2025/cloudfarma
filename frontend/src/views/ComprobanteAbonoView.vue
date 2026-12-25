<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { postData } from '@/services/api'
import { formatMoney } from '@/utils/format'

// Comprobante público de un abono (/a/{token}, F3 bloque 3): lo que el cliente ve al abrir el enlace que se le entrega al abonar
const route = useRoute()
const datos = ref(null)
const error = ref('')

onMounted(async () => {
  try {
    datos.value = await postData('/comprobante/abono', { token: String(route.params.token || '') })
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
    <article v-if="datos" class="papel" aria-label="Comprobante de abono">
      <header class="c">
        <h1>{{ datos.empresa }}</h1>
        <p>NIT {{ datos.nit }}<template v-if="datos.sede"> · {{ datos.sede }}</template></p>
      </header>
      <hr>
      <p class="c b">Comprobante de abono</p>
      <p v-if="datos.anulado" class="c anulado">Abono anulado</p>
      <p class="c">{{ fecha(datos.fecha) }}</p>
      <p class="c">Cliente: {{ datos.cliente }}</p>
      <p v-if="datos.venta" class="c">{{ datos.venta.startsWith('Saldo inicial') ? '' : 'Venta: ' }}{{ datos.venta }}</p>
      <hr>
      <p class="fila total"><span>Abono</span><strong>{{ formatMoney(datos.valor) }}</strong></p>
      <p v-if="datos.metodo" class="fila"><span>Pagado con</span><span>{{ datos.metodo }}</span></p>
      <p class="fila"><span>Total del crédito</span><span>{{ formatMoney(datos.total_credito) }}</span></p>
      <p class="fila b"><span>Saldo pendiente</span><span>{{ formatMoney(datos.saldo) }}</span></p>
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

.anulado {
  color: var(--rojo-texto);
  font-weight: 600;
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

.error {
  color: var(--rojo-texto);
}
</style>
