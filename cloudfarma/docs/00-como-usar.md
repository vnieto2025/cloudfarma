> Parte de la documentación de CloudFarma. Índice: [docs/00-indice.md](00-indice.md). Reglas de trabajo: [CLAUDE.md](../CLAUDE.md).

# 0. Cómo usar este documento

Este documento es la **fuente de verdad** para diseñar y construir CloudFarma. Está pensado para dos lectores:

- **Personas** del equipo (producto, desarrollo, soporte).
- **Claude u otros asistentes de código**, que deben leerlo antes de escribir cualquier línea de código.

### 0.1 Convenciones

| Marca | Significado |
|---|---|
| **[MVP]** | Entra en la primera versión vendible |
| **[F2]** | Fase 2, después de validar con pilotos |
| **[F3]** | Fase 3 o posterior |
| **[POR VERIFICAR]** | Supuesto normativo o técnico que debe confirmarse con la fuente oficial antes de construir |
| **[DECISIÓN PENDIENTE]** | Hay opciones evaluadas pero el responsable no ha decidido |
| **RG-xx** | Regla global del sistema (sección 5) |
| **RN-MOD-xx** | Regla de negocio de un módulo |

### 0.2 Reglas para quien desarrolla (incluido Claude)

1. **No inventar normativa.** Todo lo marcado [POR VERIFICAR] se implementa detrás de una configuración o se deja pendiente; nunca se "rellena" con suposiciones.
2. **Respetar las reglas globales (sección 5)** por encima de cualquier conveniencia técnica. En especial: nada se borra, el inventario vive en unidades mínimas y todo dinero es entero en pesos.
3. **La interfaz se construye como en los bocetos** (sección 7 a 11). Colores, tipografía, distribución y textos están especificados; no se rediseña sin una decisión registrada.
4. **Cada decisión técnica relevante se registra** como ADR en la sección 21.
5. **Idioma:** interfaz, mensajes y documentación en **español de Colombia**. Código (nombres de variables, tablas, endpoints) en **español sin tildes** o inglés, pero uno solo y consistente (ver 15.2).
