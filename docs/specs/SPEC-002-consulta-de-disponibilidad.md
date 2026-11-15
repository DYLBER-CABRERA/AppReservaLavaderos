# SPEC-002 — Consulta de disponibilidad

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Consulta de disponibilidad |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Mostrar al cliente las fechas y franjas libres considerando a la vez la duración del servicio y la capacidad real del lavadero.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Consulta de disponibilidad: fechas y franjas libres, considerando duración del servicio y capacidad real; una franja de inicio es válida solo si, en cada franja que el servicio ocuparía, las reservas activas son menos que los puestos y la reserva termina a la hora de cierre o antes (BR-22); los espacios reservados se bloquean.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-002-01** [HU-C03] Como cliente, quiero consultar fechas y franjas horarias disponibles para un servicio, para elegir un horario conveniente.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-002-01 | Rendimiento | La respuesta de la consulta de disponibilidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-002-03 | Actualización | La información mostrada por la consulta de disponibilidad se actualiza como máximo cada 1 minuto | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

> La disponibilidad mostrada puede estar desactualizada; la reserva siempre se revalida al crear (RNF-02).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-C03:** el cliente selecciona un servicio → el sistema muestra las fechas y franjas con disponibilidad real

## 9. Flujos alternativos
- **HU-C03 (alternativo):** no hay disponibilidad para el servicio seleccionado → el sistema informa la falta de cupos y sugiere otras fechas
- **HU-C03 (excepción):** error al consultar disponibilidad en el backend → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-C03:** no hay disponibilidad para el servicio seleccionado
- **HU-C03:** error al consultar disponibilidad en el backend

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16)
- Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-002-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-002-01** [HU-C03.CA-1] Dado el cliente consulta disponibilidad para un servicio, cuando el sistema calcula los cupos, entonces se muestran solo los inicios donde en cada una de las ceil(duración/30) franjas ocupadas las reservas activas son menos que los puestos y la reserva termina a la hora de cierre o antes.
- **AC-002-02** [HU-C03.CA-2] Dado no hay ningún inicio con cupo en la fecha consultada, cuando el cliente consulta, entonces se informa la falta de cupos y se sugieren otras fechas.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02)

**Entre SPEC:**

- SPEC-009 Configuración del establecimiento
- SPEC-010 Catálogo de servicios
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
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-002-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Consulta de disponibilidad. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22).
- **SUG-002-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Consulta de disponibilidad. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 009, 010, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C03 | RF-002-01 | AC-002-01, AC-002-02 | Consultar fechas y franjas horarias disponibles para un servicio |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
