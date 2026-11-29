# F1-06 · Cierre de la fase 1

> Plan: [F1-05](F1-05-plan-de-trabajo.md) · Decisiones: [21-decisiones.md](../21-decisiones.md) (ADR-012 a ADR-023)

Fecha de cierre: 2026-11-29. Estado: **criterio de salida cumplido**, con los pendientes de la sección 5.

## 1. Criterio de salida (F1-05)

| # | Criterio | Evidencia |
|---|---|---|
| 1 | Una empresa nueva se registra, su administrador entra con 2FA y empareja una terminal | `test_plataforma.py::test_alta_de_empresa_completa`, `::test_terminal_emparejar_verificar_y_revocar`; recorrido `e2e/plataforma.py` (registro de «Droguería El Prado», 2FA y emparejar «Caja 1 · computador») |
| 2 | Usuarios con roles; un cajero recibe `REQUIERE_SUPERVISOR` donde corresponde y la autorización funciona | `test_plataforma.py::test_autorizacion_del_supervisor`, `test_operaciones.py::test_bodega_ajusta_con_supervisor`; recorrido `e2e/operaciones.py` (ventana del supervisor en una merma de Bodega) |
| 3 | Productos manuales y desde el catálogo maestro, con presentaciones, códigos internos impresos y fotos | `test_catalogo.py` (14 pruebas); recorrido `e2e/catalogo.py` (escaneo de un código del maestro, foto y etiquetas EAN-13) |
| 4 | Importación de 1.000 productos con errores controlados y su reporte | `test_importacion.py::test_mil_filas_con_tres_malas_importa_novecientas_noventa_y_siete` (997 importados, archivo de errores con fila, columna y motivo) |
| 5 | Inventario inicial por lote y ubicación en formato «cajas + u» | `test_inventario_api.py::test_carga_inicial_cajas_mas_sueltas_e_idempotencia`, `test_operaciones.py::test_importar_inventario_inicial`; recorrido `e2e/operaciones.py` |
| 6 | Ajustes, mermas, traslados (también entre sedes) y conteos, en kardex y auditoría | `test_operaciones.py` (8 pruebas); recorrido `e2e/operaciones.py` |
| 7 | Pasan las pruebas obligatorias de F1-01 §7, F1-02 §10, F1-03 §10 y F1-04 §12 | Sección 2 |
| 8 | La interfaz coincide con el sistema de diseño y los bocetos | Capturas de los recorridos en `e2e/capturas/` (tablero, configuración, productos, ubicaciones, lotes, conteo, kardex), comparadas con `imagenes/` |

Totales: **136 pruebas automáticas** (`backend/tests`) y **5 recorridos de interfaz** (`e2e/correr_todo.py`), todos en verde.

## 2. Pruebas obligatorias

| Documento | Prueba | Dónde |
|---|---|---|
| F1-01 §7.1 | Con la empresa A no se ve ni se inserta nada de B (todas las tablas) | `test_esquema.py::test_con_empresa_a_no_se_ve_nada_de_b` (parametrizada sobre todas las tablas con `empresa_id`), `::test_no_se_puede_insertar_en_otra_empresa` |
| F1-01 §7.2 | UPDATE y DELETE fallan en movimiento, auditoría, ajuste e historial de precios | `test_esquema.py::test_auditoria_es_solo_insercion`, `::test_el_trigger_frena_tambien_al_duenio_de_las_tablas`, `test_inventario.py::test_movimientos_y_ajustes_no_se_modifican`, `test_catalogo.py::test_cambio_de_precio_deja_historial…` |
| F1-01 §7.3 | DELETE en maestros falla con mensaje de inactivar | `test_esquema.py::test_maestros_no_se_borran`, `test_catalogo.py::test_inactivar_con_historia_y_borrar_imposible` |
| F1-01 §7.4–7.6 | Cuarentena no vendible · movimiento sin motivo · código repetido | Restricciones `ck_ubicacion_no_vendible`, `ck_movimiento_motivo`, `UNIQUE (empresa_id, codigo)`; `test_catalogo.py::test_codigo_repetido_en_la_empresa_y_permitido_en_otra` |
| F1-02 §10.1 | Ningún endpoint entrega datos de otra empresa | `test_seguridad.py::test_ningun_endpoint_entrega_datos_de_otra_empresa` (recorre las 112 rutas POST con la sesión de B y los identificadores de A, con control positivo) |
| F1-02 §10.2 | Refresh reutilizado cierra la sesión | `test_auth.py::test_refresh_rota_y_el_reusado_cierra_la_sesion` |
| F1-02 §10.3–10.4 | Supervisor: token vencido, usado o de otra acción falla; nadie se autoriza a sí mismo | `test_plataforma.py::test_autorizacion_del_supervisor`, `test_esquema.py::test_supervisor_no_se_autoriza_a_si_mismo` |
| F1-02 §10.5 | Terminal revocada deja de operar | `test_plataforma.py::test_terminal_emparejar_verificar_y_revocar` |
| F1-02 §10.6 | Sin `ver.costos` no llega el costo | `test_plataforma.py::test_sin_ver_costos_no_llegan_los_costos`, `test_inventario_api.py::test_permisos_de_inventario`, `test_operaciones.py::test_kardex…` |
| F1-02 §10.7 | Cada acción deja su auditoría | Verificado en las pruebas de cada módulo (`auditoria/list` por acción) |
| F1-03 §10 | EAN-13, duplicados, maestro, firma de equivalencia, exclusión manual, costos ocultos, importación, inactivar | `test_catalogo.py`, `test_importacion.py` |
| F1-04 §12.1 | Ejemplos de cajas abiertas de §5.5 exactos | `test_inventario.py::test_ejemplos_de_cajas_abiertas` |
| F1-04 §12.2–12.4 | FEFO, lote vencido y cuarentena no se asignan | `test_inventario.py::test_fefo_y_prioridad_de_ubicacion`, `::test_lote_vencido_y_cuarentena_no_se_asignan` |
| F1-04 §12.5 | 20 salidas simultáneas sobre 10 unidades: 10 pasan, existencia 0, nunca negativa | `test_inventario.py::test_veinte_ventas_simultaneas_sobre_diez_unidades` |
| F1-04 §12.6 | Invariante de caja abierta (Hypothesis) | `test_inventario.py::test_invariante_de_caja_abierta` |
| F1-04 §12.7 | Consistencia tras 1.000 operaciones aleatorias | `test_inventario.py::test_mil_operaciones_aleatorias_cuadran` |
| F1-04 §12.8 | Movimiento y ajuste inmutables | `test_inventario.py::test_movimientos_y_ajustes_no_se_modifican` |
| F1-04 §12.9 | Traslado entre sedes: en tránsito no vendible; al recibir, mismo lote y vencimiento | `test_operaciones.py::test_traslado_interno_y_entre_sedes` |
| F1-04 §12.10 | Conteo ciego: el contador no recibe lo del sistema antes del cierre | `test_operaciones.py::test_conteo_ciego_con_cierre_por_diferencias` |
| F1-04 §12.11 | Costo promedio ponderado; la salida registra ese costo | `test_inventario.py::test_costo_promedio_ponderado` |
| F1-04 §12.12 | Ubicación incompatible falla con mensaje claro | `test_inventario.py::test_ubicacion_incompatible` |

## 3. Revisión de seguridad (OWASP básico)

| Tema | Estado |
|---|---|
| **Control de acceso** | Permiso verificado en el backend en cada ruta (`JWTBearer(permisos)`); autorización del supervisor de un solo uso ligada al permiso, la entidad y quien la pidió. Prueba que **ninguna ruta de negocio responde sin sesión**. |
| **Aislamiento entre empresas** | Doble capa: consultas filtradas por empresa y **RLS forzado** en todas las tablas con `empresa_id`; la API corre con `cf_app` sin `BYPASSRLS`. Prueba que recorre todas las rutas. Funciones `SECURITY DEFINER` mínimas (`ingreso_empresas`, `nit_registrado`, `empresas_para_procesos`) que solo devuelven identificadores. |
| **Autenticación** | Argon2id; clave mínima 10 caracteres y sin claves comunes; bloqueo por usuario (5 → 15 min, 10 → administrador); **límite por IP** en rutas sin sesión; 2FA TOTP obligatorio para administradores con códigos de un solo uso; token de acceso de 10 minutos; refresh rotativo en cookie `httpOnly`/`SameSite=Strict`/`Secure` con detección de reutilización; mensajes de error que no revelan si el correo existe. |
| **Datos sensibles** | Secretos TOTP cifrados; en la base solo hashes de refresh, enlaces, códigos y tokens de terminal; prueba de que ninguna respuesta trae hashes ni secretos; costos ocultos por permiso en el servidor; logs sin claves ni tokens. |
| **Inyección** | Consultas con parámetros (SQLAlchemy y `text()` con parámetros); los pocos SQL armados con f-string solo concatenan fragmentos fijos del código. Validación de entrada por ruta (`Rules`). |
| **Archivos** | Imágenes regeneradas en WebP (descarta contenido extra); documentos aceptados por firma de bytes (PDF, PNG, JPG); límite de 5 MB y de píxeles; nombres aleatorios de 128 bits; `nosniff`; sin SVG subidos por usuarios. |
| **Excel** | La exportación escribe texto como texto (nunca fórmulas: `=`, `+`, `-`, `@`). |
| **Encabezados** | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store` en la API. |
| **Integridad** | Movimientos, ajustes, auditoría, parámetros e historial de precios de solo inserción por trigger; `Idempotency-Key` en las escrituras de inventario. |
| **Auditoría** | Todas las acciones de F1-02 §7 y las de inventario, con usuario, IP, terminal y autorización del supervisor. |

## 4. Pruebas de carga

`backend/pruebas_carga.py` arma una base aparte con **6.000 productos** (12.000 presentaciones y códigos) y **20.000 lotes**
con existencias, y mide 30 veces cada ruta a través de la aplicación (sesión, RLS y serialización incluidas).
Resultado en el equipo de desarrollo (Windows, PostgreSQL 18 local):

| Caso | Mediana | p95 |
|---|---:|---:|
| Buscar por nombre («ibupro») | 81 ms | 92 ms |
| Buscar por principio activo («losartán») | 81 ms | 87 ms |
| Buscar por código de barras | 62 ms | 67 ms |
| Escanear código (resolver) | 13 ms | 16 ms |
| Lista de productos, página 2 | 68 ms | 72 ms |
| Lotes y vencimientos (20.000 lotes) | 155 ms | 174 ms |
| Lotes por vencer | 186 ms | 198 ms |

**Búsqueda < 200 ms en el servidor: cumple.** La prueba encontró que Lotes y vencimientos tardaba 5,4 s con 20.000 lotes
(se armaba en Python); se reescribió en una sola consulta.

## 5. Pendientes que pasan a la siguiente fase

| Pendiente | Motivo | Dónde |
|---|---|---|
| Llaves de acceso (WebAuthn) para terminales de PC y para el supervisor | Hoy las terminales usan token de dispositivo y el supervisor correo + clave + TOTP | ADR-016 |
| Módulo de alertas (doc 13) | Las alertas del proceso nocturno y de autorizaciones fallidas quedan en la auditoría | ADR-019, ADR-022 |
| Consola de soporte de CloudFarma (empresas, estados, rescate de administradores, curaduría del maestro) | Pospuesta por el dueño del producto | — |
| Fuente oficial del catálogo maestro | Decisión P-06 | 21-decisiones |
| Redis (caché de parámetros y límite por IP con varias instancias) y almacenamiento S3 | No se necesitan con una instancia | ADR-016 |
| Liquidación automática por vencimiento | Fase de promociones | modulos/11-05 |
| Botón «Hablar con soporte» | Falta el canal (`VITE_SOPORTE_URL`) | — |
