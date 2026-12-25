# F4-04 · Plan del piloto

> Plan de la fase: [F4-01](F4-01-plan-de-trabajo.md) · Roadmap: [20-roadmap.md](../20-roadmap.md) · Instalación y soporte: [F4-02](F4-02-despliegue-y-respaldos.md) · Guías por rol: [guias/](../guias/README.md)

El piloto prueba si CloudFarma sirve en una droguería real: si la caja es rápida, si los cinco diferenciadores se usan y si cambian algo. Participan de 1 a 3 droguerías.

## 1. Antes de arrancar

Sin estos puntos no se vende en una droguería real:

| # | Requisito | Quién |
|---|---|---|
| 1 | Conector del proveedor real de facturación (P-01), o que la droguería pueda operar en modo Básico según su contador | Dueño del producto |
| 2 | Hosting contratado, instalado y con una restauración probada allí ([F4-02](F4-02-despliegue-y-respaldos.md)) | Dueño del producto y desarrollo |
| 3 | Libro de controlados, archivos SISMED y rangos de temperatura revisados por un asesor farmacéutico (P-03) | Dueño del producto |
| 4 | Acuerdo escrito con la droguería: qué se mide, quién ve los datos, soporte y cómo se retira [POR VERIFICAR con legal] | Dueño del producto |
| 5 | Lector, impresora y tablet de la droguería probados con Configuración → Diagnóstico | Desarrollo |

## 2. Calendario por droguería

Los plazos son una propuesta [POR VERIFICAR con cada droguería].

| Momento | Qué se hace |
|---|---|
| Dos semanas antes | Pedir la exportación del sistema anterior y pasarla a la plantilla. Subirla en **Revisar** hasta que no tenga errores. Tomar la línea base (sección 4) |
| Semana anterior | Crear usuarios, emparejar equipos y capacitar por rol con su guía |
| Día de arranque, con la droguería cerrada | Exportar otra vez, revisar, cargar y comprobar el cuadre. Contar físicamente una muestra de productos y todos los controlados. Completar la lista y pulsar **Empezar a vender** |
| Semana 1 | Acompañamiento en el sitio y revisión diaria de los cierres de caja |
| Semanas 2 a 8 | Revisión semanal de la medición y de los problemas reportados |
| Final | Entrevista con dueño, regente y cajeros. Decisión de la sección 6 |

**Vuelta atrás:** el sistema anterior se conserva para consulta durante el piloto. Si hay que volver, el inventario y la cartera salen en Excel desde Reportes, Cartera y Créditos.

## 3. Qué se mide

Los datos salen de **Reportes → Ventas → Medición del piloto**, por semana y por sede. Se exporta a Excel. Lo ve quien tiene permiso para ver los reportes de todos los usuarios.

| Pregunta | Dato del reporte | Cómo se calcula |
|---|---|---|
| ¿La caja es rápida? | Segundos por venta | Mediana entre el primer producto y el cobro. No cuenta las ventas que estuvieron en espera ni las de más de una hora |
| ¿Los equivalentes rescatan ventas? | Ventas perdidas, Recuperadas, % recuperado | De lo que no había, cuánto terminó en un equivalente o en una venta parcial |
| ¿La liquidación evita pérdidas? | Unidades liquidadas, Vendido en liquidación, Unidades vencidas dadas de baja | Netas de devoluciones. Las vencidas son las mermas con motivo «vencido» |
| ¿Sirven las cajas abiertas? | Líneas fraccionadas, % fraccionado | Líneas vendidas en una presentación menor que la caja |
| ¿Atienden las alertas? | Alertas, Alertas atendidas | Atendida es la que una persona abrió o resolvió. Las que cierra el sistema no cuentan |
| ¿Usan SISMED? | Archivos SISMED | Archivos generados. Son de toda la droguería, no de una sede |

Lo que el reporte no dice y se anota en la visita semanal:

- Si el archivo SISMED fue aceptado en la plataforma oficial y cuánto tardaron en prepararlo.
- Si las alertas de la semana sirvieron, una por una, y qué umbral habría que cambiar.
- Diferencias de caja y de conteo (**Reportes → Caja y dinero** e **Inventario**).
- Errores, caídas y tiempo de respuesta (consola de soporte y `/estado`).

**Límite del dato de ventas perdidas:** depende de que el cajero las registre. Si una semana trae cero, primero se pregunta en el mostrador.

## 4. Línea base

Se toma en la droguería **antes** de instalar, porque después ya no se puede:

1. Cronometrar unas 30 ventas en horas distintas con el sistema anterior, del primer producto al cobro.
2. Valor dado de baja por vencimiento en los últimos 12 meses.
3. Anotar durante una semana lo que piden y no hay.
4. Tiempo que tardan en preparar el reporte SISMED, el libro de controlados y la planilla de temperatura.
5. Descuadres de caja del último mes.

## 5. Metas

Se acuerdan con cada droguería cuando exista su línea base. No se fijan cifras antes, porque no hay datos que las respalden [POR VERIFICAR]. Lo que se espera ver:

| Tema | Señal de que funciona |
|---|---|
| Caja | Igual o más rápida que el sistema anterior desde la tercera semana |
| Equivalentes | El porcentaje recuperado sube |
| Liquidación | Baja lo que se pierde por vencimiento frente a la línea base |
| Alertas | La mayoría se atiende, y el dueño puede nombrar una que le evitó una pérdida |
| SISMED y controlados | Se preparan en menos tiempo y sin digitar |

## 6. Cuándo parar y cómo decidir

**Se detiene de inmediato** si se mezclan datos de dos droguerías, se pierde una venta cobrada, el inventario o la caja no cuadran por un error del sistema, o no se pueden emitir los documentos obligatorios.

Al final hay tres salidas: **seguir** y ofrecerlo a otras, **ajustar** y repetir cuatro semanas, o **no seguir** con esa función. Se decide función por función.

## 7. Datos personales

La medición son cantidades: no lleva clientes, pacientes ni cajeros. El Excel de la migración sí trae datos personales y deudas. CloudFarma guarda su copia cifrada; las copias que queden en correos y memorias USB se borran al terminar la carga.
