# F4-01 · Plan de trabajo de la fase 4: farmacia y piloto

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Roadmap: [20-roadmap.md](../20-roadmap.md) · Alcance: [03-alcance-por-fases.md](../03-alcance-por-fases.md) · Normativa: [17-normativa.md](../17-normativa.md) · Pendientes de la fase 3: [F3-02 §6](../fase-3/F3-02-cierre-de-fase.md) · Bocetos: [bocetos/](../bocetos/README.md)

Plan propuesto por desarrollo (2026-12-24), en el mismo formato que [F3-01](../fase-3/F3-01-plan-de-trabajo.md). Cada bloque termina con pruebas automáticas, recorridos de interfaz y commit.

**Meta de la fase (roadmap, fase 4 «Farmacia MVP»):** CloudFarma queda listo para un **piloto con 1 a 3 droguerías**. Se agrega lo que es propio de la farmacia (controlados con su libro, temperatura y humedad, SISMED), los reportes esenciales y la caja en tablet probada de punta a punta. Además se prepara la plataforma para producción: llaves de acceso, respaldos probados, correo real, soporte y despliegue.

Mucho de esta fase depende de la normativa (P-03) y del proveedor real de facturación (P-01). La regla de siempre: lo normativo queda **configurable** y marcado [POR VERIFICAR], y no se inventa. Cada bloque se puede construir y probar sin esas respuestas. Lo que sí debe estar resuelto **antes de iniciar el piloto** está en la sección «Decisiones».

### Lo que ya existe y se reutiliza

| Pieza | Desde | Uso en esta fase |
|---|---|---|
| `medico`, `formula`, `formula_linea` (paciente y recetario cifrados, foto privada) | ADR-028 | Dispensaciones y directorio de médicos del bloque 1 |
| La caja no cobra un controlado sin fórmula completa (RN-CTR-01) | ADR-028 | Ya cumplido; el bloque 1 solo lo verifica con la pantalla nueva |
| `producto.libro_grupo`, condición de ubicación `control_especial` | Fase 1 | Libro por grupo (RN-CTR-03) y ubicación obligatoria (RN-CTR-02) |
| Controlados excluidos de promociones (RN-PRM-03) | ADR-038 | Sin cambios |
| `producto_maestro.cum` | Fase 1 | Código CUM para SISMED |
| `equivalencia_manual`, `venta_perdida` | Fases 1 y 2 | Reportes de ventas perdidas y equivalencias (bloque 5) |
| Conteos físicos y kardex | Fase 1 | Conteo de controlados contra el libro (bloque 2) |
| `usuario_webauthn` (tabla creada, sin uso) | Fase 1 | Llaves de acceso (bloque 7) |
| `Utils/pdf.py`, exportes a Excel | ADR-039 | Planillas, libros y reportes |
| Tabla `alerta` y `ServicioAlertas` | ADR-039 | Alertas de temperatura, diferencias del libro y SISMED |

## Bloque 1 · Controlados: dispensaciones y médicos

Documento: [11-10 Controlados](../modulos/11-10-controlados.md) · Boceto 20.

**Estado: listo (2026-12-24).** Decisiones en ADR-040; pruebas en `backend/tests/test_controlados.py` y el recorrido `e2e/controlados.py`. Controlados queda en el grupo Farmacia del menú. Los grupos de libro se asignan en la ficha del producto. Las pestañas de libro y saldos pasan al bloque 2.

| # | Tarea |
|---|---|
| 1.1 | Pantalla **Controlados** (grupo Farmacia del menú, ver Decisiones) con el banner azul «los datos obligatorios, el formato del libro y los reportes se ajustan a la norma vigente [POR VERIFICAR]» y sus cuatro pestañas. Este bloque hace *Dispensaciones* y *Médicos prescriptores* |
| 1.2 | Indicadores: productos controlados, dispensaciones del mes, fórmulas con foto, diferencias en conteo (esta última se llena en el bloque 2) |
| 1.3 | Tabla de **dispensaciones** con fecha, medicamento, lote, cantidad, paciente **enmascarado**, médico (con registro), número de fórmula y foto, y quién dispensó. Filtros por fecha, producto, médico y sede. Ver el paciente completo o la foto exige `ver.datos_sensibles` y queda en la auditoría como sensible (igual que `/formula/de_venta`) |
| 1.4 | **Directorio de médicos** (RN-CTR-04): crear, editar e inactivar (no se borran). Buscar por nombre o registro. Avisar cuando un registro está duplicado |
| 1.5 | **Ubicación de control especial** (RN-CTR-02): un producto controlado solo se recibe, se ubica o se traslada a una ubicación con condición `control_especial`. Aviso en Compras y en Ubicaciones. Los que ya están en otra ubicación quedan en un filtro «Controlados fuera de control especial» |
| 1.6 | **Libro por grupo** (RN-CTR-03): en Configuración, los grupos de libro (Controlados por defecto, más los que cree la droguería, por ejemplo Antibióticos) y qué productos entran. Usa `producto.libro_grupo` |
| 1.7 | Permisos nuevos: `controlados.ver` (regente, administrador), `controlados.editar` (médicos y grupos) y `controlados.exportar`. El contador queda fuera por defecto (dato sensible) |
| 1.8 | Exportar las dispensaciones a Excel y PDF, con el paciente enmascarado salvo que se pida con `ver.datos_sensibles` y motivo |

**Pruebas:**
- Una venta con controlado aparece en dispensaciones con lote y médico.
- El paciente sale enmascarado sin el permiso, y verlo completo deja auditoría.
- No se recibe un controlado en una ubicación común.
- Un médico inactivo no aparece en la caja, pero sigue en las dispensaciones viejas.
- Las rutas nuevas entran en `test_seguridad.py`.
- Recorrido `e2e/controlados.py`.

## Bloque 2 · Controlados: libro de movimientos, saldos y conteo

Documento: [11-10](../modulos/11-10-controlados.md) · Boceto 20 (panel del libro).

**Estado: listo (2026-12-24).** Decisiones en ADR-041; pruebas en `backend/tests/test_libro_controlados.py` y la segunda parte del recorrido `e2e/controlados.py`. El libro se calcula desde el kardex; el cierre guarda saldos y huella en `libro_cierre` (solo inserción). La devolución de controlados queda apagada por defecto y el formato del libro se cambia en Configuración → Empresa; ambos siguen [POR VERIFICAR P-03].

| # | Tarea |
|---|---|
| 2.1 | **Libro de movimientos** por producto y grupo: saldo inicial, entradas (compras, devoluciones de clientes), salidas (dispensaciones, devoluciones al proveedor, mermas, ajustes) y saldo. **Se calcula** desde `movimiento_inventario`; no es una tabla que se edite a mano. Cada línea enlaza a su documento de origen |
| 2.2 | **Cierre del libro por periodo** (mensual, configurable [POR VERIFICAR]): tabla de solo inserción `libro_cierre` con saldos firmados (huella del contenido), quién cerró y cuándo. Un periodo cerrado no cambia; una corrección posterior entra en el periodo abierto con nota |
| 2.3 | Pestaña **Saldos por producto**: saldo en sistema, último conteo, diferencia y fecha del último cierre |
| 2.4 | **Conteo físico de controlados** (RN-CTR-05): reutiliza los conteos de la fase 1 filtrados por grupo, con periodicidad configurable. Una diferencia pide motivo y queda como alerta para el regente y el administrador |
| 2.5 | **Devolución de controlados** (pendiente de ADR-030): la devolución de un cliente vuelve al libro como entrada con motivo. Queda configurable si se permite o no hasta verificar la norma [POR VERIFICAR P-03] |
| 2.6 | **Libro en PDF y Excel** con el formato del boceto. La estructura del formato oficial queda en una plantilla que se puede cambiar sin tocar código [POR VERIFICAR P-03] |
| 2.7 | Alertas: diferencia en conteo, conteo vencido según la periodicidad y periodo sin cerrar |

**Pruebas:**
- Saldo inicial + entradas − salidas = saldo, contra el kardex.
- Un periodo cerrado no cambia aunque llegue una devolución con fecha anterior.
- Un conteo con diferencia crea la alerta, y la alerta se resuelve sola con un conteo que cuadra.
- El PDF del libro trae todos los movimientos del periodo.
- Recorrido `e2e/controlados.py` (segunda parte).

## Bloque 3 · Temperatura y humedad, e inicio del regente

**Estado: listo (2026-12-24).** Decisiones en ADR-042; pruebas en `backend/tests/test_temperatura.py` y el recorrido `e2e/temperatura.py`. El módulo se activa en Configuración → Empresa (apagado por defecto; la demo lo trae activo con 14 días de tomas). Los rangos sugeridos y el margen de la alerta siguen [POR VERIFICAR]. El regente entra a su Inicio de farmacia.

Documento: [11-11 Temperatura](../modulos/11-11-temperatura.md), [10 Tablero](../10-tablero.md) §10.3 · Boceto 21.

| # | Tarea |
|---|---|
| 3.1 | **Áreas de registro** por sede (ambiente, nevera, y las que cree la droguería), con rango mínimo y máximo de temperatura y de humedad (RN-TEM-03) y horarios de las tomas (tres por defecto, RN-TEM-01). Valores iniciales sugeridos marcados [POR VERIFICAR] |
| 3.2 | Tabla `toma_condicion` de solo inserción: área, momento, temperatura, humedad, responsable y hora real. Una toma equivocada se anula con motivo y se registra otra |
| 3.3 | **Fuera de rango obliga a una novedad** (RN-TEM-02): causa y acción tomada, en la misma toma |
| 3.4 | **Toma faltante**: pasada la hora de la toma más un margen configurable, se crea la alerta para los responsables (regente y administrador) |
| 3.5 | Pantalla **Temperatura y humedad** (boceto 21): indicadores (tomas de hoy, fuera de rango del mes, nevera ahora, cumplimiento del mes), gráficas de 14 días (ambiente y nevera, con el valor fuera de rango resaltado), planilla por fecha y área, y panel de rangos. **Registrar toma** rápido desde el celular o la tablet |
| 3.6 | **Planilla en PDF y Excel** por mes y área |
| 3.7 | Se **activa por empresa** (RN-TEM-04), apagado por defecto. Permisos `temperatura.ver`, `temperatura.registrar` y `temperatura.configurar` |
| 3.8 | **Inicio del regente** (§10.3, pendiente del bloque 7 de la fase 3): vencimientos, controlados (dispensaciones de hoy, conteos y diferencias), temperatura (tomas pendientes y fuera de rango), productos sin INVIMA y fórmulas pendientes. La tarjeta *Farmacia y cumplimiento* del tablero muestra temperatura |
| 3.9 | Los sensores automáticos son [F2]: la tabla guarda el origen de la toma (`manual`) para que el sensor solo agregue otro origen |

**Pruebas:**
- Un valor fuera de rango no se guarda sin novedad.
- Pasada la hora, la toma faltante crea su alerta, y la alerta se resuelve sola al registrarla.
- Una toma no se edita (UPDATE falla); la anulación queda con motivo.
- Con el módulo apagado no aparece en el menú ni en el tablero.
- El regente entra a su inicio con los datos de su sede.
- Recorrido `e2e/temperatura.py`.

## Bloque 4 · SISMED y precio máximo regulado

**Estado: listo (2026-12-24).** Decisiones en ADR-043; pruebas en `backend/tests/test_sismed.py` y el recorrido `e2e/sismed.py`. La estructura de los archivos va en la plantilla de Configuración → Empresa y, junto con la periodicidad y el formato del CUM, sigue [POR VERIFICAR]. Los CUM de la demo son inventados.

Documento: [11-12 SISMED](../modulos/11-12-sismed.md), [17 Normativa](../17-normativa.md) · Boceto 22.

| # | Tarea |
|---|---|
| 4.1 | **Código CUM** en el producto (copiado del maestro si existe, editable) y la presentación comercial a la que corresponde |
| 4.2 | **Armado del periodo** (RN-SIS-01): ventas y compras de medicamentos del periodo, sin volver a digitar nada. Las ventas fraccionadas se convierten a la presentación del reporte (RN-SIS-02) |
| 4.3 | **Validaciones** con estado y acción: productos sin CUM, ventas excluidas a mano, compras sin proveedor válido, precios sobre el máximo regulado y unidades sin presentación comercial. Cada fila lleva al lugar donde se corrige |
| 4.4 | **Exclusión manual** de documentos con motivo (RN-SIS-03), en una tabla de solo inserción |
| 4.5 | **Generar archivos**: el formato (columnas, separador, nombre, periodicidad) va en una **plantilla configurable** porque la estructura oficial no está verificada [POR VERIFICAR]. Historial de archivos generados con su huella, quién y cuándo |
| 4.6 | Pantalla **SISMED** (boceto 22) con el banner azul, indicadores del periodo, tabla de validaciones, historial y botones *Vista previa* y *Generar archivos* |
| 4.7 | **Precio máximo regulado** (RN-PRM-09, pendiente de la fase 3): campo opcional en la presentación. Si existe, ni la lista de precios, ni una promoción, ni un descuento lo superan. La caja avisa y el producto entra a la validación de SISMED |

**Pruebas:**
- Una venta de 3 tabletas de una caja x30 sale como 0,1 cajas en el periodo (o como diga la plantilla).
- Un documento excluido no entra al archivo y queda su motivo.
- Un producto sin CUM aparece en las validaciones.
- Un precio sobre el máximo regulado no se guarda en la lista.
- El archivo generado dos veces con los mismos datos tiene la misma huella.
- Recorrido `e2e/sismed.py`.

## Bloque 5 · Reportes esenciales

**Estado: listo (2026-12-25).** Decisiones en ADR-044; pruebas en `backend/tests/test_reportes.py`, el recorrido `e2e/reportes.py` y la medición en `backend/pruebas_carga.py`. Con 6.000 productos y 90 días de ventas, el reporte más lento tardó 251 ms en el p95 (meta propuesta: 2 s, [POR VERIFICAR]). Los reportes programados siguen en F2.

Documento: [11-13 Reportes](../modulos/11-13-reportes.md) · Boceto 23.

| # | Tarea |
|---|---|
| 5.1 | Pantalla **Reportes** (boceto 23): buscador, chips por grupo (Ventas, Rentabilidad, Inventario, Compras, Caja y dinero, Promociones, Cumplimiento) y **favoritos** por usuario |
| 5.2 | Un **motor común**: cada reporte declara sus filtros (fechas, sede, usuario, producto), sus columnas, el permiso que exige y qué columnas oculta sin `ver.costos`. Todos se exportan a **Excel y PDF** |
| 5.3 | **Reportes del MVP:** ventas por día, semana o mes con comparativo; por hora; por producto, categoría y laboratorio; más vendidos; por cajero; por forma de pago; devoluciones y anulaciones; descuentos otorgados; margen por producto y categoría; existencias y valor a costo; rotación y productos quietos; próximos a vencer y vencidos; mermas; diferencias de conteo; compras por proveedor; **ventas perdidas**; evolución de costos; cierres y descuadres por cajero; gastos por categoría |
| 5.4 | **Equivalencias y ventas perdidas** (diferencial del piloto, roadmap): reporte de ventas perdidas por producto con la equivalencia ofrecida y si se vendió, para medir cuánto se recupera |
| 5.5 | **Cumplimiento**: enlaces a la planilla de temperatura, el libro de controlados, los archivos SISMED y la auditoría |
| 5.6 | El **contador** ve los reportes de su permiso, sin datos sensibles |
| 5.7 | Medición de carga con 6.000 productos y 90 días de ventas: p95 de cada reporte bajo la meta de [19-requisitos](../19-requisitos-no-funcionales.md) |
| 5.8 | Fuera: reportes programados por correo o WhatsApp, ABC y pronóstico son [F2] |

**Pruebas:**
- Cada reporte cuadra con datos sembrados conocidos.
- Sin `ver.costos` no llegan columnas de costo ni de margen, tampoco en el Excel.
- El cajero no abre reportes de otros cajeros.
- Excel y PDF tienen las mismas filas que la pantalla.
- Recorrido `e2e/reportes.py`.

## Bloque 6 · Caja en tablet y accesibilidad

**Estado: listo (2026-12-25).** Decisiones en ADR-045; recorridos `e2e/tablet_completo.py` (Edge), `e2e/tablet_webkit.py` (WebKit, el motor de Safari) y `e2e/accesibilidad.py`. Las 12 pruebas y lo de la fase 3 pasan en los dos motores con toques en 1280 × 800. Cada pantalla y ventana de la caja mide 44 px o más, y axe no encuentra problemas serios en tablero, productos, caja y cobro. La tarea 6.6 ya estaba corregida desde el bloque 3. Falta probar en un iPad físico y con VoiceOver [POR VERIFICAR].

Documento: [09 Caja](../09-caja.md), [F2-01 §12](../fase-2/F2-01-flujos-caja.md), [19 Requisitos](../19-requisitos-no-funcionales.md) · Boceto 04.

| # | Tarea |
|---|---|
| 6.1 | Las **12 pruebas de F2-01 §12** repetidas una por una en tablet (pendiente de las fases 2 y 3), como recorrido `e2e/tablet_completo.py` con pantalla táctil de 1280×800 |
| 6.2 | Lo que la caja ganó en la fase 3 también en tablet: venta a crédito, abono, gasto con cámara, promociones y liquidación, descuento al total |
| 6.3 | **Áreas táctiles de 44 px** y teclado en pantalla sin tapar el cobro |
| 6.4 | **Safari en iPad** (requisito de compatibilidad): pruebas con WebKit de Playwright, sin impresión silenciosa (comprobante por QR o enlace) |
| 6.5 | **Accesibilidad AA**: contraste de los tokens, navegación por teclado en escritorio y etiquetas para lector de pantalla en caja, cobro y tablero, con una revisión automática (axe) en los recorridos principales |
| 6.6 | Corrección observada en la fase 3: el menú resalta «Tablero» además de la página actual |

**Pruebas:**
- Las 12 pruebas en verde en Edge y en WebKit con tablet.
- La revisión de accesibilidad sin fallas graves en caja, cobro, tablero y productos.
- Recorrido `e2e/tablet_completo.py`.

## Bloque 7 · Preparación para producción

**Estado: construido (2026-12-25); falta contratar el hosting y probar en él.** Decisiones en ADR-046; guía en [F4-02](F4-02-despliegue-y-respaldos.md) y revisión de seguridad en [F4-03](F4-03-revision-de-seguridad.md). Pruebas en `test_llaves.py`, `test_produccion.py`, `test_respaldo.py` y el recorrido `e2e/produccion.py`. El flujo `produccion.yml` de GitHub Actions arma las imágenes, arranca desde cero, revisa salud y encabezados, y respalda y restaura en cada cambio.

Documento: [15 Arquitectura](../15-arquitectura.md), [19 Requisitos](../19-requisitos-no-funcionales.md) · Pendientes heredados de [F1-06](../fase-1/F1-06-cierre-de-fase.md) y [F2-03](../fase-2/F2-03-cierre-de-fase.md).

| # | Tarea |
|---|---|
| 7.1 | **Llaves de acceso (WebAuthn)** para administradores y supervisores, como alternativa al código TOTP, y para autorizar terminales de PC. Usa la tabla `usuario_webauthn` que ya existe. TOTP sigue disponible |
| 7.2 | **Despliegue**: imagen Docker del backend y del frontend servido como estático en el mismo origen (ADR-016), `docker-compose` de producción, HTTPS, variables de entorno documentadas, migraciones al arrancar y verificación de salud. Proveedor de hosting por decidir (ver Decisiones) |
| 7.3 | **Respaldos diarios** de PostgreSQL y de `PRIVADO_DIR` y `/media`, cifrados y fuera del servidor, con **restauración probada** por un script que restaura en una base aparte y compara conteos (meta mensual de 19-requisitos) |
| 7.4 | **Correo real** (SMTP o API transaccional) para claves, recuperación y registro, con plantillas. Sin SMTP sigue el archivo `correos_dev.jsonl` |
| 7.5 | **Almacenamiento de archivos** detrás de la función de ADR-017: decidir si se queda en disco con respaldo o pasa a S3 compatible según el hosting. Redis solo si hay más de una instancia (límite por IP y caché de parámetros) |
| 7.6 | **Consola de soporte mínima** (pospuesta por el dueño del producto; se propone lo mínimo para el piloto): empresas y su estado, rescate del doble factor de un administrador con doble verificación y auditoría, y vista de errores. El botón «Hablar con soporte» con `VITE_SOPORTE_URL` |
| 7.7 | **Página de estado** y **diagnóstico de lector e impresora** en Configuración (19-requisitos) |
| 7.8 | **Monitoreo**: registro de errores del servidor y de la interfaz, aviso cuando la cola de facturación se atrasa, tiempo de respuesta de la caja |
| 7.9 | **Revisión de seguridad** antes del piloto: encabezados, CORS, límites por IP en producción, cookies `Secure`, dependencias con vulnerabilidades conocidas, secretos fuera del repositorio |

**Pruebas:**
- Registrar una llave y entrar con ella; perderla y entrar con TOTP.
- La imagen arranca desde cero, migra y responde la verificación de salud.
- El script de restauración recupera una base con los mismos conteos.
- Sin SMTP los correos van al archivo; con SMTP de prueba se envían.
- `test_seguridad.py` incluye las rutas de la consola.

## Bloque 8 · Puesta en marcha del piloto y cierre de fase

**Estado: listo (2026-12-25); falta probar con la exportación real de un sistema viejo.** Decisiones en ADR-047; pruebas en `backend/tests/test_migracion.py` y el recorrido `e2e/piloto.py`. Guías en [guias/](../guias/README.md), plan en [F4-04](F4-04-plan-del-piloto.md) y cierre en [F4-05](F4-05-cierre-de-fase.md).

| # | Tarea |
|---|---|
| 8.1 | **Migración asistida**: importar clientes, proveedores, inventario inicial por lote y saldos de cartera desde Excel, con las plantillas ya hechas y un reporte de errores único. Probar con la exportación de al menos un sistema viejo de una droguería piloto [POR VERIFICAR] |
| 8.2 | **Lista de puesta en marcha** de la droguería (como el asistente de RestaurantERP): datos de la empresa, sedes, usuarios y roles, terminales, numeración, métodos de pago, catálogo, inventario inicial, ubicaciones, áreas de temperatura |
| 8.3 | **Guía de usuario** corta por rol (cajero, regente, bodega, administrador, contador), a partir de [GUIA-PRUEBAS-MANUALES.md](../../../GUIA-PRUEBAS-MANUALES.md) |
| 8.4 | **Plan del piloto**: qué se mide en cada droguería (los cinco diferenciadores del roadmap: equivalencias con ventas perdidas, liquidación automática, presentaciones con cajas abiertas, alertas inteligentes y SISMED, más la velocidad de la caja) y cómo se recoge |
| 8.5 | **Cierre de fase**: [F4-05](F4-05-cierre-de-fase.md) con la evidencia de cada bloque, la revisión de seguridad, la carga y los pendientes |

**Pruebas:**
- La migración de una droguería de ejemplo deja el inventario, la cartera y el arqueo inicial cuadrados.
- `correr_todo` completo en verde.

## Criterio de salida de la fase

1. El regente ve las dispensaciones del mes, el libro de un controlado cuadra con el conteo físico y el periodo se cierra y se exporta.
2. La droguería registra tres tomas diarias de temperatura, un valor fuera de rango exige novedad y una toma faltante avisa.
3. Se genera el archivo SISMED de un periodo sin digitar nada y las validaciones dicen qué corregir.
4. El dueño y el contador sacan los reportes esenciales en Excel y PDF.
5. Las 12 pruebas de la caja pasan en tablet.
6. La plataforma corre en un servidor de producción con HTTPS, respaldos probados, correo real y llaves de acceso.
7. Todas las tablas nuevas tienen RLS y pasan `test_esquema.py`; los documentos confirmados son de solo inserción.
8. Pasan todas las pruebas automáticas y los recorridos de interfaz.

## Decisiones

Se resuelven al empezar el bloque. Lo marcado [POR VERIFICAR] queda configurable y no se inventa. Las que dicen **antes del piloto** no bloquean el desarrollo, pero sí el arranque con droguerías reales.

| Tema | Propuesta de desarrollo | Bloque |
|---|---|---|
| Normativa de controlados: datos de cada dispensación, formato del libro, periodicidad del cierre y reportes a la entidad (P-03) | Campos del boceto 06 y plantilla del libro configurable; cierre mensual por defecto. **Antes del piloto** con un asesor farmacéutico | 1, 2 |
| Devolución de controlados por un cliente | Apagada por defecto hasta verificarla [POR VERIFICAR] | 2 |
| Rangos y frecuencia de temperatura y humedad | Valores sugeridos editables y marcados [POR VERIFICAR] | 3 |
| Estructura, periodicidad y obligados de SISMED | Plantilla configurable; el archivo se valida con la fuente oficial **antes del piloto** | 4 |
| Precio máximo regulado | Campo opcional; la lista de medicamentos regulados se carga a mano o por importación, sin fuente automática | 4 |
| Ubicación de Controlados, Temperatura y SISMED en el menú | ~~Grupo nuevo Cumplimiento~~ → grupo **Farmacia**, que ya existe en el menú (ADR-040) | 1, 3, 4 |
| Proveedor real de facturación electrónica (P-01) | Se sigue con el simulado. Sin el adaptador real **no se puede arrancar el piloto**; es la decisión más urgente | 7 |
| Hosting de producción | Desarrollo propone opciones con costo al llegar al bloque 7; decide el dueño del producto | 7 |
| Consola de soporte | Solo lo mínimo para atender el piloto (7.6); el resto sigue pospuesto | 7 |
| Plazos de conservación de auditoría y documentos (P-09) | Se guarda todo; los plazos se definen con legal | 7 |
| Catálogo maestro (P-06) | El piloto arranca con el catálogo de cada droguería importado desde Excel | 8 |
| Droguerías piloto, XML reales de distribuidoras y verificaciones del contador (P-10) | Las consigue el dueño del producto; con ellas se cierran los [POR VERIFICAR] de las fases 2 y 3 | 8 |

## Fuera de esta fase

| Tema | Dónde va |
|---|---|
| Sensores automáticos de temperatura | [F2] |
| Fórmulas digitalizadas e historial por paciente | [F2] |
| Reportes programados, ABC, notificaciones en tiempo real al dueño, alerta «Margen cae» | [F2] |
| Órdenes de compra, conciliación bancaria, cupones, 2x1, combos, fidelización | [F2] |
| Impresora en la nube, visor de cliente, WhatsApp por API oficial | [F2] |
| Multisede consolidado avanzado | [F2] |
| Ventas institucionales, dispensación a EPS (MIPRES), integraciones | [F3] |
