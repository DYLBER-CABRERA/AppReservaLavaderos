# SPEC-014 — Reportes

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Reportes |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Mostrar al administrador reportes de reservas por periodo, servicios más solicitados, ocupación y cancelaciones.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-014-01** [HU-A10] Como administrador, quiero consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones, para tomar decisiones basadas en datos.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-014-01 | Rendimiento | La respuesta de la generación de reportes tarda como máximo 5 segundos bajo la carga de referencia RNF-05 | **5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-014-02 | Disponibilidad | El servicio que soporta la generación de reportes debe estar disponible al menos el 99% del tiempo (ventana mensual) | **99 %** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-014-03 | Actualización | La información mostrada por la generación de reportes se actualiza como máximo cada 60 minutos | **60 minutos** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04 y RNF-05 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-A10:** el administrador selecciona el tipo de reporte y periodo → el sistema genera y muestra el reporte

## 9. Flujos alternativos
- **HU-A10 (alternativo):** el periodo es inválido → el sistema solicita un rango de fechas correcto
- **HU-A10 (excepción):** error al generar el reporte → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-A10:** el periodo es inválido
- **HU-A10:** error al generar el reporte

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-014-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-014-01** [HU-A10.CA-1] Dado el administrador solicita un reporte, cuando la lista es larga, entonces se muestra paginada para respetar el límite de caracteres.
- **AC-014-02** [HU-A10.CA-2] Dado el administrador indica un periodo cuyo fin es anterior al inicio, cuando solicita el reporte, entonces se pide corregir las fechas.
- **AC-014-03** [HU-A10.CA-3] Dado el administrador solicita un reporte, cuando se genera, entonces incluye reservas por periodo, servicios más solicitados, ocupación y cancelaciones.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

- SPEC-003 Creación de reserva
- SPEC-004 Modificación y cancelación de reservas
- SPEC-008 Gestión de reservas por el negocio
- SPEC-012 Duración y capacidad
- SPEC-015 Identificación y acceso por Telegram

> **Pendiente:** dependencias técnicas concretas (lenguaje, framework, base de datos, despliegue): corresponden a la etapa de arquitectura, no definida en este documento.

## 13. Restricciones
- No hay restricciones adicionales documentadas en el documento de alcance. Las restricciones técnicas (plataforma, APIs, base de datos, despliegue) se definen en la etapa de arquitectura (guía §2.10) y se agregan aquí cuando existan.

## 14. Fuera de alcance
- Pagos en línea, pasarelas de pago y cualquier manejo de dinero (solo se **muestran** tarifas).
- Facturación electrónica y contabilidad.
- Control de inventario de insumos y nómina del lavadero.
- Recogida o entrega del vehículo a domicilio.
- Integración obligatoria con otros aplicativos (cualquier integración es complementaria y no condiciona el funcionamiento básico).
- Aplicación móvil nativa o web independiente de Telegram.
- Definiciones tecnológicas (lenguaje, framework, base de datos, arquitectura) en este documento.

## 15. Preguntas abiertas
_El documento de contexto no tiene preguntas abiertas (OPEN-Q)._

**Decisiones tomadas que aplican a esta SPEC:**

| ID | Decisión | Se refleja en |
|----|----------|---------------|
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-014-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Reportes. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21).
- **SUG-014-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Reportes. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 004, 008, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A10 | RF-014-01 | AC-014-01, AC-014-02, AC-014-03 | Consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
