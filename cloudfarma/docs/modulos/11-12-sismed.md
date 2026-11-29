> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](../00-indice.md). Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md).

# 11.12 SISMED [MVP · POR VERIFICAR]

**Propósito:** generar los archivos de ventas y compras de medicamentos para el reporte de precios.

**Pantalla**
- Banner azul: estructura de archivos, periodicidad y quién debe reportar **[POR VERIFICAR]**.
- Indicadores: periodo seleccionado · registros de venta · registros de compra · con observaciones.
- Tabla de validaciones: productos sin código CUM · ventas excluidas manualmente · compras sin proveedor válido · precios sobre el máximo regulado · unidades sin presentación comercial; con estado y acción.
- Panel: historial de reportes generados · estado de los archivos del periodo · [Vista previa] [Generar archivos].

**Reglas**
- **RN-SIS-01.** Los archivos se arman con ventas y compras ya registradas; nadie digita de nuevo.
- **RN-SIS-02.** Las ventas fraccionadas se convierten a la presentación que exija el reporte.
- **RN-SIS-03.** Exclusión manual de documentos con motivo.
