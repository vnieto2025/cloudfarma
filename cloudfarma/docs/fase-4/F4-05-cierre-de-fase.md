# F4-05 · Cierre de la fase 4

> Plan: [F4-01](F4-01-plan-de-trabajo.md) · Decisiones: [21-decisiones.md](../21-decisiones.md) (ADR-040 a ADR-047) · Siguiente paso: [F4-04 Plan del piloto](F4-04-plan-del-piloto.md)

Fecha de cierre: 2026-12-25. Estado: **los ocho bloques están construidos y sus pruebas pasan. El piloto todavía no puede arrancar**: faltan el proveedor real de facturación, el hosting y la verificación normativa (sección 6).

Totales: **408 pruebas automáticas** (`backend/probar.py`) y **30 recorridos de interfaz** (`e2e/correr_todo.py --compilado`), todos en verde.

## 1. Lo que entrega la fase

| Bloque | Qué quedó | ADR |
|---|---|---|
| 1 · Dispensaciones y médicos | Controlados con paciente enmascarado, fórmula completa auditada y directorio de médicos | ADR-040 |
| 2 · Libro de controlados | Libro desde el kardex, cierre con huella, saldos, conteo y exportación | ADR-041 |
| 3 · Temperatura e inicio del regente | Tomas por área con novedad obligatoria, alerta de toma faltante, planilla e inicio propio | ADR-042 |
| 4 · SISMED y precio máximo | Archivos de ventas y compras con validaciones; el precio regulado no se puede superar | ADR-043 |
| 5 · Reportes | Reportes esenciales con filtros, favoritos, Excel y PDF | ADR-044 |
| 6 · Tablet y accesibilidad | Las 12 pruebas de la caja con toques en dos motores; revisión AA automática | ADR-045 |
| 7 · Producción | Llaves de acceso, Docker con HTTPS, respaldos cifrados y restauración, correo, consola de soporte y monitoreo | ADR-046 |
| 8 · Puesta en marcha | Migración en un Excel con cuadre, lista calculada desde los datos, guías por rol y medición del piloto | ADR-047 |

## 2. Criterio de salida

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Dispensaciones, libro que cuadra con el conteo, cierre y exportación | Cumplido | `e2e/controlados.py`; `test_controlados.py`, `test_libro_controlados.py` |
| 2 | Tres tomas diarias, novedad fuera de rango y aviso de toma faltante | Cumplido | `e2e/temperatura.py`; `test_temperatura.py` |
| 3 | Archivo SISMED sin digitar y validaciones | Cumplido con la plantilla propuesta; el formato oficial sigue [POR VERIFICAR] | `e2e/sismed.py`; `test_sismed.py` |
| 4 | Reportes esenciales en Excel y PDF para dueño y contador | Cumplido | `e2e/reportes.py`; `test_reportes.py` |
| 5 | Las 12 pruebas de la caja en tablet | Cumplido en emulación; falta un iPad físico | `e2e/tablet_completo.py`, `e2e/tablet_webkit.py` |
| 6 | Servidor de producción con HTTPS, respaldos, correo y llaves | **Parcial**: se arma y se restaura en GitHub Actions; no hay servidor contratado ni correo real probado | `produccion.yml`; `test_respaldo.py`, `test_llaves.py`, `e2e/produccion.py` |
| 7 | RLS en las tablas nuevas y documentos de solo inserción | Cumplido | `test_esquema.py` |
| 8 | Pruebas y recorridos en verde | Cumplido | Totales de arriba |

## 3. Pruebas del bloque 8

| Prueba | Evidencia |
|---|---|
| La droguería de ejemplo queda con inventario, cartera y bancos cuadrados | `test_migracion.py::test_migrar_una_drogueria_deja_inventario_cartera_y_bancos_cuadrados` |
| El primer arqueo cuadra | `e2e/piloto.py`: droguería nueva, migración, primera venta de $27.000 y cierre con diferencia cero |
| Revisar no guarda nada; una falla a mitad de la carga tampoco | `test_revisar_dice_los_errores_de_todas_las_hojas_y_no_guarda_nada`, `test_una_falla_inesperada_no_deja_nada` |
| Corregir y volver a subir no duplica | `test_corregir_y_volver_a_subir_carga_solo_lo_que_falta` |
| Los saldos iniciales se abonan y se pagan | `test_los_saldos_iniciales_se_abonan_y_se_pagan` |
| El archivo queda cifrado y fuera de `/media` | `test_migracion_en_segundo_plano_y_archivo_cifrado` |

**Corregido en este bloque:** los importadores de fases anteriores leían un precio o costo con decimales de Excel (8900,5) como 89.005. Los datos importados así antes de esta fecha se deben revisar.

## 4. Seguridad

Revisión completa en [F4-03](F4-03-revision-de-seguridad.md). Las rutas del bloque 8 piden `config.empresa` y entran en el recorrido de aislamiento de `test_seguridad.py`. El Excel de la migración y su reporte de errores se guardan cifrados. La medición del piloto no lleva datos de clientes, pacientes ni cajeros.

## 5. Rendimiento

Medido en el equipo de desarrollo; falta repetirlo en el servidor contratado.

Con `backend/pruebas_carga.py` (6.000 productos, 20.000 lotes, 13.575 ventas en 90 días):

| Caso | Mediana | p95 | Meta |
|---|---:|---:|---|
| Buscar por nombre, principio o código | 58–80 ms | 62–87 ms | < 200 ms |
| Catálogo de la caja | 1.526 ms | 1.639 ms | < 3 s |
| Tablero | 74 ms | 88 ms | < 1 s |
| Reporte más lento (Ventas perdidas) | 244 ms | 252 ms | < 2 s |
| Medición del piloto | 126 ms | 131 ms | < 2 s |

La migración tarda unos 16 ms por producto con su lote, medida con 1.000 productos y 166 clientes. Con 6.000 productos serían unos 100 segundos para revisar y otros 100 para cargar (**estimado, no medido completo**). Corre en segundo plano y muestra el avance.

## 6. Pendientes

### Impiden arrancar el piloto

| Tema | Quién |
|---|---|
| Conector del proveedor real de facturación (P-01) | Dueño del producto elige; desarrollo lo construye |
| Contratar el hosting, instalar y probar allí respaldo, correo y HTTPS | Dueño del producto y desarrollo |
| Verificación normativa: controlados, SISMED, temperatura (P-03) | Dueño del producto con un asesor farmacéutico |
| Elegir las droguerías y firmar el acuerdo | Dueño del producto |

### Se cierran con el piloto

| Tema | Dónde |
|---|---|
| Migrar la exportación real de un sistema anterior | Primera droguería |
| Facturas XML reales de 3 a 5 distribuidoras | Primera droguería |
| iPad físico, VoiceOver, lector e impresora reales | Primera droguería |
| Umbrales de alertas, metas de medición, verificaciones del contador (P-10) | Revisión semanal |

### Decisiones abiertas

| Tema | Detalle |
|---|---|
| El repositorio de GitHub es público | Decidir si pasa a privado |
| Qué bloquea una droguería «suspendida» | Hoy deja ingresar y vender, y detiene los procesos automáticos ([F4-02](F4-02-despliegue-y-respaldos.md)); falta decidir si debe bloquear más |
| Plazos de conservación de datos (P-09) | Con legal |
| Prueba de intrusión externa | Decidir si se hace antes del piloto |
| CVE-2026-137940 de Pillow | Sin corrección publicada al 2026-12-25; el módulo afectado no se usa |
