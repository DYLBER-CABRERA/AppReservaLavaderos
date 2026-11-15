# SPEC-003 — Creación de reserva

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Creación de reserva |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente reservar vehículo, servicio, fecha y franja, con confirmación automática si hay cupo y sin superposiciones ni duplicados.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Creación de reserva: el cliente elige vehículo, servicio, fecha y franja; el sistema valida capacidad, impide superposiciones y duplicados y registra la reserva **confirmada automáticamente** cuando hay cupo.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-003-01** [HU-C04] Como cliente, quiero solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y agregando observaciones opcionales, para asegurar mi cupo en el lavadero.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-003-01 | Rendimiento | La respuesta de la creación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-08:** Las operaciones importantes (reservar, modificar, cancelar) piden confirmación explícita al usuario antes de ejecutarse y muestran mensajes claros de resultado o error.
- **BR-10:** El sistema previene reservas duplicadas o inconsistentes (misma reserva enviada dos veces, dos reservas sobre el mismo cupo).
- **BR-12:** La reserva se **confirma automáticamente** si hay cupo en toda la duración del servicio; no existe confirmación manual. El administrador puede modificarla o cancelarla después.
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## 8. Flujos principales
- **HU-C04:** el cliente selecciona vehículo, servicio, fecha y franja → el cliente confirma los datos → el sistema registra la reserva confirmada

## 9. Flujos alternativos
- **HU-C04 (alternativo):** la fecha está fuera del rango de 2 horas a 30 días → el sistema rechaza la reserva y pide una fecha válida
- **HU-C04 (alternativo 2):** el cliente envía la misma solicitud dos veces → el sistema ignora la segunda solicitud y mantiene una sola reserva
- **HU-C04 (excepción):** el cupo se ocupa por otro cliente antes de confirmar → el sistema informa que la franja ya no está disponible

## 10. Casos límite
- **HU-C04:** la fecha está fuera del rango de 2 horas a 30 días
- **HU-C04:** el cliente envía la misma solicitud dos veces
- **HU-C04:** el cupo se ocupa por otro cliente antes de confirmar

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16)
- Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22)
- Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24)
- Reserva a menos de 2 horas o a más de 30 días de anticipación (BR-14)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-003-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-003-01** [HU-C04.CA-1] Dado la solicitud es válida y hay cupo, cuando el cliente confirma la reserva, entonces la reserva queda confirmada automáticamente.
- **AC-003-02** [HU-C04.CA-2] Dado el cliente envía la misma solicitud dos veces, cuando el sistema procesa el segundo envío, entonces se crea una sola reserva (BR-10).
- **AC-003-03** [HU-C04.CA-3] Dado el cupo se ocupa antes de confirmar, cuando el cliente intenta reservar, entonces se rechaza y se ofrecen otras franjas.
- **AC-003-04** [HU-C04.CA-4] Dado la fecha está fuera de 2 horas a 30 días, cuando el cliente intenta reservar, entonces se rechaza la solicitud.
- **AC-003-05** [HU-C04.CA-5] Dado el par servicio y tipo de vehículo no tiene tarifa, cuando el cliente intenta reservar, entonces se impide la reserva.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02)

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad
- SPEC-009 Configuración del establecimiento
- SPEC-010 Catálogo de servicios
- SPEC-011 Tipos de vehículo y tarifas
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
| DEC-001 | La reserva se confirma automáticamente si hay cupo; el administrador puede modificarla o cancelarla después. | BR-12 |
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-003-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Creación de reserva. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22); Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24); Reserva a menos de 2 horas o a más de 30 días de anticipación (BR-14).
- **SUG-003-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Creación de reserva. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 009, 010, 011, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C04 | RF-003-01 | AC-003-01, AC-003-02, AC-003-03, AC-003-04, AC-003-05 | Solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y agregando observaciones opcionales |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
