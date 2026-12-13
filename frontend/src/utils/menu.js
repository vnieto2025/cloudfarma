// Menú lateral exacto (docs/08-navegacion.md §8.1). Cada ítem aparece si el rol tiene alguno de sus permisos
// y si su pantalla ya existe (ruta registrada en el router): las de fases siguientes se suman solas.
export const MENU = [
  { grupo: 'INICIO', items: [{ nombre: 'Tablero', ruta: 'tablero', permisos: ['tablero.ver'] }] },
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
      { nombre: 'Controlados', ruta: 'controlados', permisos: ['ver.datos_sensibles'] },
      { nombre: 'Temperatura', ruta: 'temperatura', permisos: ['inventario.ver'] },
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
