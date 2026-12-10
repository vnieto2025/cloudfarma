import './assets/main.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')

// PWA: la aplicación abre sin internet (09-caja §9.14). En desarrollo solo con VITE_SW=1 (recorridos de prueba)
if ('serviceWorker' in navigator && (import.meta.env.PROD || import.meta.env.VITE_SW === '1')) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}
