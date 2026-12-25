<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'

// Configuración (modulos/11-14): pestañas como chips. Las de módulos futuros (impuestos, métodos de pago,
// numeraciones DIAN, promociones, alertas, comprobantes, integraciones) se suman cuando existan sus rutas
const auth = useAuthStore()
const router = useRouter()

const PESTANAS = [
  { nombre: 'Puesta en marcha', ruta: 'config-puesta-en-marcha', permisos: ['config.empresa'] },
  { nombre: 'Empresa', ruta: 'config-empresa', permisos: ['config.empresa'] },
  { nombre: 'Sedes y cajas', ruta: 'config-sedes', permisos: ['config.empresa'] },
  { nombre: 'Terminales', ruta: 'config-terminales', permisos: ['config.terminales'] },
  { nombre: 'Usuarios y roles', ruta: 'config-usuarios', permisos: ['config.usuarios'] },
  { nombre: 'Impuestos y precios', ruta: 'config-impuestos', permisos: ['config.empresa', 'catalogo.precios'] },
  { nombre: 'Facturación', ruta: 'config-facturacion', permisos: ['facturacion.ver'] },
  { nombre: 'Diagnóstico', ruta: 'config-diagnostico', permisos: ['config.terminales'] },
]
const pestanas = computed(() => PESTANAS.filter((p) => router.hasRoute(p.ruta) && auth.can(...p.permisos)))
</script>

<template>
  <div>
    <PageHeader contexto="Más" titulo="Configuración" subtitulo="Empresa, sedes, terminales, usuarios, impuestos, precios y facturación">
      <RouterLink v-if="auth.can('auditoria.ver')" :to="{ name: 'auditoria' }" class="btn btn-secundario">Ver auditoría</RouterLink>
    </PageHeader>
    <nav class="chips pestanas" aria-label="Secciones de configuración">
      <RouterLink v-for="p in pestanas" :key="p.ruta" :to="{ name: p.ruta }" class="chip">{{ p.nombre }}</RouterLink>
    </nav>
    <RouterView />
  </div>
</template>

<style scoped>
.pestanas {
  margin-bottom: 18px;
}
</style>
