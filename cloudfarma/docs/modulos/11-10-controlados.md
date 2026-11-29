> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.10 Controlados [MVP]

**Propósito:** registrar cada dispensación de medicamentos de control especial y llevar su libro de movimientos.

**Pantalla**
- Banner azul: los datos obligatorios, el formato del libro y los reportes se ajustan a la norma vigente **[POR VERIFICAR]**.
- Pestañas: **Dispensaciones** · Libro de movimientos · Saldos por producto · Médicos prescriptores.
- Indicadores: productos controlados · dispensaciones del mes · fórmulas con foto · diferencias en conteo.
- Tabla: Fecha · Medicamento · lote · Cantidad · Paciente (enmascarado) · Médico prescriptor (y registro) · Fórmula (número, foto adjunta) · Dispensó.
- Panel: libro del producto (saldo inicial, entradas, dispensaciones, saldo en sistema, conteo físico) · directorio de médicos · aviso de dato sensible · [Agregar médico] [Ver libro completo].

**Reglas**
- **RN-CTR-01.** La venta de un controlado **no se puede cobrar** sin el registro completo.
- **RN-CTR-02.** Los controlados se ubican en una ubicación de **control especial** y quedan **excluidos de promociones** por defecto.
- **RN-CTR-03.** El **libro de movimientos** es activable para cualquier grupo de productos (por ejemplo, antibióticos).
- **RN-CTR-04.** **Directorio de médicos** reutilizable (nombre, registro profesional, especialidad).
- **RN-CTR-05.** Conteo físico periódico con comparación contra el libro.
