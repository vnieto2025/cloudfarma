# F1-01 · Esquema de base de datos (fase 1)

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Modelo general: [14-modelo-de-datos.md](../14-modelo-de-datos.md) · Reglas: [05-reglas-globales.md](../05-reglas-globales.md)

Este documento es la referencia para las **migraciones de Alembic** de la fase 1. El SQL es PostgreSQL 16. Se escribe aquí como especificación; la migración real puede diferir en sintaxis de SQLAlchemy, **no en contenido**.

## 1. Convenciones

| Tema | Regla |
|---|---|
| Nombres | Tablas en singular, español sin tildes, `snake_case` |
| Identificadores | `uuid` generados por la aplicación como **UUID v7** (librería `uuid6`/`uuid-utils`); sin `DEFAULT` en la base |
| Empresa | `empresa_id uuid NOT NULL` en toda tabla de negocio + política RLS |
| Fechas | `timestamptz` en UTC; fechas sin hora (`vence_en`) como `date` |
| Dinero | `bigint` en pesos, `CHECK (valor >= 0)` cuando aplique |
| Cantidades | `integer` en unidades mínimas |
| Auditoría de fila | `creado_en`, `creado_por`, `actualizado_en`, `actualizado_por` |
| Maestros | `activo boolean NOT NULL DEFAULT true`; nunca `DELETE` |
| Textos de búsqueda | Índices `gin (campo gin_trgm_ops)` |

## 2. Extensiones, esquema y funciones base

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS citext;

-- Empresa activa de la conexión. La aplicación hace, al inicio de cada transacción:
--   SET LOCAL app.empresa_id = '<uuid>';
--   SET LOCAL app.usuario_id = '<uuid>';
CREATE OR REPLACE FUNCTION app_empresa_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('app.empresa_id', true), '')::uuid
$$;

CREATE OR REPLACE FUNCTION app_usuario_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('app.usuario_id', true), '')::uuid
$$;

-- Bloquea UPDATE y DELETE en tablas de solo inserción (RG-01, RG-02).
CREATE OR REPLACE FUNCTION impedir_modificacion() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'La tabla % es de solo inserción (regla RG-01)', TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$;

-- Bloquea DELETE en maestros (se inactivan).
CREATE OR REPLACE FUNCTION impedir_borrado() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'No se borran registros de % (regla RG-03): inactívelo', TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$;
```

### Plantilla de RLS (se aplica a cada tabla con `empresa_id`)

```sql
ALTER TABLE <tabla> ENABLE ROW LEVEL SECURITY;
ALTER TABLE <tabla> FORCE ROW LEVEL SECURITY;
CREATE POLICY aislamiento_empresa ON <tabla>
  USING (empresa_id = app_empresa_id())
  WITH CHECK (empresa_id = app_empresa_id());
```

**Roles de base de datos**

| Rol | Uso | RLS |
|---|---|---|
| `cf_migraciones` | Alembic | Dueño de las tablas |
| `cf_app` | La API y los trabajadores | **Sujeto a RLS** (no es dueño, sin `BYPASSRLS`) |
| `cf_plataforma` | Tareas internas (catálogo maestro, facturación de CloudFarma) | Políticas específicas |

## 3. Plataforma

```sql
CREATE TABLE empresa (
  id              uuid PRIMARY KEY,
  nit             text NOT NULL,
  dv              smallint,
  razon_social    text NOT NULL,
  nombre_comercial text NOT NULL,
  logo_url        text,
  plan            text NOT NULL DEFAULT 'esencial'
                  CHECK (plan IN ('esencial','profesional','avanzado','cadena')),
  estado          text NOT NULL DEFAULT 'prueba'
                  CHECK (estado IN ('prueba','activa','suspendida','cancelada')),
  prueba_hasta    date,
  creado_en       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (nit)
);
-- empresa no lleva RLS por empresa_id; se protege con política por id:
ALTER TABLE empresa ENABLE ROW LEVEL SECURITY;
ALTER TABLE empresa FORCE ROW LEVEL SECURITY;
CREATE POLICY empresa_propia ON empresa USING (id = app_empresa_id()) WITH CHECK (id = app_empresa_id());

CREATE TABLE sede (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  nombre      text NOT NULL,
  direccion   text,
  municipio   text,
  activo      boolean NOT NULL DEFAULT true,
  creado_en   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (empresa_id, nombre)
);

CREATE TABLE caja (
  id           uuid PRIMARY KEY,
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  sede_id      uuid NOT NULL REFERENCES sede(id),
  nombre       text NOT NULL,
  base_defecto bigint NOT NULL DEFAULT 0 CHECK (base_defecto >= 0),
  activo       boolean NOT NULL DEFAULT true,
  UNIQUE (sede_id, nombre)
);

CREATE TABLE terminal (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  caja_id          uuid REFERENCES caja(id),
  nombre           text NOT NULL,
  tipo             text NOT NULL CHECK (tipo IN ('pc','tablet','celular')),
  metodo           text NOT NULL CHECK (metodo IN ('webauthn','token')),
  credencial_id    bytea,            -- WebAuthn credential ID
  clave_publica    bytea,            -- WebAuthn public key (COSE)
  contador_firma   bigint DEFAULT 0, -- WebAuthn sign count
  token_hash       text,             -- SHA-256 del token de dispositivo
  estado           text NOT NULL DEFAULT 'pendiente'
                   CHECK (estado IN ('pendiente','activa','revocada')),
  codigo_emparejamiento_hash text,
  codigo_vence_en  timestamptz,
  ultimo_uso       timestamptz,
  revocada_en      timestamptz,
  revocada_por     uuid,
  creado_en        timestamptz NOT NULL DEFAULT now(),
  CHECK ((metodo = 'webauthn' AND (estado <> 'activa' OR clave_publica IS NOT NULL))
      OR (metodo = 'token'    AND (estado <> 'activa' OR token_hash IS NOT NULL)))
);

CREATE TABLE usuario (
  id             uuid PRIMARY KEY,
  empresa_id     uuid NOT NULL REFERENCES empresa(id),
  nombre         text NOT NULL,
  correo         citext NOT NULL,
  telefono       text,
  hash_clave     text NOT NULL,         -- Argon2id
  debe_cambiar_clave boolean NOT NULL DEFAULT true,
  mfa_totp_secreto bytea,               -- cifrado en la aplicación
  mfa_activo     boolean NOT NULL DEFAULT false,
  intentos_fallidos smallint NOT NULL DEFAULT 0,
  bloqueado_hasta timestamptz,
  es_solo_lectura boolean NOT NULL DEFAULT false,  -- usuarios de consulta gratis
  activo         boolean NOT NULL DEFAULT true,
  creado_en      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (empresa_id, correo)
);

CREATE TABLE usuario_webauthn (            -- llaves de acceso del usuario (supervisor, 2FA)
  id            uuid PRIMARY KEY,
  empresa_id    uuid NOT NULL REFERENCES empresa(id),
  usuario_id    uuid NOT NULL REFERENCES usuario(id),
  credencial_id bytea NOT NULL,
  clave_publica bytea NOT NULL,
  contador_firma bigint NOT NULL DEFAULT 0,
  nombre        text,
  creado_en     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (empresa_id, credencial_id)
);

CREATE TABLE usuario_sede (
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  usuario_id uuid NOT NULL REFERENCES usuario(id),
  sede_id    uuid NOT NULL REFERENCES sede(id),
  PRIMARY KEY (usuario_id, sede_id)
);

-- Catálogo de permisos: global (definido por CloudFarma, sin empresa_id, solo lectura para cf_app)
CREATE TABLE permiso (
  codigo        text PRIMARY KEY,          -- ej. 'inventario.ajustar'
  modulo        text NOT NULL,
  descripcion   text NOT NULL,
  tipo          text NOT NULL CHECK (tipo IN ('modulo','accion','visibilidad')),
  supervisable  boolean NOT NULL DEFAULT false  -- puede exigir autorización del supervisor
);

CREATE TABLE rol (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  nombre      text NOT NULL,
  plantilla   text CHECK (plantilla IN ('administrador','regente','cajero','bodega','contador')),
  activo      boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, nombre)
);

CREATE TABLE rol_permiso (
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  rol_id       uuid NOT NULL REFERENCES rol(id),
  permiso      text NOT NULL REFERENCES permiso(codigo),
  modo         text NOT NULL DEFAULT 'directo'
               CHECK (modo IN ('directo','con_supervisor')),
  PRIMARY KEY (rol_id, permiso)
);

CREATE TABLE usuario_rol (
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  usuario_id uuid NOT NULL REFERENCES usuario(id),
  rol_id     uuid NOT NULL REFERENCES rol(id),
  PRIMARY KEY (usuario_id, rol_id)
);

CREATE TABLE sesion (
  id            uuid PRIMARY KEY,
  empresa_id    uuid NOT NULL REFERENCES empresa(id),
  usuario_id    uuid NOT NULL REFERENCES usuario(id),
  terminal_id   uuid REFERENCES terminal(id),
  terminal_verificada_en timestamptz,
  ip            inet,
  agente        text,
  refresh_hash  text NOT NULL,
  inicio        timestamptz NOT NULL DEFAULT now(),
  ultimo_uso    timestamptz NOT NULL DEFAULT now(),
  fin           timestamptz,
  motivo_fin    text,
  sospechosa    boolean NOT NULL DEFAULT false
);
CREATE INDEX sesion_activas ON sesion (empresa_id, usuario_id) WHERE fin IS NULL;

CREATE TABLE autorizacion_supervisor (
  id            uuid PRIMARY KEY,
  empresa_id    uuid NOT NULL REFERENCES empresa(id),
  permiso       text NOT NULL REFERENCES permiso(codigo),
  solicitante_id uuid NOT NULL REFERENCES usuario(id),
  supervisor_id uuid NOT NULL REFERENCES usuario(id),
  terminal_id   uuid REFERENCES terminal(id),
  entidad       text,
  entidad_id    uuid,
  motivo        text NOT NULL CHECK (length(trim(motivo)) >= 3),
  token_hash    text NOT NULL,
  vence_en      timestamptz NOT NULL,
  usada_en      timestamptz,
  creado_en     timestamptz NOT NULL DEFAULT now(),
  CHECK (solicitante_id <> supervisor_id)   -- nadie se autoriza a sí mismo; si tiene el permiso directo, no necesita autorización
);

CREATE TABLE auditoria (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  usuario_id  uuid,
  terminal_id uuid,
  sesion_id   uuid,
  ip          inet,
  accion      text NOT NULL,           -- ej. 'inventario.ajuste.crear'
  entidad     text,
  entidad_id  uuid,
  antes       jsonb,
  despues     jsonb,
  motivo      text,
  autorizacion_id uuid,
  sensible    boolean NOT NULL DEFAULT false,
  creado_en   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX auditoria_busqueda ON auditoria (empresa_id, creado_en DESC);
CREATE INDEX auditoria_entidad  ON auditoria (empresa_id, entidad, entidad_id);
CREATE TRIGGER auditoria_inmutable BEFORE UPDATE OR DELETE ON auditoria
  FOR EACH ROW EXECUTE FUNCTION impedir_modificacion();

CREATE TABLE parametro (
  id            uuid PRIMARY KEY,
  empresa_id    uuid REFERENCES empresa(id),   -- NULL = valor global de CloudFarma
  clave         text NOT NULL,
  valor         jsonb NOT NULL,
  vigente_desde date NOT NULL,
  vigente_hasta date,
  creado_en     timestamptz NOT NULL DEFAULT now(),
  CHECK (vigente_hasta IS NULL OR vigente_hasta >= vigente_desde)
);
CREATE INDEX parametro_vigente ON parametro (clave, empresa_id, vigente_desde DESC);
-- RLS especial: se leen globales (empresa_id IS NULL) y propios.
ALTER TABLE parametro ENABLE ROW LEVEL SECURITY;
ALTER TABLE parametro FORCE ROW LEVEL SECURITY;
CREATE POLICY parametro_lectura ON parametro FOR SELECT
  USING (empresa_id IS NULL OR empresa_id = app_empresa_id());
CREATE POLICY parametro_escritura ON parametro FOR INSERT
  WITH CHECK (empresa_id = app_empresa_id());

CREATE TABLE idempotencia (
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  clave       text NOT NULL,
  ruta        text NOT NULL,
  hash_cuerpo text NOT NULL,
  respuesta   jsonb,
  estado_http smallint,
  creado_en   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (empresa_id, clave)
);
```

Aplicar la plantilla RLS a: `sede, caja, terminal, usuario, usuario_webauthn, usuario_sede, rol, rol_permiso, usuario_rol, sesion, autorizacion_supervisor, auditoria, idempotencia`.
Aplicar `impedir_borrado` a: `sede, caja, usuario, rol`.

## 4. Catálogo

```sql
-- Catálogo maestro compartido (sin empresa_id)
CREATE TABLE producto_maestro (
  id                 uuid PRIMARY KEY,
  gtin               text,
  nombre             text NOT NULL,
  forma_farmaceutica text,
  via                text,
  liberacion         text CHECK (liberacion IN ('inmediata','prolongada','retardada')),
  laboratorio        text,
  registro_invima    text,
  cum                text,          -- [POR VERIFICAR] uso en SISMED
  tipo_venta         text CHECK (tipo_venta IN ('libre','formula','controlado')),
  principios         jsonb,         -- [{"nombre":"Ibuprofeno","valor":400,"unidad":"mg"}]
  foto_url           text,
  fuente             text NOT NULL, -- 'oficial','empresa','curaduria'
  verificado         boolean NOT NULL DEFAULT false,
  actualizado_en     timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX producto_maestro_gtin ON producto_maestro (gtin) WHERE gtin IS NOT NULL;
CREATE INDEX producto_maestro_nombre ON producto_maestro USING gin (nombre gin_trgm_ops);
ALTER TABLE producto_maestro ENABLE ROW LEVEL SECURITY;
CREATE POLICY maestro_lectura ON producto_maestro FOR SELECT USING (true);
-- Escritura solo por cf_plataforma (sin política de escritura para cf_app).

CREATE TABLE categoria (
  id         uuid PRIMARY KEY,
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  padre_id   uuid REFERENCES categoria(id),
  nombre     text NOT NULL,
  grupo      text CHECK (grupo IN ('etico','popular','cuidado_personal','bebe','dispositivo','servicio','otro')),
  orden      smallint NOT NULL DEFAULT 100,
  activo     boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, padre_id, nombre)
);

CREATE TABLE laboratorio (
  id         uuid PRIMARY KEY,
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  nombre     text NOT NULL,
  activo     boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, nombre)
);

CREATE TABLE impuesto (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  nombre           text NOT NULL,          -- 'IVA 19 %', 'Excluido', 'Exento'…
  tipo             text NOT NULL CHECK (tipo IN ('iva','inc','bolsa','saludable','otro')),
  porcentaje_bp    integer CHECK (porcentaje_bp >= 0),   -- puntos básicos: 1900 = 19 %
  valor_fijo       bigint CHECK (valor_fijo >= 0),       -- para impuestos por unidad
  activo           boolean NOT NULL DEFAULT true,
  CHECK (porcentaje_bp IS NOT NULL OR valor_fijo IS NOT NULL)
);

CREATE TABLE principio_activo (
  id         uuid PRIMARY KEY,
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  nombre     text NOT NULL,
  nombre_normalizado text GENERATED ALWAYS AS (lower(nombre)) STORED,
  UNIQUE (empresa_id, nombre_normalizado)
);

CREATE TABLE producto (
  id                   uuid PRIMARY KEY,
  empresa_id           uuid NOT NULL REFERENCES empresa(id),
  producto_maestro_id  uuid REFERENCES producto_maestro(id),
  nombre               text NOT NULL,
  tipo                 text NOT NULL DEFAULT 'producto' CHECK (tipo IN ('producto','servicio','combo')),
  categoria_id         uuid REFERENCES categoria(id),
  laboratorio_id       uuid REFERENCES laboratorio(id),
  marca                text,
  forma_farmaceutica   text,
  via                  text,
  liberacion           text CHECK (liberacion IN ('inmediata','prolongada','retardada')),
  tipo_venta           text NOT NULL DEFAULT 'libre' CHECK (tipo_venta IN ('libre','formula','controlado')),
  poblacion_objetivo   text CHECK (poblacion_objetivo IN ('pediatrico','adulto','geriatrico','general')),
  refrigerado          boolean NOT NULL DEFAULT false,
  temp_min_c10         smallint,      -- décimas de °C: 20 = 2,0 °C
  temp_max_c10         smallint,
  maneja_lote          boolean NOT NULL DEFAULT true,
  fraccionable         boolean NOT NULL DEFAULT false,
  unidad_minima        text NOT NULL DEFAULT 'unidad',   -- 'tableta','capsula','sobre','frasco'…
  presentacion_cerrada_id uuid,       -- la "caja" de referencia para cajas abiertas (FK diferida abajo)
  minimo_u             integer CHECK (minimo_u >= 0),
  maximo_u             integer CHECK (maximo_u >= 0),
  ubicacion_defecto_id uuid,
  impuesto_id          uuid REFERENCES impuesto(id),
  precio_incluye_impuesto boolean NOT NULL DEFAULT true,
  registro_invima      text,
  registro_invima_vence date,
  info_cliente         text,
  firma_equivalencia   text,          -- ver F1-03 §6
  libro_grupo          text,          -- 'controlados','antibioticos'… (libro de movimientos)
  activo               boolean NOT NULL DEFAULT true,
  creado_en            timestamptz NOT NULL DEFAULT now(),
  creado_por           uuid,
  actualizado_en       timestamptz,
  actualizado_por      uuid,
  CHECK (maximo_u IS NULL OR minimo_u IS NULL OR maximo_u >= minimo_u),
  CHECK (tipo <> 'servicio' OR maneja_lote = false),
  CHECK (NOT refrigerado OR (temp_min_c10 IS NOT NULL AND temp_max_c10 IS NOT NULL))
);
CREATE INDEX producto_nombre ON producto USING gin (nombre gin_trgm_ops);
CREATE INDEX producto_equivalencia ON producto (empresa_id, firma_equivalencia) WHERE activo;

CREATE TABLE producto_principio (
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  producto_id  uuid NOT NULL REFERENCES producto(id),
  principio_activo_id uuid NOT NULL REFERENCES principio_activo(id),
  concentracion_valor numeric(12,4) NOT NULL CHECK (concentracion_valor > 0),
  concentracion_unidad text NOT NULL,            -- 'mg','g','mcg','UI','mg/5mL','%'
  PRIMARY KEY (producto_id, principio_activo_id)
);

CREATE TABLE presentacion (
  id              uuid PRIMARY KEY,
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  producto_id     uuid NOT NULL REFERENCES producto(id),
  nombre          text NOT NULL,                 -- 'Caja x50', 'Blíster x10', 'Unidad'
  factor_unidades integer NOT NULL CHECK (factor_unidades >= 1),
  es_venta        boolean NOT NULL DEFAULT true,
  es_compra       boolean NOT NULL DEFAULT false,
  precio_base     bigint CHECK (precio_base >= 0),
  activo          boolean NOT NULL DEFAULT true,
  UNIQUE (producto_id, factor_unidades, nombre)
);
ALTER TABLE producto ADD CONSTRAINT producto_presentacion_cerrada_fk
  FOREIGN KEY (presentacion_cerrada_id) REFERENCES presentacion(id) DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE codigo_barras (
  id              uuid PRIMARY KEY,
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  presentacion_id uuid NOT NULL REFERENCES presentacion(id),
  codigo          text NOT NULL CHECK (codigo ~ '^[0-9A-Za-z\-]{4,40}$'),
  tipo            text NOT NULL CHECK (tipo IN ('ean13','ean8','upc','interno','otro')),
  principal       boolean NOT NULL DEFAULT false,
  activo          boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, codigo)
);

CREATE TABLE lista_precios (
  id         uuid PRIMARY KEY,
  empresa_id uuid NOT NULL REFERENCES empresa(id),
  nombre     text NOT NULL,
  defecto    boolean NOT NULL DEFAULT false,
  activo     boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, nombre)
);
CREATE UNIQUE INDEX lista_precios_un_defecto ON lista_precios (empresa_id) WHERE defecto;

CREATE TABLE precio_lista (
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  lista_precios_id uuid NOT NULL REFERENCES lista_precios(id),
  presentacion_id uuid NOT NULL REFERENCES presentacion(id),
  precio          bigint NOT NULL CHECK (precio >= 0),
  PRIMARY KEY (lista_precios_id, presentacion_id)
);

-- Historial de precios (solo inserción): cada cambio de precio_base o precio_lista
CREATE TABLE historial_precio (
  id              uuid PRIMARY KEY,
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  presentacion_id uuid NOT NULL REFERENCES presentacion(id),
  lista_precios_id uuid,
  precio_anterior bigint,
  precio_nuevo    bigint NOT NULL,
  usuario_id      uuid,
  creado_en       timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER historial_precio_inmutable BEFORE UPDATE OR DELETE ON historial_precio
  FOR EACH ROW EXECUTE FUNCTION impedir_modificacion();

CREATE TABLE equivalencia_manual (
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  producto_id     uuid NOT NULL REFERENCES producto(id),
  equivalente_id  uuid NOT NULL REFERENCES producto(id),
  tipo            text NOT NULL CHECK (tipo IN ('agregar','excluir')),
  creado_por      uuid,
  creado_en       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (producto_id, equivalente_id),
  CHECK (producto_id <> equivalente_id)
);

CREATE TABLE foto_producto (
  id            uuid PRIMARY KEY,
  empresa_id    uuid NOT NULL REFERENCES empresa(id),
  producto_id   uuid NOT NULL REFERENCES producto(id),
  url           text NOT NULL,
  miniatura_96  text,
  miniatura_320 text,
  principal     boolean NOT NULL DEFAULT false,
  orden         smallint NOT NULL DEFAULT 0,
  activo        boolean NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX foto_un_principal ON foto_producto (producto_id) WHERE principal AND activo;

CREATE TABLE documento_producto (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  producto_id uuid NOT NULL REFERENCES producto(id),
  tipo        text NOT NULL CHECK (tipo IN ('registro_invima','ficha_tecnica','certificado_analisis','otro')),
  archivo_url text NOT NULL,
  vence_en    date,
  activo      boolean NOT NULL DEFAULT true
);

CREATE TABLE importacion (
  id           uuid PRIMARY KEY,
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  tipo         text NOT NULL CHECK (tipo IN ('productos','inventario_inicial','precios')),
  archivo_url  text NOT NULL,
  mapeo        jsonb,
  estado       text NOT NULL DEFAULT 'cargado'
               CHECK (estado IN ('cargado','mapeado','validado','aplicado','fallido')),
  filas_total  integer,
  filas_ok     integer,
  filas_error  integer,
  errores_url  text,
  creado_por   uuid NOT NULL,
  creado_en    timestamptz NOT NULL DEFAULT now()
);
```

RLS a: `categoria, laboratorio, impuesto, principio_activo, producto, producto_principio, presentacion, codigo_barras, lista_precios, precio_lista, historial_precio, equivalencia_manual, foto_producto, documento_producto, importacion`.
`impedir_borrado` a: `categoria, laboratorio, impuesto, producto, presentacion, codigo_barras, lista_precios`.

## 5. Inventario

```sql
CREATE TABLE ubicacion (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  sede_id     uuid NOT NULL REFERENCES sede(id),
  padre_id    uuid REFERENCES ubicacion(id),
  nombre      text NOT NULL,
  codigo      text NOT NULL,                  -- 'CEN-EXH-A-02'
  condicion   text NOT NULL DEFAULT 'ambiente'
              CHECK (condicion IN ('ambiente','refrigerado','control_especial','cuarentena','devoluciones')),
  vendible    boolean NOT NULL DEFAULT true,
  prioridad_venta smallint NOT NULL DEFAULT 100,  -- menor = se vende primero (exhibición antes que bodega)
  temp_min_c10 smallint,
  temp_max_c10 smallint,
  activo      boolean NOT NULL DEFAULT true,
  UNIQUE (empresa_id, codigo),
  CHECK (condicion NOT IN ('cuarentena','devoluciones') OR vendible = false)
);

CREATE TABLE lote (
  id           uuid PRIMARY KEY,
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  producto_id  uuid NOT NULL REFERENCES producto(id),
  numero       text NOT NULL,                 -- 'SIN-LOTE' para productos sin manejo de lote
  vence_en     date,                          -- NULL solo si el producto no maneja lote
  creado_en    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (producto_id, numero, vence_en)
);
CREATE INDEX lote_vencimiento ON lote (empresa_id, vence_en);

-- Existencia materializada por lote y ubicación (se actualiza en la MISMA transacción del movimiento)
CREATE TABLE existencia (
  empresa_id     uuid NOT NULL REFERENCES empresa(id),
  lote_id        uuid NOT NULL REFERENCES lote(id),
  ubicacion_id   uuid NOT NULL REFERENCES ubicacion(id),
  producto_id    uuid NOT NULL REFERENCES producto(id),   -- desnormalizado para consultas
  sede_id        uuid NOT NULL REFERENCES sede(id),        -- desnormalizado
  unidades       integer NOT NULL DEFAULT 0,              -- puede ser < 0 solo por sincronización sin conexión
  unidades_caja_abierta integer NOT NULL DEFAULT 0 CHECK (unidades_caja_abierta >= 0),
  version        bigint NOT NULL DEFAULT 0,
  actualizado_en timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (lote_id, ubicacion_id)
);
CREATE INDEX existencia_producto ON existencia (empresa_id, sede_id, producto_id) WHERE unidades <> 0;

CREATE TABLE movimiento_inventario (
  id              uuid PRIMARY KEY,
  empresa_id      uuid NOT NULL REFERENCES empresa(id),
  sede_id         uuid NOT NULL REFERENCES sede(id),
  producto_id     uuid NOT NULL REFERENCES producto(id),
  lote_id         uuid NOT NULL REFERENCES lote(id),
  ubicacion_id    uuid NOT NULL REFERENCES ubicacion(id),
  tipo            text NOT NULL CHECK (tipo IN (
                    'carga_inicial','compra','venta','devolucion_venta','devolucion_proveedor',
                    'traslado_salida','traslado_entrada','ajuste_positivo','ajuste_negativo',
                    'merma','anulacion')),
  unidades        integer NOT NULL CHECK (unidades <> 0),   -- + entra, − sale
  delta_caja_abierta integer NOT NULL DEFAULT 0,             -- cambio en unidades_caja_abierta
  costo_unitario_milesimas bigint CHECK (costo_unitario_milesimas >= 0), -- milésimas de peso por unidad mínima
  documento_tipo  text NOT NULL,                             -- 'ajuste','traslado','conteo','venta','compra'…
  documento_id    uuid NOT NULL,
  movimiento_origen_id uuid REFERENCES movimiento_inventario(id),  -- para devoluciones/anulaciones
  motivo          text,
  usuario_id      uuid NOT NULL,
  terminal_id     uuid,
  sin_conexion    boolean NOT NULL DEFAULT false,
  ocurrido_en     timestamptz NOT NULL,                      -- cuándo pasó (puede ser antes si fue sin conexión)
  creado_en       timestamptz NOT NULL DEFAULT now(),
  CHECK (tipo NOT IN ('ajuste_positivo','ajuste_negativo','merma','anulacion') OR motivo IS NOT NULL)
);
CREATE INDEX kardex ON movimiento_inventario (empresa_id, producto_id, ocurrido_en);
CREATE INDEX mov_documento ON movimiento_inventario (empresa_id, documento_tipo, documento_id);
CREATE TRIGGER movimiento_inmutable BEFORE UPDATE OR DELETE ON movimiento_inventario
  FOR EACH ROW EXECUTE FUNCTION impedir_modificacion();

-- Costo promedio ponderado por producto y sede, en pesos por unidad mínima (ver F1-04 §8)
CREATE TABLE costo_promedio (
  empresa_id     uuid NOT NULL REFERENCES empresa(id),
  sede_id        uuid NOT NULL REFERENCES sede(id),
  producto_id    uuid NOT NULL REFERENCES producto(id),
  costo_unitario_milesimas bigint NOT NULL CHECK (costo_unitario_milesimas >= 0), -- milésimas de peso por unidad mínima
  unidades_base  integer NOT NULL,
  actualizado_en timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (sede_id, producto_id)
);

CREATE TABLE ajuste (
  id          uuid PRIMARY KEY,
  empresa_id  uuid NOT NULL REFERENCES empresa(id),
  sede_id     uuid NOT NULL REFERENCES sede(id),
  tipo        text NOT NULL CHECK (tipo IN ('ajuste','merma','carga_inicial')),
  motivo_codigo text NOT NULL,     -- 'vencido','averiado','robo','error_conteo','carga_inicial'…
  observacion text,
  autorizacion_id uuid REFERENCES autorizacion_supervisor(id),
  usuario_id  uuid NOT NULL,
  confirmado_en timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER ajuste_inmutable BEFORE UPDATE OR DELETE ON ajuste
  FOR EACH ROW EXECUTE FUNCTION impedir_modificacion();

CREATE TABLE traslado (
  id           uuid PRIMARY KEY,
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  origen_ubicacion_id  uuid NOT NULL REFERENCES ubicacion(id),
  destino_ubicacion_id uuid NOT NULL REFERENCES ubicacion(id),
  estado       text NOT NULL CHECK (estado IN ('en_transito','recibido','anulado')),
  enviado_por  uuid NOT NULL,
  enviado_en   timestamptz NOT NULL DEFAULT now(),
  recibido_por uuid,
  recibido_en  timestamptz,
  CHECK (origen_ubicacion_id <> destino_ubicacion_id)
);

CREATE TABLE conteo (
  id           uuid PRIMARY KEY,
  empresa_id   uuid NOT NULL REFERENCES empresa(id),
  ubicacion_id uuid NOT NULL REFERENCES ubicacion(id),
  estado       text NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto','cerrado','anulado')),
  ciego        boolean NOT NULL DEFAULT true,
  abierto_por  uuid NOT NULL,
  abierto_en   timestamptz NOT NULL DEFAULT now(),
  cerrado_por  uuid,
  cerrado_en   timestamptz
);

CREATE TABLE conteo_linea (
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  conteo_id        uuid NOT NULL REFERENCES conteo(id),
  lote_id          uuid NOT NULL REFERENCES lote(id),
  unidades_sistema integer NOT NULL,     -- foto al cerrar
  unidades_contadas integer NOT NULL CHECK (unidades_contadas >= 0),
  cajas_cerradas_contadas integer,
  sueltas_contadas integer,
  PRIMARY KEY (conteo_id, lote_id)
);
```

RLS a: `ubicacion, lote, existencia, costo_promedio, movimiento_inventario, ajuste, traslado, conteo, conteo_linea`.

> **Nota sobre costos:** el costo por unidad mínima de un producto barato puede ser fraccionario (una caja de 100 tabletas a $1.550 = $15,5 por tableta). Por eso el costo promedio se guarda en **milésimas de peso**; los valores en pesos que se muestran o se suman en documentos se redondean al peso entero (RG-10).
`impedir_borrado` a: `ubicacion, lote`.

## 6. Datos iniciales al crear una empresa

| Elemento | Valores |
|---|---|
| Roles | Administrador, Regente, Cajero, Bodega, Contador (con permisos de la plantilla, ver F1-02 §4) |
| Ubicaciones | `GENERAL` (ambiente, vendible, prioridad 10), `BODEGA` (ambiente, vendible, prioridad 50), `CUARENTENA` (no vendible), `DEVOLUCIONES` (no vendible) |
| Lista de precios | "Público general" (defecto) |
| Impuestos | Plantillas [POR VERIFICAR clasificación]: "Excluido", "Exento", "IVA 19 %", "IVA 5 %", "Impuesto a bolsas" |
| Categorías | Éticos, Populares, Cuidado personal, Bebé, Dispositivos médicos, Servicios |
| Parámetros | Ver F1-02 §9 |

## 7. Pruebas obligatorias del esquema

1. Con `app.empresa_id = A`, **no** se ve ni se puede insertar nada de la empresa B (todas las tablas).
2. `UPDATE` y `DELETE` sobre `movimiento_inventario`, `auditoria`, `ajuste`, `historial_precio` fallan.
3. `DELETE` sobre maestros falla con mensaje de inactivar.
4. Una ubicación de cuarentena no puede marcarse como vendible.
5. Un movimiento de ajuste o merma sin motivo falla.
6. Un código de barras repetido dentro de la misma empresa falla; en empresas distintas se permite.
