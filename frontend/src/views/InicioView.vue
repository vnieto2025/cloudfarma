<script setup>
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import { saludo } from '@/utils/format'

// Para los roles que todavía no tienen pantallas en esta versión (la caja llega en la fase 2)
const auth = useAuthStore()
</script>

<template>
  <div>
    <PageHeader :contexto="auth.usuario?.empresa?.nombre" :titulo="`${saludo()}, ${auth.usuario?.nombre?.split(' ')[0] || ''}`" />
    <section class="tarjeta">
      <h2>Tu rol aún no tiene pantallas disponibles</h2>
      <p class="muted">Las pantallas de tu rol ({{ auth.usuario?.roles?.map((r) => r.nombre).join(', ') }}) se habilitan a
        medida que se activan los módulos. Si necesitas algo ya, pídeselo al administrador de la droguería.</p>
    </section>
  </div>
</template>
