<script setup>
import { RouterView } from 'vue-router'
import ToastHost from '@/components/ToastHost.vue'
import SupervisorDialog from '@/components/SupervisorDialog.vue'
</script>

<template>
  <RouterView />
  <SupervisorDialog />
  <ToastHost />
</template>
