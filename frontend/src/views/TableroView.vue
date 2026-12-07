<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import AlertasFacturacion from '@/components/AlertasFacturacion.vue'
import { fechaLarga, saludo } from '@/utils/format'

// Tablero. Los indicadores de ventas, vencimientos y caja (docs/10-tablero.md) llegan con sus módulos;
// mientras tanto muestra los primeros pasos para dejar la droguería lista (F1-02 §2 paso 5)
const auth = useAuthStore()
const router = useRouter()

const PASOS = [
  { titulo: 'Datos de la empresa y logo', detalle: 'NIT, razón social y parámetros principales.', ruta: 'config-empresa' },
  { titulo: 'Emparejar la primera terminal', detalle: 'El computador o la tablet de la caja.', ruta: 'config-terminales' },
  { titulo: 'Crear usuarios', detalle: 'Regente, cajeros, bodega y contador, cada uno con su rol.', ruta: 'config-usuarios' },
  { titulo: 'Cargar productos', detalle: 'Desde el catálogo maestro o un archivo de Excel.', ruta: 'productos' },
  { titulo: 'Cargar inventario inicial', detalle: 'Lotes, vencimientos y ubicaciones.', ruta: 'lotes' },
]

const pasos = computed(() => PASOS.map((paso) => ({ ...paso, disponible: router.hasRoute(paso.ruta) })))
</script>

<template>
  <div>
    <PageHeader :contexto="fechaLarga()" :titulo="`${saludo()}, así va tu droguería`"
                :subtitulo="auth.usuario?.empresa?.nombre" />

    <AlertasFacturacion v-if="auth.can('facturacion.ver')" class="alertas" />

    <div class="rejilla">
      <section class="tarjeta" aria-labelledby="t-pasos">
        <h2 id="t-pasos">Primeros pasos</h2>
        <p class="muted">Deja la droguería lista para vender en este orden.</p>
        <ol class="pasos">
          <li v-for="(paso, i) in pasos" :key="paso.titulo">
            <span class="numero" aria-hidden="true">{{ i + 1 }}</span>
            <div>
              <RouterLink v-if="paso.disponible" :to="{ name: paso.ruta }" class="titulo">{{ paso.titulo }}</RouterLink>
              <span v-else class="titulo">{{ paso.titulo }}</span>
              <p class="muted">{{ paso.detalle }}</p>
            </div>
            <span v-if="!paso.disponible" class="badge">Próximamente</span>
          </li>
        </ol>
      </section>

      <section class="tarjeta" aria-labelledby="t-empresa">
        <h2 id="t-empresa">Tu cuenta</h2>
        <dl class="datos">
          <div><dt>Droguería</dt><dd>{{ auth.usuario?.empresa?.nombre }}</dd></div>
          <div><dt>NIT</dt><dd>{{ auth.usuario?.empresa?.nit }}</dd></div>
          <div>
            <dt>Estado</dt>
            <dd><span class="badge" :class="auth.usuario?.empresa?.estado === 'activa' ? 'verde' : 'ambar'">
              {{ auth.usuario?.empresa?.estado === 'prueba' ? 'En prueba' : auth.usuario?.empresa?.estado }}</span></dd>
          </div>
          <div><dt>Sedes</dt><dd>{{ auth.usuario?.sedes?.map((s) => s.nombre).join(', ') || '—' }}</dd></div>
        </dl>
      </section>
    </div>
  </div>
</template>

<style scoped>
.alertas {
  margin-bottom: 16px;
}

.rejilla {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.pasos {
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}

.pasos li {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 12px 0;
  border-top: 1px solid var(--divisor);
}

.pasos li > div {
  flex: 1;
}

.pasos p {
  margin: 2px 0 0;
  font-size: 13px;
}

.numero {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--verde-fondo);
  color: var(--verde);
  font: 700 14px var(--fuente-titulo);
}

.titulo {
  font-weight: 600;
}

.datos {
  margin: 12px 0 0;
}

.datos div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--divisor);
}

.datos dt {
  color: var(--texto-apagado);
}

.datos dd {
  margin: 0;
  font-weight: 600;
  text-align: right;
}

@media (max-width: 1100px) {
  .rejilla {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
