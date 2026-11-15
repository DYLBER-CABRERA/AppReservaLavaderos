# SPEC-004 — Modificación y cancelación de reservas

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Modificación y cancelación de reservas |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente modificar o cancelar sus reservas con confirmación previa, liberando el espacio ocupado y notificando el cambio.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Modificación y cancelación de reservas: por el cliente (sus reservas) con confirmación previa; libera el espacio ocupado y notifica.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-004-01** [HU-C05] Como cliente, quiero modificar la fecha u hora de una reserva existente, para ajustar mi cita a un nuevo horario.
- **RF-004-02** [HU-C06] Como cliente, quiero cancelar una reserva, para liberar el cupo si no puedo asistir.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-004-01 | Rendimiento | La respuesta de la modificación y cancelación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-01:** Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.
- **BR-08:** Las operaciones importantes (reservar, modificar, cancelar) piden confirmación explícita al usuario antes de ejecutarse y muestran mensajes claros de resultado o error.
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-C05:** el cliente selecciona su reserva → el cliente elige la nueva fecha y franja → el sistema confirma el cambio
- **HU-C06:** el cliente selecciona su reserva → el cliente solicita la cancelación → el sistema confirma la cancelación

## 9. Flujos alternativos
- **HU-C05 (alternativo):** faltan menos de 2 horas para la cita original → el sistema impide la modificación
- **HU-C05 (excepción):** error de comunicación con el backend → el sistema informa el error y mantiene la reserva original
- **HU-C06 (alternativo):** faltan menos de 2 horas para la cita → el sistema impide la cancelación
- **HU-C06 (excepción):** error de comunicación con el backend → el sistema informa el error y no altera la reserva

## 10. Casos límite
- **HU-C05:** faltan menos de 2 horas para la cita original
- **HU-C05:** error de comunicación con el backend
- **HU-C06:** faltan menos de 2 horas para la cita
- **HU-C06:** error de comunicación con el backend

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16)
- La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22)
- Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-004-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-004-01** [HU-C05.CA-1] Dado la reserva está confirmada y faltan 2 horas o más, cuando el cliente modifica la fecha, entonces se actualiza la reserva y se notifica.
- **AC-004-02** [HU-C05.CA-2] Dado la reserva está en estado en atención o finalizada, cuando el cliente intenta modificar, entonces se impide la acción.
- **AC-004-03** [HU-C05.CA-3] Dado la nueva fecha no tiene cupo, cuando el cliente intenta modificar, entonces se mantiene la reserva original.
- **AC-004-04** [HU-C05.CA-4] Dado faltan menos de 2 horas para la cita original, cuando el cliente intenta modificar, entonces se rechaza la modificación; con exactamente 2 horas se permite (límite inclusivo).
- **AC-004-05** [HU-C05.CA-5] Dado la nueva fecha está fuera de la ventana de 2 horas a 30 días, cuando el cliente intenta modificar, entonces se rechaza la modificación.
- **AC-004-06** [HU-C06.CA-1] Dado la reserva está confirmada y faltan 2 horas o más, cuando el cliente cancela, entonces se libera el espacio y se notifica.
- **AC-004-07** [HU-C06.CA-2] Dado la reserva está en estado en atención o finalizada, cuando el cliente intenta cancelar, entonces se impide la acción.
- **AC-004-08** [HU-C06.CA-3] Dado faltan menos de 2 horas para la cita, cuando el cliente intenta cancelar, entonces se rechaza la cancelación; con exactamente 2 horas se permite (límite inclusivo).

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02)

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad
- SPEC-003 Creación de reserva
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
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-004-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Modificación y cancelación de reservas. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22); Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14).
- **SUG-004-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Modificación y cancelación de reservas. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 003, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C05 | RF-004-01 | AC-004-01, AC-004-02, AC-004-03, AC-004-04, AC-004-05 | Modificar la fecha u hora de una reserva existente |
| HU-C06 | RF-004-02 | AC-004-06, AC-004-07, AC-004-08 | Cancelar una reserva |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
