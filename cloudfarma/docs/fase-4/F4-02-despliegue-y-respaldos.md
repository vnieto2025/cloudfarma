# F4-02 · Despliegue, respaldos y soporte

> Bloque 7 de la fase 4. Decisiones en [ADR-046](../21-decisiones.md). Revisión de seguridad: [F4-03](F4-03-revision-de-seguridad.md).

## 1. Dónde alojarlo (decide el dueño del producto)

Para el piloto (1 a 3 droguerías) basta **un servidor Linux con 2 vCPU y 4 GB de memoria**. Precios en USD al mes consultados el 2026-12-25, sin impuestos; confírmelos antes de contratar.

| Opción | Servidor | A favor | En contra |
|---|---|---|---|
| **DigitalOcean (recomendada)** | [24](https://digitalocean.com/pricing/droplets) | Precio fijo, 80 GB de disco, panel sencillo | Sin centro de datos en Colombia: hay que medir la demora |
| AWS Lightsail | [24](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html) | Se puede crecer dentro de AWS | Panel y cuentas más complejos |
| Hetzner | Sin confirmar | Era la más barata | [Subió precios en 2026](https://www.hetzner.com/pressroom/statement-price-adjustment), con más fuerza en Estados Unidos |

Aparte: copia externa de los respaldos (Backblaze B2, [6,95 por TB](https://www.backblaze.com/cloud-storage/pricing), los primeros 10 GB gratis), dominio y correo SMTP.

Antes de contratar [POR VERIFICAR]:
- La demora desde la droguería. Meta: respuesta de la caja en menos de 300 ms. Se mide en Configuración → Diagnóstico.
- Con el asesor legal: guardar datos de salud fuera de Colombia y el contrato de tratamiento con el proveedor.

## 2. Instalar

Requisitos: Docker con Compose, puertos 80 y 443 abiertos y un dominio que ya apunte al servidor.

```bash
git clone https://github.com/vnieto2025/cloudfarma.git && cd cloudfarma
cp .env.produccion.example .env && chmod 600 .env   # complete cada variable
docker compose up -d --build --wait
curl https://SU-DOMINIO/api/salud                   # {"estado":"ok"}
```

El backend aplica las migraciones al arrancar. Caddy pide y renueva el certificado. Solo se publican los puertos 80 y 443.

**Actualizar:** `docker compose exec respaldos python respaldo.py ahora && git pull && docker compose up -d --build --wait`. Hay unos segundos sin servicio; la caja sigue vendiendo sin conexión.

**Guarde fuera del servidor** `CLAVE_CIFRADO` y `RESPALDO_CLAVE`. Sin la primera no se leen fórmulas, pacientes ni códigos 2FA. Sin la segunda no se abre ningún respaldo.

## 3. Respaldos

El servicio `respaldos` hace uno diario a las 3 a. m. con la base, las fotos y los archivos privados, en un solo archivo cifrado (AES-256-GCM). Cada domingo lo restaura en una base aparte y compara los conteos de todas las tablas y la huella de cada archivo. Si algo falla, avisa a `MONITOREO_CORREO`.

| Para | Comando (con `docker compose exec respaldos` delante) |
|---|---|
| Respaldar ahora | `python respaldo.py ahora` |
| Ver los que hay | `python respaldo.py list` |
| Probar el último | `python respaldo.py probar` |

**Copia fuera del servidor (obligatoria antes del piloto):** configure el destino con `docker compose exec respaldos rclone config` y ponga `RESPALDO_REMOTO=nombre:carpeta` en `.env`. Sin eso, si se pierde el servidor se pierden también los respaldos. Los de afuera no los borra CloudFarma: ponga el vencimiento en el proveedor.

**Restaurar:**

```bash
docker compose stop backend web
docker compose exec respaldos python respaldo.py restaurar /respaldos/ARCHIVO.cfr \
  --base cloudfarma --media /datos/media --privado /datos/privado --si
docker compose up -d --wait
```

Primero carga y compara en una base nueva; solo si cuadra la pone en servicio. La base anterior queda como `cloudfarma_antes_FECHA` y los archivos en una carpeta `antes_FECHA`: bórrelos cuando confirme que todo está bien.

Con un respaldo diario se puede perder **hasta un día** de datos. Bajar ese margen exige archivar los WAL de PostgreSQL: queda para después del piloto.

## 4. Consola de soporte

En `https://SU-DOMINIO/soporte`. Las personas se crean solo en el servidor:

```bash
docker compose exec backend python soporte.py crear --correo ana@ejemplo.com --nombre "Ana Ruiz"
docker compose exec backend python soporte.py inactivar --correo ana@ejemplo.com
```

- **Droguerías:** nombre, NIT, plan, estado y último ingreso. No muestra ventas, clientes ni fórmulas.
- **Estados:** «suspendida» deja ingresar y vender, pero detiene los procesos automáticos, incluido el reenvío de facturas pendientes. «Cancelada» cierra las sesiones e impide ingresar. Qué debe bloquear una suspensión por falta de pago lo decide el dueño del producto [POR VERIFICAR].
- **Rescate del 2FA:** soporte escribe cómo verificó a la persona y pone su propio código. El administrador recibe un enlace y lo confirma con su clave. Sin los dos pasos no cambia nada.
- **Errores y salud:** errores agrupados, cola de facturación y tiempos de respuesta.

## 5. Avisos

Cada 5 minutos se revisa y se avisa a `MONITOREO_CORREO`, a lo sumo una vez por hora y tema: facturas con más de 30 minutos sin enviarse, errores del servidor y caja por encima de 300 ms. Si se cae el servidor entero no puede avisar: ponga un monitor externo sobre `/api/salud`.
