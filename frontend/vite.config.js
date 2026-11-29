import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

// En desarrollo la API va por el mismo origen (/api -> backend): la cookie del refresh es SameSite=Strict
export default defineConfig({
  plugins: [
    vue(),
    vueDevTools(),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  // 5174 y 8001: no chocan con RestaurantERP (5173 y 8000) si ambos corren en el mismo equipo
  server: {
    port: 5174,
    proxy: {
      '/api': {
        target: process.env.VITE_BACKEND || 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
