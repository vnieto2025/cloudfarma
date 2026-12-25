# F4-03 · Revisión de seguridad antes del piloto

> Hecha el 2026-12-25 por desarrollo. No reemplaza una prueba de intrusión externa.

| Tema | Resultado |
|---|---|
| Aislamiento entre droguerías | `test_seguridad.py` recorre todas las rutas, también las de la consola. Un token de droguería no sirve en `/soporte` ni al revés |
| Encabezados | HSTS, política de contenido (CSP), sin incrustar en otros sitios. Los recorridos corren también con esa política (`correr_todo.py --compilado`) |
| Cookie de sesión | `HttpOnly`, `SameSite=Strict` y `Secure` en producción. Sin `PUBLIC_URL` con https el backend no arranca |
| CORS | Solo la dirección pública |
| Límite por IP | 30 intentos cada 5 minutos por ruta. **Corregido:** se podía evadir escribiendo un `X-Forwarded-For` propio |
| Llaves de acceso | Retos de un solo uso, 5 minutos, ligados a la persona y al dominio; exigen huella, rostro o PIN |
| Correos | Una sola plantilla que escapa los nombres. **Corregido:** en producción la API nunca devuelve los enlaces de clave, aunque falte el SMTP |
| Registro de errores | Sin datos de la petición; correos y números largos tapados. **Corregido:** los errores de SQL ya no llevan valores al registro |
| Secretos | Las claves actuales no aparecen en la historia de git |
| Dependencias de la interfaz | `pnpm audit`: sin vulnerabilidades conocidas |
| Dependencias del backend | `pip-audit`: una, en Pillow 13.0.0 (CVE-2026-137940, módulo ImageMath), sin versión corregida. CloudFarma no usa ese módulo y ahora solo abre JPG, PNG y WebP |

## Pendiente

1. **El repositorio de GitHub es público.** Cualquiera puede leer el código y las decisiones del negocio. Decide el dueño del producto si pasa a privado.
2. Cambiar todas las claves de desarrollo: producción usa las suyas (`openssl rand -hex 32`).
3. Actualizar Pillow cuando salga la corrección y repetir `pip-audit` y `pnpm audit` antes de cada versión.
4. Las fuentes se cargan de Google Fonts: Google ve la IP de cada equipo. Se pueden servir desde CloudFarma.
5. Prueba de intrusión externa [POR VERIFICAR si se hace antes del piloto].
