// Menú lateral exacto (docs/08-navegacion.md §8.1). Cada ítem aparece si el rol tiene alguno de sus permisos
// y si su pantalla ya existe (ruta registrada en el router): las de fases siguientes se suman solas.
export const MENU = [
  {
    grupo: 'INICIO',
    items: [
      // Bodega y contador (F3-01 tarea 7.5): quien ve el tablero o vende no lo necesita, salvo el regente, que entra a su inicio
      // de farmacia (F4-01 tarea 3.8) y tiene el tablero justo debajo
      { nombre: 'Inicio', ruta: 'inicio', permisos: ['compras.ver', 'inventario.ver', 'reportes.ver'], salvo: ['tablero.ver', 'caja.vender'],
        roles: ['regente'] },
      { nombre: 'Tablero', ruta: 'tablero', permisos: ['tablero.ver'] },
    ],
  },
  {
    grupo: 'VENDER',
    items: [
      { nombre: 'Caja', ruta: 'caja', permisos: ['caja.vender'] },
      { nombre: 'Clientes', ruta: 'clientes', permisos: ['clientes.ver'] },
      { nombre: 'Créditos', ruta: 'creditos', permisos: ['creditos.ver'] },
      { nombre: 'Promociones', ruta: 'promociones', permisos: ['promociones.ver'] },
    ],
  },
  {
    grupo: 'INVENTARIO',
    items: [
      { nombre: 'Productos', ruta: 'productos', permisos: ['catalogo.ver'] },
      { nombre: 'Compras', ruta: 'compras', permisos: ['compras.ver'] },
      { nombre: 'Lotes y vencimientos', ruta: 'lotes', permisos: ['inventario.ver'] },
      { nombre: 'Ubicaciones', ruta: 'ubicaciones', permisos: ['inventario.ver'] },
    ],
  },
  {
    grupo: 'DINERO',
    items: [
      { nombre: 'Turnos y arqueos', ruta: 'turnos', permisos: ['caja.vender', 'caja.turnos', 'reportes.ver'] },
      { nombre: 'Gastos', ruta: 'gastos', permisos: ['gastos.ver'] },
      { nombre: 'Cartera y pagos', ruta: 'cartera', permisos: ['cartera.ver'] },
    ],
  },
  {
    grupo: 'FARMACIA',
    items: [
      { nombre: 'Controlados', ruta: 'controlados', permisos: ['controlados.ver'] },
      { nombre: 'Temperatura', ruta: 'temperatura', permisos: ['temperatura.ver'] },
      { nombre: 'SISMED', ruta: 'sismed', permisos: ['sismed.ver'] },
      { nombre: 'SISMED', ruta: 'sismed', permisos: ['reportes.ver'] },
    ],
  },
  {
    grupo: 'MÁS',
    items: [
      { nombre: 'Reportes', ruta: 'reportes', permisos: ['reportes.ver'] },
      { nombre: 'Configuración', ruta: 'configuracion', permisos: ['config.empresa', 'config.usuarios', 'config.terminales', 'catalogo.precios', 'facturacion.ver'] },
    ],
  },
]

// Un ítem se ve si su pantalla existe, el rol tiene alguno de sus permisos y ninguno de los de `salvo`
export function itemVisible(item, auth, router) {
  if (!router.hasRoute(item.ruta) || !auth.can(...item.permisos)) return false
  if ((item.roles || []).some((r) => esDeRol(auth, r))) return true
  return !(item.salvo || []).some((p) => auth.can(p))
}

// Rol creado desde una plantilla (regente, bodega...): el inicio del regente depende de la plantilla, no de los permisos sueltos
export function esDeRol(auth, plantilla) {
  return (auth.usuario?.roles || []).some((r) => r.plantilla === plantilla)
}
