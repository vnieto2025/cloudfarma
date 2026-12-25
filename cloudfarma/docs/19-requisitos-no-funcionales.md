> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 19. Requisitos no funcionales y metas

| Área | Meta |
|---|---|
| Rendimiento de caja | Escaneo → línea < 100 ms; venta típica < 15 s; 0 escaneos perdidos |
| Disponibilidad | ≥ 99,5 % mensual de la nube; la caja sigue vendiendo sin internet |
| Respuesta de la API | p95 < 300 ms en operaciones de caja |
| Reportes | p95 < 2 s con 6.000 productos y 90 días de ventas (propuesta de desarrollo, [POR VERIFICAR] con los pilotos) |
| Capacidad | 6.000+ productos por sede sin degradación en la caja |
| Sincronización | Ventas sin conexión sincronizadas en < 1 min al reconectar |
| Seguridad | 2FA para administradores, RLS, cifrado en tránsito y en reposo, auditoría |
| Respaldos | Diarios, con restauración probada mensualmente |
| Accesibilidad | Contraste AA, navegación por teclado en escritorio, áreas táctiles de 44 px en tablet |
| Compatibilidad | Chrome y Edge recientes en Windows 10+; Chrome en Android; Safari en iPad (sin impresión silenciosa) |
| Soporte | Diagnóstico de lector e impresora en Configuración; página de estado |
