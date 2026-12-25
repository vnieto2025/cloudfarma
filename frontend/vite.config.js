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
  // Los recorridos corren varios servidores a la vez: cada uno con su propia caché de dependencias
  cacheDir: process.env.VITE_CACHE || 'node_modules/.vite',
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  // Versión compilada con la política de contenido de producción (recorridos con --compilado)
  preview: {
    headers: process.env.VITE_CSP ? { 'Content-Security-Policy': process.env.VITE_CSP } : {},
    proxy: { '/api': { target: process.env.VITE_BACKEND || 'http://localhost:8001', changeOrigin: true, rewrite: (path) => path.replace(/^\/api/, '') } },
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
