> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.11 Temperatura y humedad [MVP manual · F2 sensores]

**Propósito:** planilla digital de condiciones de almacenamiento.

**Pantalla**
- Encabezado: *Temperatura y humedad* · "tres tomas al día por área" · [Descargar planilla PDF] [Excel] [Registrar toma].
- Indicadores: tomas de hoy (2 de 3, pendiente 4 p. m.) · fuera de rango este mes · nevera ahora · cumplimiento del mes.
- Gráficas de 14 días: ambiente (máxima del día) y nevera (con el valor fuera de rango en rojo).
- Tabla planilla: Fecha · Área · Mañana · Mediodía · Tarde · Responsable · Novedad.
- Panel: rangos por área (configurables) · alertas (toma faltante avisa a responsables; valor fuera de rango exige novedad) · nota de sensores automáticos.

**Reglas**
- **RN-TEM-01.** Tres tomas diarias por área (horarios configurables); si falta una, avisa a los responsables.
- **RN-TEM-02.** Valor fuera de rango obliga a registrar una **novedad** (causa y acción).
- **RN-TEM-03.** Rangos configurables por área; los exigidos por la norma [POR VERIFICAR].
- **RN-TEM-04.** Se activa por empresa; no viene encendido por defecto.
