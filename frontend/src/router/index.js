import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { MENU } from '@/utils/menu'
import AppLayout from '@/layouts/AppLayout.vue'

// Cada pantalla declara en meta.permisos lo que exige (basta uno); el backend lo vuelve a verificar
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/ingresar', name: 'ingresar', component: () => import('@/views/IngresarView.vue'), meta: { publica: true } },
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', name: 'tablero', component: () => import('@/views/TableroView.vue'), meta: { permisos: ['tablero.ver'] } },
        { path: 'inicio', name: 'inicio', component: () => import('@/views/InicioView.vue') },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

// Primera pantalla del menú que el usuario puede abrir; si no hay ninguna, la de bienvenida
export function primeraPantalla(auth) {
  for (const grupo of MENU) {
    const item = grupo.items.find((i) => router.hasRoute(i.ruta) && auth.can(...i.permisos))
    if (item) return { name: item.ruta }
  }
  return { name: 'inicio' }
}

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.iniciar()
  if (to.meta.publica) {
    return to.name === 'ingresar' && auth.autenticado ? primeraPantalla(auth) : true
  }
  if (!auth.autenticado) {
    return { name: 'ingresar', query: to.fullPath !== '/' ? { r: to.fullPath } : {} }
  }
  const permisos = to.matched.flatMap((r) => r.meta.permisos || [])
  if (permisos.length && !auth.can(...permisos)) return primeraPantalla(auth)
  return true
})

export default router
