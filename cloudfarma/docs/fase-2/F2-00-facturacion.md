# F2-00 · Facturación y modos de operación

> Reglas de trabajo: [CLAUDE.md](../../CLAUDE.md) · Índice: [docs/00-indice.md](../00-indice.md) · Contexto normativo: [16-facturacion-electronica.md](../16-facturacion-electronica.md)

**Estado:** decisión tomada por el dueño del producto. Cierra **P-01** (parcialmente: el proveedor real se elige después) y **P-02** (totalmente).

---

## 1. Decisión en una página

CloudFarma tiene **3 modos de operación**. Se elige al crear la empresa y lo puede cambiar después un administrador (sección 9).

| Modo | Para quién | Documento que se emite | Va a la DIAN |
|---|---|---|---|
| **1. Básico** (`basico`) | Droguerías de barrio no obligadas a facturar (persona natural no responsable de IVA, ingresos < 3.500 UVT) o que aún no usan facturación electrónica | **Comprobante de venta** interno | No |
| **2. POS electrónico** (`pos_electronico`) | Droguerías formalizadas que quieren la caja más ágil | **Tiquete POS electrónico** hasta 5 UVT; **factura electrónica** por encima de 5 UVT o cuando el cliente la pida (automático) | Sí, por el proveedor |
| **3. Facturación electrónica** (`factura_electronica`) | Droguerías que prefieren un solo tipo de documento (p. ej. muchas ventas a empresas o instituciones) | **Factura electrónica** en toda venta (a consumidor final si el cliente no se identifica) | Sí, por el proveedor |

**Proveedor tecnológico:** no se elige todavía. Se construye detrás de un **conector** con un **proveedor simulado** y, después, un primer proveedor real (sección 5).

**El modo no depende del plan comercial:** cualquier plan puede usar cualquier modo. Lo que cambia por plan es el **cupo de documentos electrónicos** (pendiente de definir con los costos, P-01).

---

## 2. Principio de independencia (regla global RG-19)

> **RG-19.** La venta, el inventario, la caja, las compras, la cartera y los reportes **nunca dependen** del módulo de facturación. Una venta se registra igual en los tres modos. La facturación es un paso **posterior** que lee la venta ya registrada y genera su documento.

Consecuencias obligatorias:

1. El servicio de ventas **no importa** nada del módulo de facturación. La comunicación es por un **evento** `venta.registrada` (en la misma transacción se crea el registro en `documento_venta` con estado `pendiente`; el envío al proveedor ocurre fuera de la transacción).
2. Si el proveedor está caído, **la venta no se detiene**: el cliente se lleva su producto y su comprobante (sección 6, contingencia).
3. La caja no tiene `if modo == ...` repartidos por el código. Hay **un único punto** que decide el tipo de documento (`elegir_tipo_documento`, sección 4) y la interfaz solo consulta su resultado.
4. Las pruebas de ventas, inventario y caja se corren **en los tres modos** y deben dar los mismos movimientos de inventario y caja (sección 14).

```
[Caja] ──registrar_venta()──► venta + movimientos inventario + movimiento caja + documento_venta(pendiente)
                                         │  (commit)
                                         ▼
                          [Facturación] elegir conector según modo
                              ├─ basico              → numerar comprobante interno → estado "emitido"
                              ├─ pos_electronico     → conector.emitir(tiquete_pos | factura)
                              └─ factura_electronica → conector.emitir(factura)
```

---

## 3. Los tres modos en detalle

### 3.1 Modo Básico

- Toda venta genera un **Comprobante de venta** con consecutivo propio por sede (`CV-<prefijo sede>-<número>`).
- Funciona todo lo demás: inventario, caja, arqueo, cartera, compras, reportes, utilidades, comprobante impreso, **QR** al comprobante digital, **WhatsApp** por enlace y correo.
- **No** hay integración con la DIAN ni con proveedores. El sistema funciona aunque nunca se configure un proveedor.
- **Prohibido** que la palabra "factura" aparezca en el documento, en la página del comprobante digital o en las pantallas de este modo.
- Leyenda obligatoria en el pie (impreso y digital): **"Documento interno. No es factura electrónica de venta."**
- Si un cliente pide factura electrónica: mensaje en la caja "Esta droguería no expide factura electrónica" y la venta continúa con el comprobante.
- Protecciones propias del modo: sección 10.

### 3.2 Modo POS electrónico

- Regla automática (no la decide el cajero):
  - total ≤ 5 UVT **y** el cliente no pide factura → **tiquete POS electrónico** (documento equivalente electrónico).
  - total > 5 UVT **o** el cliente pide factura → **factura electrónica** con los datos del adquirente.
- Sin identificación del cliente, el tiquete va a **consumidor final** según el anexo técnico vigente [POR VERIFICAR la identificación exacta que exige el anexo].
- La cabecera de la caja muestra en todo momento el documento que saldrá ("Documento: Tiquete POS" / "Documento: Factura electrónica") y cambia **en vivo** cuando el total cruza el tope.
- Al cruzar a factura electrónica, la ventana de cobro **exige** los datos obligatorios del adquirente antes de finalizar (campos en rojo).

### 3.3 Modo Facturación electrónica

- Toda venta genera **factura electrónica**.
- Si el cliente no se identifica, se emite a **consumidor final** [POR VERIFICAR identificación exacta según anexo técnico].
- Si se identifica, se piden los datos obligatorios del adquirente.
- Cada documento consume cupo; la pantalla de configuración lo advierte al elegir este modo.

### 3.4 Lo que es igual en los tres

Flujo de venta, búsqueda, escaneo, FEFO, cajas abiertas, promociones, fórmula y controlados, pagos mixtos, crédito, arqueo, impresión, comprobante digital (QR / WhatsApp / correo), devolución del producto al **mismo lote**, reportes.

---

## 4. Elección del tipo de documento (único punto de decisión)

```python
# app/facturacion/reglas.py
from enum import StrEnum

class Modo(StrEnum):
    BASICO = "basico"
    POS_ELECTRONICO = "pos_electronico"
    FACTURA_ELECTRONICA = "factura_electronica"

class TipoDocumento(StrEnum):
    COMPROBANTE_INTERNO = "comprobante_interno"
    TIQUETE_POS = "tiquete_pos"
    FACTURA = "factura"

def elegir_tipo_documento(modo: Modo, total: int, uvt: int, tope_pos_uvt: int,
                          cliente_pide_factura: bool) -> TipoDocumento:
    """Única función que decide el documento. La usan la caja (para mostrarlo en vivo)
    y el servicio de facturación (para emitirlo). Dinero en pesos enteros (RG de dinero)."""
    if modo is Modo.BASICO:
        return TipoDocumento.COMPROBANTE_INTERNO
    if modo is Modo.FACTURA_ELECTRONICA:
        return TipoDocumento.FACTURA
    # POS electrónico: tope en pesos = uvt * tope_pos_uvt (2026: 52.374 * 5 = 261.870)
    if cliente_pide_factura or total > uvt * tope_pos_uvt:
        return TipoDocumento.FACTURA
    return TipoDocumento.TIQUETE_POS
```

- `uvt` y `tope_pos_uvt` se leen de `parametro` con su **vigencia** a la fecha de la venta (no se escriben en el código).
- El tipo elegido se **guarda en la venta** (`documento_venta.tipo`) y no cambia después, aunque cambie el modo o la UVT.
- La venta en contingencia o sin internet usa los parámetros guardados en la PWA (deben estar vigentes; si la caja lleva más de 24 h sin sincronizar parámetros, aviso en la barra superior).

---

## 5. Conector de proveedores

### 5.1 Interfaz

```python
# app/facturacion/conectores/base.py
from typing import Protocol
from dataclasses import dataclass

@dataclass(frozen=True)
class ResultadoEmision:
    estado: str                 # "validado" | "rechazado" | "error_temporal"
    cufe_cude: str | None       # código único del documento
    qr_dian: str | None         # contenido/enlace de verificación DIAN
    xml_url: str | None         # XML validado (almacenado en S3 por CloudFarma)
    mensaje: str | None         # mensaje del proveedor/DIAN (para traducir a lenguaje claro)
    referencia_proveedor: str | None

class ConectorFacturacion(Protocol):
    codigo: str  # "simulado", "factus", "the_factory_hka", ...
    def emitir(self, doc: "DocumentoNormalizado") -> ResultadoEmision: ...
    def emitir_nota(self, nota: "NotaNormalizada") -> ResultadoEmision: ...
    def consultar_estado(self, referencia_proveedor: str) -> ResultadoEmision: ...
    def probar_credenciales(self) -> bool: ...
```

- `DocumentoNormalizado` es un modelo Pydantic **propio de CloudFarma** (emisor, adquirente, líneas, impuestos, pagos, numeración, tipo). Cada adaptador lo traduce al formato de su proveedor. La lógica de negocio **nunca** ve el formato del proveedor.
- Credenciales del proveedor por empresa, **cifradas** (nunca en texto plano ni en logs).
- Todo envío es **idempotente**: la llave es `documento_venta.id`; reenviar el mismo documento no crea uno nuevo en el proveedor.

### 5.2 Orden de implementación

| Orden | Adaptador | Para qué |
|---|---|---|
| 1 | **Simulado** (`simulado`) | Desarrollo y pruebas: genera CUFE/CUDE de prueba, puede configurarse para responder validado, rechazado, demora o caída |
| 2 | **Primer proveedor real** [DECISIÓN PENDIENTE P-01] | Candidatos que son proveedores tecnológicos puros: Factus, The Factory HKA, Carvajal |
| 3+ | Otros | **API personalizada** (webhook configurable), y evaluar Siigo y Alegra |

> Nota: Siigo y Alegra también venden su propio POS (son competencia). Antes de integrarlos, verificar si sus APIs permiten emitir desde un software de terceros, en qué condiciones y con qué costo.

---

## 6. Ciclo de vida del documento, cola y contingencia

### 6.1 Estados

```
pendiente ──► enviado ──► validado
    │            │
    │            ├──► rechazado ──(corrección + reenvío)──► enviado
    │            └──► error_temporal ──(reintento)──► enviado
    └──► contingencia ──(vuelve servicio)──► enviado
emitido   (solo modo Básico: numerado internamente, estado final)
```

### 6.2 Reglas

- El envío lo hace un **trabajador en segundo plano** (cola en Redis + tabla como fuente de verdad), nunca la petición HTTP de la caja.
- **Reintentos** con espera creciente: 30 s, 2 min, 10 min, 30 min y luego cada hora.
- **Contingencia:** si el proveedor o la DIAN no responden (o la caja está sin internet), la venta se entrega al cliente con su representación impresa/digital marcada como **contingencia** y queda en cola. Debe transmitirse **dentro de las 48 horas** (Decreto 358 de 2020).
- **Alertas de contingencia** en la barra superior de la caja y en el tablero del administrador: conteo de documentos pendientes y **tiempo restante** del más antiguo. Alarma fuerte cuando falten menos de 6 horas.
- **Rechazos:** el mensaje del proveedor/DIAN se traduce a lenguaje claro con la acción sugerida (p. ej. "El NIT del cliente no es válido: corrija el dato y reenvíe"). Un rechazo **no** reversa la venta ni el inventario.
- El comprobante digital (`/c/{token}`) muestra el estado y, cuando el documento queda validado, se actualiza solo con el CUFE/CUDE y el QR de la DIAN.

---

## 7. Devoluciones y anulaciones por modo

La parte de inventario y caja es **idéntica** en los tres modos: la mercancía vuelve al **mismo lote** y ubicación, y el dinero sale por el medio elegido (con autorización del supervisor si así está configurado). Lo único que cambia es el documento:

| Modo | Documento de la devolución o anulación |
|---|---|
| Básico | **Comprobante de devolución** interno (`DV-<prefijo>-<número>`), con referencia al comprobante original y la misma leyenda "no es factura electrónica" |
| POS electrónico (venta con tiquete POS) | **Nota de ajuste del documento equivalente electrónico** [POR VERIFICAR nombre y reglas exactas según Res. 165/2023 y anexo técnico] |
| POS electrónico (venta con factura) y Facturación electrónica | **Nota crédito electrónica** referenciando el CUFE original |

- **Nada se borra (RG-01):** una venta no se "elimina"; se anula con su documento.
- Devolución parcial: nota por las líneas y cantidades devueltas.
- Si la venta original aún no está validada (contingencia), la nota queda en cola **después** de ella (orden garantizado por documento origen).

---

## 8. Numeraciones

| Modo | Numeración | Dónde se configura |
|---|---|---|
| Básico | Consecutivo interno por sede (y prefijo por caja opcional). Sin resolución DIAN | Configuración → Facturación |
| POS electrónico / Facturación electrónica | **Rangos autorizados por la DIAN** (prefijo, desde, hasta, número y fecha de resolución, vigencia) por tipo de documento, **por sede y por caja** | Configuración → Facturación → Numeraciones |

- **Alertas** al administrador cuando un rango llegue al 80 % y al 95 % de uso, y 30 días antes de su vencimiento.
- Si un rango se agota o vence, la caja **no se bloquea**: avisa y el documento queda `pendiente` hasta que se cargue un rango nuevo (cuenta dentro de la contingencia; la alerta lo deja claro).
- La asignación del número es atómica (`SELECT … FOR UPDATE` sobre el rango) para que dos cajas nunca usen el mismo número.
- Sin internet: cada caja reserva un **bloque** de números de su rango al sincronizar (p. ej. 200) para poder seguir vendiendo; los no usados se liberan al cierre.

---

## 9. Cambio de modo

- Solo un usuario con permiso `facturacion.cambiar_modo` (administrador), con **verificación en dos pasos** en el momento del cambio.
- Motivo obligatorio. Queda en **auditoría** con el modo anterior, el nuevo y la fecha.
- El cambio aplica **hacia adelante**, desde la siguiente venta. Los documentos anteriores **no se transmiten ni se modifican**.
- Cada tipo de documento tiene su **propia numeración**; el cambio no reinicia ni mezcla consecutivos.
- Para pasar a `pos_electronico` o `factura_electronica`, el sistema exige antes: proveedor configurado y probado (`probar_credenciales`), y al menos un rango de numeración vigente para cada tipo que se vaya a emitir. Si falta algo, muestra la lista de pendientes y no deja cambiar.
- Pasar de un modo con DIAN a **Básico**: permitido, con advertencia clara de que el dueño confirma no estar obligado a facturar, y **nueva declaración** (sección 10).
- No se puede cambiar el modo con documentos en **contingencia** sin transmitir (primero se resuelven).
- El cambio se aplica por **empresa** [DECISIÓN PENDIENTE: ¿permitir modo distinto por sede? Por defecto, no].

---

## 10. Protección del modo Básico

El sistema **no decide** si el negocio está obligado a facturar; lo declara el dueño. Pero lo ayuda a no equivocarse:

1. **Declaración de régimen.** Al elegir Básico, el dueño marca: *"Declaro que mi negocio no está obligado a expedir factura electrónica y que esta decisión es mi responsabilidad."* Se guarda con usuario, fecha, IP y versión del texto en auditoría. Se repite cada **1 de enero** (los topes cambian con la UVT del año).
2. **Leyenda obligatoria** en todos los comprobantes (sección 3.1).
3. **Alerta de tope.** El sistema suma las ventas del año calendario de la empresa (todas las sedes) y compara contra **3.500 UVT** (parámetro `tope_no_obligado_uvt`; 2026 ≈ $183.309.000):
   - 80 %: aviso al administrador en el tablero y por correo.
   - 100 %: aviso destacado y permanente en el tablero: "Sus ventas del año superan el tope de no obligados. Consulte con su contador; probablemente debe facturar electrónicamente." Con botón **"Activar facturación electrónica"** que lleva a la sección 9.
   - El aviso **no bloquea** la venta.
4. **Texto de ayuda** en la configuración: quiénes no están obligados (persona natural, no responsable de IVA, ingresos < 3.500 UVT) y la advertencia de que vender productos gravados con IVA puede hacer al negocio responsable. Recomendación de validar con un contador.

> Las ventas en Básico cuentan para el tope aunque sean comprobantes internos: es el mejor indicador que tiene el dueño.

---

## 11. Modelo de datos

```sql
-- Configuración de facturación por empresa
CREATE TABLE config_facturacion (
  empresa_id         uuid PRIMARY KEY REFERENCES empresa(id),
  modo               text NOT NULL DEFAULT 'basico'
                     CHECK (modo IN ('basico','pos_electronico','factura_electronica')),
  conector           text CHECK (conector IS NULL OR conector ~ '^[a-z_]+$'),
  credenciales_cifradas bytea,          -- cifrado con llave de la plataforma (KMS)
  conector_probado_en timestamptz,
  actualizado_en     timestamptz NOT NULL DEFAULT now(),
  CHECK (modo = 'basico' OR conector IS NOT NULL)
);

-- Historial de modos (solo inserción)
CREATE TABLE historial_modo_facturacion (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  modo_anterior    text,
  modo_nuevo       text NOT NULL,
  motivo           text NOT NULL,
  usuario_id       uuid NOT NULL REFERENCES usuario(id),
  vigente_desde    timestamptz NOT NULL DEFAULT now()
);

-- Declaraciones de régimen del modo Básico (solo inserción)
CREATE TABLE declaracion_regimen (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  anio             int  NOT NULL,
  version_texto    text NOT NULL,
  usuario_id       uuid NOT NULL REFERENCES usuario(id),
  ip               inet,
  aceptada_en      timestamptz NOT NULL DEFAULT now()
);

-- Rangos de numeración (internos y DIAN)
CREATE TABLE numeracion (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  sede_id          uuid NOT NULL REFERENCES sede(id),
  caja_id          uuid REFERENCES caja(id),
  tipo             text NOT NULL CHECK (tipo IN ('comprobante_interno','devolucion_interna',
                     'tiquete_pos','nota_ajuste_pos','factura','nota_credito')),
  prefijo          text NOT NULL,
  desde            bigint NOT NULL CHECK (desde > 0),
  hasta            bigint CHECK (hasta IS NULL OR hasta >= desde),  -- NULL solo en internos
  siguiente        bigint NOT NULL,
  resolucion_numero text,
  resolucion_fecha date,
  vigente_desde    date,
  vigente_hasta    date,
  activo           boolean NOT NULL DEFAULT true,
  CHECK (siguiente >= desde),
  CHECK (tipo IN ('comprobante_interno','devolucion_interna') OR
         (hasta IS NOT NULL AND resolucion_numero IS NOT NULL AND vigente_hasta IS NOT NULL))
);

-- Documento de cada venta / devolución
CREATE TABLE documento_venta (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  sede_id          uuid NOT NULL REFERENCES sede(id),
  venta_id         uuid NOT NULL,                 -- FK a venta(id) al crear la tabla venta (F2)
  documento_origen_id uuid REFERENCES documento_venta(id), -- para notas y devoluciones
  modo             text NOT NULL,                 -- modo vigente al momento de la venta
  tipo             text NOT NULL,                 -- mismo dominio que numeracion.tipo
  numeracion_id    uuid REFERENCES numeracion(id),
  prefijo          text,
  numero           bigint,
  estado           text NOT NULL CHECK (estado IN ('pendiente','emitido','enviado','validado',
                     'rechazado','error_temporal','contingencia')),
  en_contingencia_desde timestamptz,
  cufe_cude        text,
  qr_dian          text,
  xml_url          text,
  referencia_proveedor text,
  ultimo_mensaje   text,
  intentos         int NOT NULL DEFAULT 0,
  creado_en        timestamptz NOT NULL DEFAULT now(),
  actualizado_en   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (numeracion_id, numero),
  CHECK (modo <> 'basico' OR tipo IN ('comprobante_interno','devolucion_interna')),
  CHECK (estado <> 'emitido' OR tipo IN ('comprobante_interno','devolucion_interna'))
);
CREATE INDEX ON documento_venta (empresa_id, estado) WHERE estado NOT IN ('emitido','validado');
CREATE INDEX ON documento_venta (venta_id);

-- Bitácora de cada intento con el proveedor (solo inserción)
CREATE TABLE envio_documento (
  id               uuid PRIMARY KEY,
  empresa_id       uuid NOT NULL REFERENCES empresa(id),
  documento_id     uuid NOT NULL REFERENCES documento_venta(id),
  conector         text NOT NULL,
  resultado        text NOT NULL,
  mensaje          text,
  duracion_ms      int,
  creado_en        timestamptz NOT NULL DEFAULT now()
);
```

- Todas las tablas con **RLS** según la plantilla de F1-01.
- `historial_modo_facturacion`, `declaracion_regimen` y `envio_documento` con los disparadores `impedir_modificacion()` e `impedir_borrado()`.
- `documento_venta` no se borra (`impedir_borrado()`); solo cambia de estado por el servicio de facturación.
- Parámetros nuevos en `parametro` (con vigencia): `tope_no_obligado_uvt = 3500`, `contingencia_horas = 48`, `alerta_rango_pct = 80,95`, `alerta_rango_dias = 30`. Ya existen `uvt` y `tope_pos_uvt`.
- Permisos nuevos: `facturacion.ver`, `facturacion.configurar`, `facturacion.cambiar_modo`, `facturacion.reenviar`, `facturacion.numeraciones`.

---

## 12. Endpoints

| Método y ruta | Permiso | Descripción |
|---|---|---|
| `GET /api/facturacion/config` | `facturacion.ver` | Modo, conector, estado de credenciales (nunca las credenciales) |
| `PUT /api/facturacion/conector` | `facturacion.configurar` | Guarda conector y credenciales cifradas |
| `POST /api/facturacion/conector/probar` | `facturacion.configurar` | Llama `probar_credenciales()` |
| `POST /api/facturacion/modo` | `facturacion.cambiar_modo` + 2FA | Cambia el modo (valida requisitos de la sección 9) |
| `POST /api/facturacion/declaracion` | `facturacion.cambiar_modo` | Registra la declaración de régimen |
| `GET/POST/PUT /api/facturacion/numeraciones` | `facturacion.numeraciones` | Rangos por sede/caja |
| `GET /api/facturacion/documentos?estado=…` | `facturacion.ver` | Bandeja de documentos (pendientes, rechazados, contingencia) |
| `POST /api/facturacion/documentos/{id}/reenviar` | `facturacion.reenviar` | Reenvío manual (idempotente) |
| `GET /api/facturacion/tope` | `facturacion.ver` | Acumulado del año vs. tope de no obligados |
| `GET /api/caja/documento-previsto?total=…&pide_factura=…` | caja | Devuelve el tipo que saldrá (la PWA también lo calcula sin internet con la misma regla) |

---

## 13. Interfaz

**Configuración → Facturación** (pantalla nueva):
- Tarjetas de los **3 modos** con su descripción y la marca del modo actual.
- Bloque **Proveedor**: selector de conector, credenciales, botón "Probar conexión" con resultado.
- Bloque **Numeraciones**: tabla por sede/caja/tipo con uso (barra de porcentaje) y vencimiento.
- Bloque **Tope de no obligados** (solo modo Básico): acumulado del año, barra contra 3.500 UVT, fecha de la última declaración.
- Bandeja de **documentos con problema** (rechazados, contingencia) con reenvío.

**Efectos en la caja (sin cambiar el diseño aprobado):**
- Indicador "Documento" en la columna de venta: *Comprobante de venta* / *Tiquete POS* / *Factura electrónica*, que cambia en vivo en el modo POS.
- Botón "Pide factura" en la ventana de cobro: oculto en Básico.
- Barra superior: indicador de contingencia (conteo y tiempo restante) solo en los modos con DIAN.
- Tiquete impreso y comprobante digital con las leyendas del modo.

Bocetos de las ventanas de cobro, fórmula médica, cliente y devolución: [docs/bocetos/](../bocetos/README.md) (05 a 08). La pantalla Configuración → Facturación aún no tiene boceto.

---

## 14. Pruebas obligatorias

1. **Mismos efectos en los 3 modos:** la misma venta (con cajas abiertas, FEFO, pago mixto) produce movimientos de inventario y caja **idénticos** en `basico`, `pos_electronico` y `factura_electronica`.
2. `elegir_tipo_documento`: tabla de casos con total = tope − 1, = tope, = tope + 1, con y sin "pide factura", en los 3 modos (prueba de propiedades con Hypothesis).
3. Modo Básico: ningún texto generado (tiquete, PDF, página del comprobante, pantallas) contiene la palabra "factura"; todos contienen la leyenda.
4. Proveedor simulado caído: la venta se completa, el documento queda en `contingencia`, se reintenta al volver y pasa a `validado`.
5. Contingencia: alerta cuando el documento más antiguo supera el umbral de horas configurado.
6. Rechazo: la venta y el inventario no cambian; tras corregir y reenviar queda `validado`.
7. Idempotencia: reenviar dos veces el mismo documento no crea dos documentos en el proveedor.
8. Concurrencia de numeración: 2 cajas emitiendo a la vez nunca repiten número.
9. Rango agotado o vencido: la caja no se bloquea y el documento queda pendiente con alerta.
10. Devolución en cada modo: genera el documento correcto, referencia al original y regresa al mismo lote.
11. Cambio de modo: exige 2FA, requisitos y motivo; se audita; los documentos anteriores no cambian; numeraciones separadas; bloqueado si hay contingencia pendiente.
12. Alerta de tope: dispara al 80 % y al 100 % con datos de prueba; no bloquea la venta.
13. RLS: una empresa no ve documentos, numeraciones ni configuración de otra.
14. Credenciales del proveedor nunca aparecen en respuestas de la API ni en logs.

---

## 15. Pendientes

| Código | Tema | Responsable |
|---|---|---|
| P-01 | Primer proveedor real y costos / cupos por plan | Dueño del producto |
| P-10 | Identificación exacta de "consumidor final" y nombre/reglas de la nota de ajuste del documento equivalente POS según el anexo técnico vigente | Verificar con contador / anexo DIAN |
| P-11 | ¿Permitir modo distinto por sede? (por defecto: no, un modo por empresa) | Dueño del producto |
