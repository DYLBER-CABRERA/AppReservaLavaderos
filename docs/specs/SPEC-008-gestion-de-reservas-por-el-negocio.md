# SPEC-008 — Gestión de reservas por el negocio

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Gestión de reservas por el negocio |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador modificar y cancelar reservas confirmadas del lavadero (la confirmación es automática), eligiendo al modificar cualquier fecha futura dentro del horario y con cupo.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Gestión de reservas por el negocio: modificación y cancelación de reservas confirmadas por el administrador, sin el límite de 2 h, con cupo si modifica, notificación al cliente y registro del responsable (BR-18); al modificar puede elegir cualquier fecha futura dentro del horario y con cupo; la confirmación es automática.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-008-01** [HU-A08] Como administrador, quiero modificar o cancelar reservas de la agenda del lavadero, para gestionar imprevistos.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-008-01 | Rendimiento | La respuesta de la gestión de reservas por el negocio tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. No existe el estado "pendiente".
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-18:** El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos). Modificar exige cupo (BR-16); siempre se notifica al cliente y se registra el responsable (BR-07). No puede modificar ni cancelar reservas en atención, finalizadas o canceladas (BR-13). Al modificar puede elegir cualquier fecha **futura** dentro del horario de atención y con cupo, sin el límite de 2 h ni el de 30 días (DEC-019).
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-A08:** el administrador selecciona una reserva → el administrador modifica o cancela → el sistema actualiza y notifica al cliente

## 9. Flujos alternativos
- **HU-A08 (alternativo):** la reserva está en atención o finalizada → el sistema impide la modificación o cancelación
- **HU-A08 (excepción):** error al procesar la reserva → el sistema informa el error y no altera la reserva

## 10. Casos límite
- **HU-A08:** la reserva está en atención o finalizada
- **HU-A08:** error al procesar la reserva

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16)
- La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22)
- Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-008-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-008-01** [HU-A08.CA-1] Dado la reserva está confirmada, cuando el administrador cancela, entonces se libera el cupo, se notifica al cliente y se registra el responsable.
- **AC-008-02** [HU-A08.CA-2] Dado la reserva está confirmada, cuando el administrador modifica, entonces se actualiza la reserva, se notifica y se registra el responsable.
- **AC-008-03** [HU-A08.CA-3] Dado la reserva está en atención, cuando el administrador intenta modificar, entonces se impide la acción.
- **AC-008-04** [HU-A08.CA-4] Dado la nueva franja no tiene cupo, cuando el administrador modifica, entonces se mantiene la reserva original.
- **AC-008-05** [HU-A08.CA-5] Dado la reserva está finalizada o cancelada, cuando el administrador intenta modificarla o cancelarla, entonces se impide la acción.
- **AC-008-06** [HU-A08.CA-6] Dado la nueva fecha ya pasó, cuando el administrador modifica, entonces se rechaza la modificación.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02)

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad
- SPEC-003 Creación de reserva
- SPEC-004 Modificación y cancelación de reservas
- SPEC-009 Configuración del establecimiento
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
| DEC-002 | Estados: confirmada, en atención, finalizada, cancelada; sin "pendiente". | BR-13 |
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-009 | El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos); modificar exige cupo (BR-16); siempre notifica al cliente y registra el responsable (BR-07). No puede tocar reservas en atención, finalizadas o canceladas (BR-13). | BR-18 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-019 | Al modificar, el administrador puede elegir cualquier fecha **futura** dentro del horario y con cupo (sin el límite de 2 h ni el de 30 días). | BR-18 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-008-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Gestión de reservas por el negocio. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22); Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14).
- **SUG-008-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Gestión de reservas por el negocio. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 003, 004, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A08 | RF-008-01 | AC-008-01, AC-008-02, AC-008-03, AC-008-04, AC-008-05, AC-008-06 | Modificar o cancelar reservas de la agenda del lavadero |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
