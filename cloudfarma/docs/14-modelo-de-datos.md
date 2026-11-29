> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 14. Modelo de datos

### 14.1 Convenciones

- Identificadores `uuid` (v7 para orden temporal).
- Toda tabla de negocio con `empresa_id` (RG-12) y, cuando aplica, `sede_id`.
- Columnas comunes: `creado_en`, `creado_por`, `actualizado_en`, `actualizado_por`, `activo` (maestros).
- Dinero: `bigint` en pesos (RG-10). Cantidades: `integer` en unidades mínimas (RG-05).
- Documentos confirmados: sin `UPDATE` de campos de negocio ni `DELETE` (RG-01); se controla en la capa de aplicación y con permisos/triggers en la base.
- Nombres de tablas en español sin tildes, en singular, `snake_case`.

### 14.2 Plataforma y seguridad

| Entidad | Campos clave |
|---|---|
| `empresa` | nit, razon_social, nombre_comercial, logo_url, plan, estado, parametros (json) |
| `sede` | empresa_id, nombre, direccion, municipio, ubicacion_vendible_defecto |
| `caja` | sede_id, nombre, base_defecto, bodega_id |
| `terminal` | caja_id, nombre, tipo (pc/tablet), metodo (webauthn/token), clave_publica / token_hash, estado, ultimo_uso, revocada_en |
| `usuario` | nombre, correo, telefono, hash_clave, mfa, estado, ve_costos |
| `rol`, `permiso`, `rol_permiso`, `usuario_rol` | Permisos por módulo, acción y visibilidad |
| `sesion` | usuario_id, terminal_id, ip, agente, inicio, fin, sospechosa |
| `autorizacion_supervisor` | accion, solicitante_id, supervisor_id, motivo, entidad, entidad_id, fecha |
| `auditoria` | usuario_id, terminal_id, ip, accion, entidad, entidad_id, antes (json), despues (json), motivo, fecha |
| `parametro` | clave (uvt, tope_pos_uvt, rangos_semaforo…), valor, vigente_desde, vigente_hasta |

### 14.3 Catálogo

| Entidad | Campos clave |
|---|---|
| `producto_maestro` (compartido, sin empresa_id) | gtin, nombre, principios, forma, concentracion, laboratorio, registro_invima, cum, foto_url, verificado |
| `producto` | producto_maestro_id (opcional), nombre, categoria_id, laboratorio_id, marca, forma_farmaceutica, via, liberacion, tipo_venta (libre/formula/controlado), refrigerado, rango_temp, fraccionable, unidad_minima, maneja_lote, minimo_u, maximo_u, ubicacion_defecto_id, poblacion_objetivo, impuesto_id, precio_incluye_impuesto, info_cliente, tipo (producto/servicio/combo), libro_movimientos_grupo |
| `principio_activo` | nombre |
| `producto_principio` | producto_id, principio_activo_id, concentracion_valor, concentracion_unidad |
| `presentacion` | producto_id, nombre, factor_unidades, es_venta, es_compra, precio_base |
| `codigo_barras` | presentacion_id, codigo, tipo (ean13/interno/gs1), principal |
| `precio_lista` | presentacion_id, lista_precios_id, precio |
| `lista_precios` | nombre, defecto |
| `equivalencia` | producto_id, equivalente_id, origen (automatica/manual) |
| `documento_producto` | producto_id, tipo (registro_invima/ficha/certificado), archivo_url, vence_en |
| `foto_producto` | producto_id, url, miniatura_url, principal, orden |
| `categoria`, `laboratorio`, `impuesto` | Maestros |

### 14.4 Inventario

| Entidad | Campos clave |
|---|---|
| `ubicacion` | sede_id, padre_id, nombre, codigo, condicion (ambiente/refrigerado/control_especial/cuarentena/devoluciones), vendible |
| `lote` | producto_id, numero, vence_en, registro_invima |
| `existencia` | lote_id, ubicacion_id, unidades, cajas_cerradas, unidades_caja_abierta (materializado desde movimientos) |
| `movimiento_inventario` | tipo (compra/venta/devolucion_venta/devolucion_proveedor/traslado/ajuste/merma/apertura_caja), documento_tipo, documento_id, lote_id, ubicacion_id, unidades (+/−), costo_unitario, usuario_id, motivo, fecha |
| `conteo` | ubicacion_id, fecha, usuario_id, estado; `conteo_linea` (lote_id, sistema_u, contado_u, diferencia) |
| `traslado` | origen_id, destino_id, estado; `traslado_linea` |
| `venta_perdida` | producto_id, presentacion_id, cantidad, sede_id, resultado (equivalente/encargo/nada), equivalente_vendido_id, fecha |
| `encargo` | cliente_id, producto_id, cantidad, estado, avisado_en |

### 14.5 Ventas y caja

| Entidad | Campos clave |
|---|---|
| `turno` | caja_id, terminal_id, usuario_id, base, abierto_en, cerrado_en, estado |
| `arqueo` | turno_id, metodo_pago_id, esperado, contado, diferencia, ciego; `arqueo_billete` (denominacion, cantidad) |
| `movimiento_efectivo` | turno_id, tipo (ingreso/retiro/apertura_cajon), valor, motivo, autorizacion_id |
| `venta` | turno_id, cliente_id, vendedor_id, lista_precios_id, subtotal, descuentos, impuestos, total, estado (en_espera/pagada/anulada), id_local (idempotencia), creada_sin_conexion |
| `venta_linea` | venta_id, presentacion_id, cantidad, unidades, precio_unitario, descuento, promocion_id, lote_id, ubicacion_id, impuesto_valor, total |
| `pago` | venta_id, metodo_pago_id, valor, referencia |
| `metodo_pago` | nombre, tipo, conteo_manual, activo |
| `documento_electronico` | venta_id / nota_id, tipo (fe/pos/nc/nd/ds), prefijo, numero, cufe_cude, estado (pendiente/enviado/validado/rechazado), contingencia, plazo_transmision, xml_url, pdf_url, respuesta (json) |
| `nota_credito` | venta_id, motivo, total; `nota_credito_linea` (venta_linea_id, cantidad, lote_id, ubicacion_id) |
| `comprobante_envio` | venta_id, canal, destino, token_publico, estado, enviado_en |
| `formula` | venta_id, paciente_doc, paciente_nombre, medico_id, numero, fecha, foto_url |
| `dispensacion_controlada` | venta_linea_id, formula_id, producto_id, lote_id, unidades, dispenso_id |
| `medico` | nombre, registro_profesional, especialidad |

### 14.6 Clientes, créditos y dinero

| Entidad | Campos clave |
|---|---|
| `cliente` | tipo_doc, documento, nombre, telefono, correo, tipo_cliente, lista_precios_id, cupo_credito, monedero_saldo |
| `autorizacion_datos` | cliente_id, finalidad (comprobante/promociones), otorgada (bool), canal, terminal_id, usuario_id, fecha |
| `credito` | venta_id, cliente_id, total, saldo, plan (cuotas/abonos), periodicidad, interes |
| `cuota` | credito_id, numero, vence_en, valor, estado |
| `abono` | credito_id, valor, metodo_pago_id, usuario_id, fecha, anulado |
| `proveedor` | nit, nombre, contacto, plazo_dias, descuento_pronto_pago |
| `compra` | proveedor_id, factura_numero, fecha, origen (manual/xml), forma_pago, vence_en, total, estado |
| `compra_linea` | compra_id, presentacion_id, cantidad_presentacion, unidades, costo, lote_numero, vence_en, ubicacion_id |
| `cuenta_por_pagar` | compra_id, saldo, vence_en, estado; `pago_proveedor` (valor, cuenta_bancaria_id, soporte_url) |
| `gasto` | categoria, concepto, valor, origen (turno/caja_menor/banco), metodo, soporte_url |
| `cuenta_bancaria` | nombre, tipo, saldo |

### 14.7 Farmacia y promociones

| Entidad | Campos clave |
|---|---|
| `registro_temperatura` | sede_id, area (ubicacion_id), fecha, toma (manana/mediodia/tarde), temperatura, humedad, usuario_id, novedad |
| `reporte_sismed` | periodo, estado, archivos (json), generado_por, generado_en; `sismed_exclusion` |
| `promocion` | nombre, tipo, alcance (json), condiciones (json), efecto (json), limites (json), acumulable, prioridad, vigencia, estado |
| `cupon` | promocion_id, codigo, usos_max, usos |
| `alerta` | tipo, entidad, entidad_id, severidad, mensaje, estado, creada_en |

### 14.8 Diagrama de relaciones principales

```
empresa ─┬─ sede ─┬─ caja ─── terminal
         │        ├─ ubicacion (árbol)
         │        └─ registro_temperatura
         ├─ producto ─┬─ presentacion ─── codigo_barras
         │            ├─ producto_principio ── principio_activo
         │            ├─ lote ─── existencia ── ubicacion
         │            └─ equivalencia
         ├─ venta ─┬─ venta_linea ── (presentacion, lote, ubicacion, promocion)
         │         ├─ pago
         │         ├─ documento_electronico
         │         └─ formula ── medico
         ├─ compra ── compra_linea ── (crea lote / movimiento)
         └─ movimiento_inventario  ← fuente de verdad de existencias
```
