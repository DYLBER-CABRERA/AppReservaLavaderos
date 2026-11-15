# SPEC-009 — Configuración del establecimiento

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Configuración del establecimiento |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador configurar los datos del lavadero, sus días y horarios de atención y las reglas de reserva.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Configuración del establecimiento: datos del lavadero, horarios, días de atención y reglas de reserva configurables (por defecto: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación); el lavadero opera en una única zona horaria, definida en su configuración, que se usa para horarios, franjas y recordatorios.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-009-01** [HU-A01] Como administrador, quiero configurar los datos del establecimiento, los días y los horarios de atención, para definir la operatividad del lavadero.
- **RF-009-02** [HU-A07] Como administrador, quiero configurar las reglas de reserva y los recordatorios (anticipación, límites para modificar o cancelar y horas de aviso), para controlar la gestión de citas.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-009-01 | Rendimiento | La respuesta de la configuración del establecimiento tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-15:** Los recordatorios se envían por defecto 24 horas y 1 hora antes de la cita (configurable) y se reprograman o anulan si la reserva cambia o se cancela.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-A01:** el administrador ingresa los datos y horarios → el sistema guarda la configuración
- **HU-A07:** el administrador configura los parámetros → el sistema guarda las reglas

## 9. Flujos alternativos
- **HU-A01 (alternativo):** el horario de cierre es anterior al de apertura → el sistema rechaza la configuración
- **HU-A01 (excepción):** error al guardar la configuración → el sistema informa el error y permite reintentar
- **HU-A07 (alternativo):** el mínimo de anticipación es mayor al máximo → el sistema rechaza la configuración
- **HU-A07 (excepción):** error al guardar las reglas → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-A01:** el horario de cierre es anterior al de apertura
- **HU-A01:** error al guardar la configuración
- **HU-A07:** el mínimo de anticipación es mayor al máximo
- **HU-A07:** error al guardar las reglas

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14)
- Reducción del número de puestos con reservas ya hechas: no se cancelan, aplica a nuevas reservas y se advierte al administrador de las franjas en sobrecupo (BR-23)
- Zona horaria única del lavadero: horarios, franjas y recordatorios se interpretan en ella, sin ajustes por horario de verano

- Confirmación del equipo de los casos límite: **pendiente** (SUG-009-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-009-01** [HU-A01.CA-1] Dado el administrador configura el horario, cuando el cierre es menor o igual a la apertura, entonces se rechaza la configuración.
- **AC-009-02** [HU-A01.CA-2] Dado el administrador guarda la configuración, cuando faltan datos obligatorios, entonces se rechaza la configuración.
- **AC-009-03** [HU-A07.CA-1] Dado el administrador configura reglas, cuando el mínimo es mayor al máximo, entonces se rechaza la configuración.
- **AC-009-04** [HU-A07.CA-2] Dado el administrador configura reglas, cuando hay valores no positivos o un recordatorio posterior a la cita, entonces se rechaza la configuración.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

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
| DEC-004 | Recordatorios 24 h y 1 h antes de la cita, configurables. | BR-15 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-009-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Configuración del establecimiento. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14); Reducción del número de puestos con reservas ya hechas: no se cancelan, aplica a nuevas reservas y se advierte al administrador de las franjas en sobrecupo (BR-23); Zona horaria única del lavadero: horarios, franjas y recordatorios se interpretan en ella, sin ajustes por horario de verano.
- **SUG-009-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Configuración del establecimiento. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A01 | RF-009-01 | AC-009-01, AC-009-02 | Configurar los datos del establecimiento, los días y los horarios de atención |
| HU-A07 | RF-009-02 | AC-009-03, AC-009-04 | Configurar las reglas de reserva y los recordatorios (anticipación, límites para modificar o cancelar y horas de aviso) |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
