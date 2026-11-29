> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 17. Normativa: conocida y por verificar

> Nada de esta tabla se implementa como regla fija hasta confirmarse con la fuente oficial vigente. Mientras tanto se deja **configurable** o **pendiente**.

| Tema | Lo que se necesita confirmar | Impacto en el sistema | Estado |
|---|---|---|---|
| Servicio farmacéutico | Requisitos para droguerías (Resolución 1403 de 2007, Decreto 780 de 2016) | Roles (regente/director técnico), registros obligatorios | [POR VERIFICAR] |
| Medicamentos de control especial | Datos obligatorios de cada dispensación, formato del libro, reportes, entidad (Fondo Nacional de Estupefacientes / entidad territorial) | Módulo Controlados | [POR VERIFICAR] |
| Venta con fórmula | Qué productos la exigen, qué se registra, antibióticos | Validación en caja, libro por grupo | [POR VERIFICAR] |
| Intercambiabilidad | Reglas para cambiar un medicamento recetado por otro | Equivalencias en productos con fórmula | [POR VERIFICAR] |
| Venta fraccionada | Información que debe acompañar unidades sueltas | Etiqueta o comprobante con lote y vencimiento | [POR VERIFICAR] |
| Almacenamiento | Rangos de temperatura y humedad, frecuencia de registro | Módulo Temperatura | [POR VERIFICAR] |
| Áreas | Cuarentena, devoluciones, vencidos | Ubicaciones no vendibles | [POR VERIFICAR] |
| SISMED | Quién reporta, periodicidad, estructura, uso del CUM | Módulo SISMED | [POR VERIFICAR] |
| Precios regulados | Medicamentos con precio máximo | Validación del precio base | [POR VERIFICAR] |
| Publicidad de medicamentos | Restricciones para anunciar productos con fórmula | Motor de promociones (RN-PRM-08) | [POR VERIFICAR] |
| Facturación electrónica | Ver sección 16; contingencia, numeración sin conexión, redondeo | Caja, documentos | Parcialmente confirmado |
| Tributario | IVA de medicamentos (excluidos/exentos), cosméticos, impuesto a bolsas, impuestos saludables, retenciones | Tabla de impuestos | [POR VERIFICAR] |
| Protección de datos | Ley 1581 de 2012: autorizaciones, datos sensibles, política de tratamiento | Clientes, fórmulas, huellas | Ley conocida; detalle [POR VERIFICAR] |
| Contacto comercial | Reglas sobre canales y horarios de mensajes comerciales | Promociones por WhatsApp | [POR VERIFICAR] |
| Conservación de documentos | Plazos de conservación de facturas y registros | Retención de datos | [POR VERIFICAR] |
| Clasificación AWaRe | Si aplica algún control en Colombia | Campo opcional en antibióticos | [POR VERIFICAR] |
| Dispensación a EPS | MIPRES, copagos, validación ADRES (Resolución 506 de 2021, Resolución 1092 de 2022) | Módulo institucional [F3] | [POR VERIFICAR] |
