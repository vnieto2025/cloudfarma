> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 1. Visión del producto

### 1.1 El problema

Las droguerías colombianas, sobre todo las independientes y las cadenas pequeñas, trabajan con:

- **Sistemas de escritorio viejos** (instalados en un PC, interfaz de hace 10–15 años, sin acceso remoto).
- **Sistemas genéricos en la nube** que facturan bien pero **no entienden de farmacia**: no manejan lotes con ubicación, no avisan bien los vencimientos, no resuelven la venta por unidades, no ayudan con controlados, temperatura ni SISMED.
- **Pérdidas silenciosas**: productos que se vencen en el estante, faltantes de caja, ventas perdidas por productos agotados, descuentos sin control.

### 1.2 La propuesta

**CloudFarma es el sistema de la droguería colombiana: vende rápido, controla cada lote hasta el estante y ayuda a cumplir la norma, desde cualquier dispositivo.**

Tres pilares:

1. **Caja rápida y completa.** Escanear, cobrar y entregar el comprobante en segundos, con la información farmacéutica a la vista (lote, vencimiento, ubicación, fórmula).
2. **Inventario farmacéutico real.** Lotes, vencimientos, ubicaciones en estantes, venta FEFO, unidades mínimas y cajas abiertas, liquidación automática de lo que está por vencer.
3. **Control y cumplimiento.** Alertas inteligentes para el dueño, auditoría completa, controlados, temperatura, SISMED y facturación electrónica.

### 1.3 Público objetivo

| Segmento | Descripción | Prioridad |
|---|---|---|
| Droguería independiente de barrio | 1 sede, 1–2 cajas, dueño presente | Alta (MVP) |
| Droguería establecida | 1–2 sedes, regente, varios empleados | Alta (MVP) |
| Cadena pequeña | 3–15 sedes, dueño que supervisa a distancia | Media (MVP con multisede básico) |
| Droguería con venta institucional | Vende a clínicas, IPS, empresas | Baja ([F3]) |
| Depósitos de drogas / distribuidores | Venta mayorista | Fuera de alcance por ahora |

### 1.4 Modelo

- **SaaS multiempresa**, cobro **por sede**, mínimo 2 usuarios (caja y administrador).
- **100 % navegador y nube en el MVP.** Sin programas instalados en el PC.
- **Núcleo compartido con RestaurantERP**: caja, catálogo con vistas, inventario, impresión, facturación, usuarios, promociones y auditoría son componentes comunes; cada producto agrega su capa sectorial.

### 1.5 Principios de producto

1. **Lo legal va en todos los planes.** Controlados, venta con fórmula, temperatura y SISMED no se venden como "extra" (si la norma los exige a toda droguería). Los planes superiores se venden por eficiencia y control.
2. **La caja nunca se frena.** Un problema con un producto no bloquea el resto de la venta; lo pendiente se resuelve al cobrar.
3. **El sistema sugiere, la persona decide** en todo lo farmacéutico (equivalencias, lotes, cambios). CloudFarma **no recomienda dosis** ni calcula equivalencias de concentración.
4. **El dueño se entera sin buscar.** Alertas que comparan con lo normal y avisan qué revisar.
5. **Nada se borra.** Todo error se corrige con un documento que deja rastro.
6. **Datos sensibles protegidos.** Salud de pacientes, fórmulas y datos personales con acceso restringido y autorización expresa.
