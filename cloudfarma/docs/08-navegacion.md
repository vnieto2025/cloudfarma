> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 8. Navegación y estructura de pantallas

### 8.1 Menú lateral (exacto)

Fondo `#0F2A24`, ancho 248 px. De arriba abajo:

1. Logo: cuadro menta `#2BB596` con "+" y texto **CloudFarma** (Space Grotesk 20 px).
2. Selector de empresa y sede: "Droguería La Salud / Sede Centro ▾".
3. Grupos (título en mayúsculas 11 px `#8FB0A7`):

| Grupo | Ítems |
|---|---|
| **INICIO** | Tablero |
| **VENDER** | Caja · Clientes · Créditos · *(Promociones, recomendado moverla aquí desde Configuración)* |
| **INVENTARIO** | Productos · Compras · Lotes y vencimientos · Ubicaciones |
| **DINERO** | Turnos y arqueos · Gastos · Cartera y pagos |
| **FARMACIA** | Controlados · Temperatura · SISMED |
| **MÁS** | Reportes · Configuración |

4. Al final: botón **"Hablar con soporte"** (fondo menta, ícono de chat).

Ítem activo: fondo `#2BB596`, texto `#0F2A24` 600. El menú respeta los permisos: lo que el rol no puede ver no aparece.

### 8.2 Estructura común de una página de módulo

Todas las pantallas de módulo (sección 11) siguen el mismo esquema de los bocetos:

```
┌─────────┬──────────────────────────────────────────────────────────────┐
│         │ Grupo · contexto (13 px apagado)                [Secund.] [Principal] │
│  MENÚ   │ Título de la página (Space Grotesk 28 px)                         │
│ LATERAL │ Subtítulo con el dato clave (14 px apagado)                       │
│         ├──────────────────────────────────────────────────────────────┤
│         │ [Banner opcional: aviso o "por verificar"]                     │
│         │ [Buscador 340 px] [Chip activo] [Chip] [Chip] …                │
│         │ [KPI] [KPI] [KPI] [KPI]   ← 4 indicadores con comparación      │
│         │ ┌──────────── Tabla principal (2/3) ──────┐ ┌─ Panel (1/3) ─┐ │
│         │ │ Encabezado gris, filas con badges,       │ │ Detalle del   │ │
│         │ │ fila seleccionada resaltada              │ │ registro      │ │
│         │ └──────────────────────────────────────────┘ │ seleccionado, │ │
│         │                                              │ acciones      │ │
│         │                                              └───────────────┘ │
└─────────┴──────────────────────────────────────────────────────────────┘
```

Padding de contenido: 24 px arriba, 28 px a los lados; separación entre bloques de 16 px.

### 8.3 Mapa de pantallas

| Ruta | Pantalla | Sección |
|---|---|---|
| `/` | Tablero | 10 |
| `/caja` | Caja (venta) | 9 |
| `/clientes` | Clientes | 11.1 |
| `/creditos` | Créditos | 11.2 |
| `/productos` | Productos | 11.3 |
| `/compras` | Compras | 11.4 |
| `/lotes` | Lotes y vencimientos | 11.5 |
| `/ubicaciones` | Ubicaciones | 11.6 |
| `/turnos` | Turnos y arqueos | 11.7 |
| `/gastos` | Gastos | 11.8 |
| `/cartera` | Cartera y pagos | 11.9 |
| `/controlados` | Controlados | 11.10 |
| `/temperatura` | Temperatura | 11.11 |
| `/sismed` | SISMED | 11.12 |
| `/reportes` | Reportes | 11.13 |
| `/configuracion/*` | Configuración | 11.14 |
| `/promociones` | Promociones | 12 |
| `/c/{token}` | Comprobante público (cliente) | 9.12 |
