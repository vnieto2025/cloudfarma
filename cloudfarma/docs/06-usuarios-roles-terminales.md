> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 6. Usuarios, roles, permisos y dispositivos

### 6.1 Roles base

| Rol | Para quién | Acceso típico |
|---|---|---|
| **Administrador** | Dueño o gerente | Todo |
| **Regente** | Responsable farmacéutico | Farmacia, controlados, inventario, lotes, compras, reportes operativos |
| **Cajero** | Personal de mostrador | Caja, clientes, créditos (abonos), sus turnos. **No ve costos ni utilidad.** |
| **Bodega** | Auxiliar de inventario | Compras, recepción, lotes, ubicaciones, conteos |
| **Contador** | Contador externo | Reportes y exportes, **solo lectura**, sin costo en el plan |

Los roles son plantillas; el administrador puede crear roles propios a partir de permisos ([F2] si complica el MVP).

### 6.2 Tipos de permiso

1. **Por módulo:** ver o no ver el módulo.
2. **Por acción:** crear, editar, anular, aprobar, exportar.
3. **De visibilidad:** ver costos, márgenes, utilidad, existencias de otras sedes, datos de pacientes.
4. **Con autorización del supervisor:** la acción se permite si un usuario con permiso la autoriza **en el momento**, con su clave o huella (WebAuthn).

### 6.3 Acciones que exigen autorización del supervisor (configurables)

| Acción | Por defecto |
|---|---|
| Anular una venta o una línea ya agregada | Sí |
| Descuento manual mayor al X % (X configurable, por defecto 10 %) | Sí |
| Cambiar precio en la caja | Sí |
| Abrir el cajón sin venta | Sí |
| Vender bajo el costo fuera de liquidación | Sí |
| Elegir un lote distinto al FEFO | No (solo queda registrado) |
| Devolución | Sí |
| Editar base de caja | Sí |
| Anular cierre de caja | Sí (solo administrador) |

### 6.4 Seguridad de acceso

- **Sin credenciales de fábrica.** El administrador crea su clave al registrarse; las claves temporales exigen cambio en el primer ingreso.
- **Verificación en dos pasos** obligatoria para administradores ([MVP]) y opcional para otros.
- **Sesiones:** vista de sesiones activas, marcado de sesiones sospechosas (IP nueva, múltiples sesiones) y cierre remoto.
- **Bloqueo** tras intentos fallidos con desbloqueo por administrador o correo.
- **Recuperación de clave** por correo; nunca con un PIN compartido.

### 6.5 Terminales autorizadas

**Objetivo:** solo los dispositivos aprobados pueden **abrir caja y facturar**.

1. El administrador crea la terminal en *Configuración → Terminales* y le asigna sede, caja y bodega.
2. Desde el dispositivo se completa el emparejamiento:
   - **PC (Windows/Chrome/Edge):** llave de acceso WebAuthn de plataforma (Windows Hello), no sincronizable.
   - **Tablet o equipos sin llave de plataforma confiable:** código de emparejamiento de un solo uso (10 minutos) que genera un token de dispositivo revocable.
3. En cada apertura de turno, la nube envía un reto que la terminal firma; la sesión queda marcada **"Terminal autorizada · Caja 1"**.
4. Sin terminal autorizada, el usuario puede consultar según su rol, pero **no operar la caja**.
5. El administrador puede **revocar** una terminal al instante.

> **Advertencia técnica:** en iPad las llaves de acceso suelen sincronizarse con la cuenta del usuario; por eso en tablets se usa el código de emparejamiento como factor de dispositivo.
