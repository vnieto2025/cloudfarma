import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { MENU, itemVisible } from '@/utils/menu'
import AppLayout from '@/layouts/AppLayout.vue'

// Cada pantalla declara en meta.permisos lo que exige (basta uno); el backend lo vuelve a verificar
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/ingresar', name: 'ingresar', component: () => import('@/views/IngresarView.vue'), meta: { publica: true } },
    { path: '/clave', name: 'clave', component: () => import('@/views/ClaveView.vue'), meta: { publica: true, abierta: true } },
    { path: '/rescate', name: 'rescate', component: () => import('@/views/RescateView.vue'), meta: { publica: true, abierta: true } },
    { path: '/estado', name: 'estado', component: () => import('@/views/EstadoView.vue'), meta: { publica: true, abierta: true } },
    // Consola del equipo de CloudFarma: tiene su propia sesión
    { path: '/soporte', name: 'soporte', component: () => import('@/views/SoporteView.vue'), meta: { publica: true, abierta: true } },
    { path: '/registro', name: 'registro', component: () => import('@/views/RegistroView.vue'), meta: { publica: true } },
    // La caja ocupa toda la pantalla (09-caja §9.1): sin menú lateral
    { path: '/caja', name: 'caja', component: () => import('@/views/CajaView.vue'), meta: { permisos: ['caja.vender'] } },
    { path: '/c/:token', name: 'comprobante', component: () => import('@/views/ComprobanteView.vue'), meta: { publica: true, abierta: true } },
    { path: '/a/:token', name: 'comprobante-abono', component: () => import('@/views/ComprobanteAbonoView.vue'), meta: { publica: true, abierta: true } },
    { path: '/registro/verificar', name: 'registro-verificar', component: () => import('@/views/RegistroView.vue'), meta: { publica: true, abierta: true } },
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', name: 'tablero', component: () => import('@/views/TableroView.vue'), meta: { permisos: ['tablero.ver'] } },
        { path: 'inicio', name: 'inicio', component: () => import('@/views/InicioView.vue') },
        { path: 'cuenta', name: 'cuenta', component: () => import('@/views/CuentaView.vue') },
        {
          path: 'configuracion',
          component: () => import('@/views/ConfiguracionView.vue'),
          meta: { permisos: ['config.empresa', 'config.usuarios', 'config.terminales', 'catalogo.precios', 'facturacion.ver'] },
          children: [
            { path: '', name: 'configuracion', redirect: () => primeraPestana(useAuthStore()) },
            { path: 'puesta-en-marcha', name: 'config-puesta-en-marcha', component: () => import('@/views/config/ConfigPuestaEnMarcha.vue'), meta: { permisos: ['config.empresa'] } },
            { path: 'empresa', name: 'config-empresa', component: () => import('@/views/config/ConfigEmpresa.vue'), meta: { permisos: ['config.empresa'] } },
            { path: 'sedes', name: 'config-sedes', component: () => import('@/views/config/ConfigSedes.vue'), meta: { permisos: ['config.empresa'] } },
            { path: 'terminales', name: 'config-terminales', component: () => import('@/views/config/ConfigTerminales.vue'), meta: { permisos: ['config.terminales'] } },
            { path: 'diagnostico', name: 'config-diagnostico', component: () => import('@/views/config/ConfigDiagnostico.vue'), meta: { permisos: ['config.terminales'] } },
            { path: 'impuestos', name: 'config-impuestos', component: () => import('@/views/config/ConfigImpuestos.vue'), meta: { permisos: ['config.empresa', 'catalogo.precios'] } },
            { path: 'facturacion', name: 'config-facturacion', component: () => import('@/views/config/ConfigFacturacion.vue'), meta: { permisos: ['facturacion.ver'] } },
            { path: 'usuarios', name: 'config-usuarios', component: () => import('@/views/config/ConfigUsuarios.vue'), meta: { permisos: ['config.usuarios'] } },
          ],
        },
        { path: 'productos', name: 'productos', component: () => import('@/views/ProductosView.vue'), meta: { permisos: ['catalogo.ver'] } },
        { path: 'turnos', name: 'turnos', component: () => import('@/views/TurnosView.vue'), meta: { permisos: ['caja.vender', 'caja.turnos', 'reportes.ver'] } },
        { path: 'clientes', name: 'clientes', component: () => import('@/views/ClientesView.vue'), meta: { permisos: ['clientes.ver'] } },
        { path: 'promociones', name: 'promociones', component: () => import('@/views/PromocionesView.vue'), meta: { permisos: ['promociones.ver'] } },
        { path: 'controlados', name: 'controlados', component: () => import('@/views/ControladosView.vue'), meta: { permisos: ['controlados.ver'] } },
        { path: 'temperatura', name: 'temperatura', component: () => import('@/views/TemperaturaView.vue'), meta: { permisos: ['temperatura.ver'] } },
        { path: 'sismed', name: 'sismed', component: () => import('@/views/SismedView.vue'), meta: { permisos: ['sismed.ver'] } },
        { path: 'reportes', name: 'reportes', component: () => import('@/views/ReportesView.vue'), meta: { permisos: ['reportes.ver'] } },
        { path: 'reportes/:clave', name: 'reporte', component: () => import('@/views/ReporteView.vue'), meta: { permisos: ['reportes.ver'] } },
        { path: 'gastos', name: 'gastos', component: () => import('@/views/GastosView.vue'), meta: { permisos: ['gastos.ver'] } },
        { path: 'cartera', name: 'cartera', component: () => import('@/views/CarteraView.vue'), meta: { permisos: ['cartera.ver'] } },
        { path: 'creditos', name: 'creditos', component: () => import('@/views/CreditosView.vue'), meta: { permisos: ['creditos.ver'] } },
        { path: 'compras', name: 'compras', component: () => import('@/views/ComprasView.vue'), meta: { permisos: ['compras.ver'] } },
        { path: 'lotes', name: 'lotes', component: () => import('@/views/LotesView.vue'), meta: { permisos: ['inventario.ver'] } },
        { path: 'ubicaciones', name: 'ubicaciones', component: () => import('@/views/UbicacionesView.vue'), meta: { permisos: ['inventario.ver'] } },
        { path: 'conteos/:id', name: 'conteo', component: () => import('@/views/ConteoView.vue'), meta: { permisos: ['inventario.contar', 'inventario.cerrar_conteo'] } },
        { path: 'productos/:id/kardex', name: 'kardex', component: () => import('@/views/KardexView.vue'), meta: { permisos: ['inventario.ver'] } },
        { path: 'auditoria', name: 'auditoria', component: () => import('@/views/AuditoriaView.vue'), meta: { permisos: ['auditoria.ver'] } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

function primeraPestana(auth) {
  if (auth.can('config.usuarios')) return { name: 'config-usuarios' }
  if (auth.can('config.empresa')) return { name: 'config-empresa' }
  if (auth.can('config.terminales')) return { name: 'config-terminales' }
  if (auth.can('facturacion.ver') && !auth.can('catalogo.precios')) return { name: 'config-facturacion' }
  return { name: 'config-impuestos' }
}

// Primera pantalla del menú que el usuario puede abrir (F3-01 tarea 7.5): el tablero si lo ve, la caja si vende, el inicio
// de su rol (bodega, contador) o, si no hay ninguna, la de bienvenida
export function primeraPantalla(auth) {
  for (const grupo of MENU) {
    const item = grupo.items.find((i) => itemVisible(i, auth, router))
    if (item) return { name: item.ruta }
  }
  return { name: 'inicio' }
}

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.iniciar()
  if (to.meta.publica) {
    return !to.meta.abierta && auth.autenticado ? primeraPantalla(auth) : true
  }
  if (!auth.autenticado) {
    return { name: 'ingresar', query: to.fullPath !== '/' ? { r: to.fullPath } : {} }
  }
  const permisos = to.matched.flatMap((r) => r.meta.permisos || [])
  if (permisos.length && !auth.can(...permisos)) return primeraPantalla(auth)
  return true
})

export default router
