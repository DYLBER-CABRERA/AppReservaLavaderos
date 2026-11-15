# SPEC-005 — Notificaciones

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Notificaciones |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Avisar al cliente por Telegram de la confirmación, los recordatorios y los cambios o cancelaciones de su reserva.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Notificaciones: por Telegram: confirmación, recordatorios (por defecto 24 horas y 1 hora antes de la cita, configurables), avisos de cambio y de cancelación.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-005-01** [HU-C07] Como cliente, quiero recibir por Telegram la confirmación, los recordatorios y los avisos de cambio o cancelación de la reserva, para estar informado sobre el estado de mi cita.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-005-03 | Latencia | El mensaje se entrega como máximo 1 minuto después del evento o de la hora programada | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-15:** Los recordatorios se envían por defecto 24 horas y 1 hora antes de la cita (configurable) y se reprograman o anulan si la reserva cambia o se cancela.

## 8. Flujos principales
- **HU-C07:** el sistema envía una notificación por Telegram → el cliente recibe el mensaje

## 9. Flujos alternativos
- **HU-C07 (alternativo):** el cliente ha bloqueado el bot → el sistema registra el fallo de envío
- **HU-C07 (excepción):** error en la API de Telegram → el sistema reintenta el envío más tarde

## 10. Casos límite
- **HU-C07:** el cliente ha bloqueado el bot
- **HU-C07:** error en la API de Telegram

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Bot bloqueado por el cliente: la notificación no se puede entregar
- Reinicio del servicio con recordatorios pendientes de enviar (BR-15)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-005-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-005-01** [HU-C07.CA-1] Dado el cliente crea una reserva, cuando se confirma la reserva, entonces el cliente recibe un aviso de confirmación.
- **AC-005-02** [HU-C07.CA-2] Dado la reserva está confirmada, cuando faltan 24 horas o 1 hora para la cita, entonces el cliente recibe un recordatorio.
- **AC-005-03** [HU-C07.CA-3] Dado la reserva es modificada o cancelada, cuando se ejecuta el cambio, entonces el cliente recibe un aviso de cambio o cancelación.
- **AC-005-04** [HU-C07.CA-4] Dado la reserva se modifica o se cancela, cuando existen recordatorios pendientes, entonces se reprograman (modificación) o se anulan (cancelación).

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Telegram Bot API (interfaz principal del bot)
- Planificador de tareas para programar y reprogramar los recordatorios (BR-15)

**Entre SPEC:**

- SPEC-003 Creación de reserva
- SPEC-004 Modificación y cancelación de reservas
- SPEC-008 Gestión de reservas por el negocio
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
| DEC-004 | Recordatorios 24 h y 1 h antes de la cita, configurables. | BR-15 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-005-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Notificaciones. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Bot bloqueado por el cliente: la notificación no se puede entregar; Reinicio del servicio con recordatorios pendientes de enviar (BR-15).
- **SUG-005-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Notificaciones. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Telegram Bot API (interfaz principal del bot); Planificador de tareas para programar y reprogramar los recordatorios (BR-15); depende de las SPEC 003, 004, 008, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C07 | RF-005-01 | AC-005-01, AC-005-02, AC-005-03, AC-005-04 | Recibir por Telegram la confirmación, los recordatorios y los avisos de cambio o cancelación de la reserva |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
