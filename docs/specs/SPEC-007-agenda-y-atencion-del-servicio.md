# SPEC-007 — Agenda y atención del servicio

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Agenda y atención del servicio |
| Actores | Empleado |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al empleado consultar la agenda del día y el detalle de las reservas y actualizar el estado del servicio que atiende.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Agenda y atención del servicio: el empleado consulta la agenda del día (reservas confirmadas y en atención, BR-20), ve el detalle de cada reserva y actualiza el estado del servicio (confirmada → en atención → finalizada); cualquier empleado activo del lavadero puede hacerlo (BR-05).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Empleado**

## 5. Requisitos funcionales
- **RF-007-01** [HU-E01] Como empleado, quiero consultar la agenda de reservas del día, para organizar mi trabajo diario.
- **RF-007-02** [HU-E02] Como empleado, quiero ver el detalle de una reserva (cliente, vehículo, servicio y observaciones), para conocer los requerimientos del servicio.
- **RF-007-03** [HU-E03] Como empleado, quiero actualizar el estado del servicio que está atendiendo hasta finalizarlo, para mantener el registro actualizado.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-007-01 | Rendimiento | La respuesta de la consulta de la agenda y la actualización de estados tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-007-03 | Actualización | La información mostrada por la consulta de la agenda y la actualización de estados se actualiza como máximo cada 1 minuto | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-05:** El empleado solo consulta la agenda y el detalle de las reservas y actualiza el estado de los servicios que atiende; no crea ni modifica reservas, no ve reportes y no modifica configuración, tarifas ni reglas. Su rol es fijo: no hay permisos granulares. Cualquier empleado activo del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. No existe el estado "pendiente".
- **BR-20:** La agenda del empleado muestra las reservas confirmadas y en atención del día.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-E01:** el empleado solicita la agenda → el sistema muestra las reservas confirmadas y en atención
- **HU-E02:** el empleado selecciona una reserva de la agenda → el sistema muestra el detalle completo
- **HU-E03:** el empleado selecciona una reserva → el empleado cambia el estado a en atención o finalizada → el sistema actualiza el estado

## 9. Flujos alternativos
- **HU-E01 (alternativo):** no hay reservas para el día → el sistema informa que no hay actividad
- **HU-E01 (excepción):** error al consultar la base de datos → el sistema informa el error y permite reintentar
- **HU-E02 (alternativo):** la reserva fue cancelada → el sistema informa que la reserva ya no está activa
- **HU-E02 (excepción):** error al obtener el detalle → el sistema informa el error y permite reintentar
- **HU-E03 (alternativo):** el empleado intenta una transición no permitida → el sistema rechaza el cambio
- **HU-E03 (excepción):** error al actualizar el estado en el backend → el sistema informa el error y no modifica el estado

## 10. Casos límite
- **HU-E01:** no hay reservas para el día
- **HU-E01:** error al consultar la base de datos
- **HU-E02:** la reserva fue cancelada
- **HU-E02:** error al obtener el detalle
- **HU-E03:** el empleado intenta una transición no permitida
- **HU-E03:** error al actualizar el estado en el backend

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Intento de saltar o retroceder una transición de estado no permitida (BR-13)
- Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21)
- Empleado desactivado con una sesión activa en el bot

- Confirmación del equipo de los casos límite: **pendiente** (SUG-007-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-007-01** [HU-E01.CA-1] Dado el empleado solicita la agenda, cuando existen reservas confirmadas o en atención, entonces se muestran listadas y paginadas.
- **AC-007-02** [HU-E02.CA-1] Dado el empleado selecciona una reserva, cuando se consulta el detalle, entonces se visualizan los datos del cliente, vehículo y servicio.
- **AC-007-03** [HU-E03.CA-1] Dado la reserva está confirmada, cuando el empleado cambia a en atención, entonces se registra la fecha y el responsable.
- **AC-007-04** [HU-E03.CA-2] Dado la reserva está en atención, cuando el empleado cambia a finalizada, entonces se registra la fecha y el responsable.
- **AC-007-05** [HU-E03.CA-3] Dado el empleado intenta cambiar de confirmada a finalizada, cuando se solicita la acción, entonces el sistema rechaza el cambio.
- **AC-007-06** [HU-E03.CA-4] Dado un empleado desactivado o de otro lavadero, cuando intenta cambiar un estado, entonces el backend deniega el acceso.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

- SPEC-003 Creación de reserva
- SPEC-013 Gestión de empleados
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
| DEC-007 | El empleado solo consulta agenda y detalle y actualiza estados; no ve reportes ni crea reservas presenciales (mejora opcional futura). | BR-05 |
| DEC-012 | La agenda del empleado muestra las reservas **confirmadas y en atención** del día. | BR-20 |
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |
| DEC-017 | Cualquier **empleado activo** del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance. | BR-05 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-007-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Agenda y atención del servicio. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Intento de saltar o retroceder una transición de estado no permitida (BR-13); Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21); Empleado desactivado con una sesión activa en el bot.
- **SUG-007-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Agenda y atención del servicio. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 013, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-E01 | RF-007-01 | AC-007-01 | Consultar la agenda de reservas del día |
| HU-E02 | RF-007-02 | AC-007-02 | Ver el detalle de una reserva (cliente, vehículo, servicio y observaciones) |
| HU-E03 | RF-007-03 | AC-007-03, AC-007-04, AC-007-05, AC-007-06 | Actualizar el estado del servicio que está atendiendo hasta finalizarlo |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
