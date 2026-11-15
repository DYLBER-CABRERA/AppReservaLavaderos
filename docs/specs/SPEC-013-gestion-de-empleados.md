# SPEC-013 — Gestión de empleados

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Gestión de empleados |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador vincular y desactivar empleados del lavadero por su ID de Telegram (rol fijo, sin permisos granulares).

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Gestión de empleados: el administrador vincula y desactiva empleados por su ID de Telegram; el rol empleado es fijo (BR-05), sin permisos granulares.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-013-01** [HU-A09] Como administrador, quiero vincular o desactivar empleados del lavadero por su ID de Telegram (el empleado lo obtiene con /miid), para gestionar el personal autorizado.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-013-01 | Rendimiento | La respuesta de la gestión de empleados tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-05:** El empleado solo consulta la agenda y el detalle de las reservas y actualiza el estado de los servicios que atiende; no crea ni modifica reservas, no ve reportes y no modifica configuración, tarifas ni reglas. Su rol es fijo: no hay permisos granulares. Cualquier empleado activo del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance.
- **BR-06:** Toda operación verifica en el backend el usuario, su rol y el lavadero al que pertenece. La información de cada lavadero está separada de la de los demás.
- **BR-19:** Hay un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un enlace de inicio que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram, que el empleado obtiene con el comando `/miid`. Un usuario tiene un solo rol por lavadero; un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial (DEC-018).

## 8. Flujos principales
- **HU-A09:** el administrador ingresa el ID del empleado → el sistema vincula al usuario como empleado

## 9. Flujos alternativos
- **HU-A09 (alternativo):** el usuario ya es empleado → el sistema informa que ya está vinculado
- **HU-A09 (excepción):** error al vincular → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-A09:** el usuario ya es empleado
- **HU-A09:** error al vincular

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Empleado desactivado con una sesión activa en el bot

- Confirmación del equipo de los casos límite: **pendiente** (SUG-013-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-013-01** [HU-A09.CA-1] Dado el usuario es cliente del lavadero, cuando se vincula como empleado, entonces se cambia su rol y se conserva su historial.
- **AC-013-02** [HU-A09.CA-2] Dado un empleado vinculado, cuando el administrador lo desactiva, entonces pierde el acceso de inmediato.
- **AC-013-03** [HU-A09.CA-3] Dado el ID ya está vinculado como empleado, cuando el administrador intenta vincularlo, entonces se informa sin duplicar.
- **AC-013-04** [HU-A09.CA-4] Dado un usuario sin perfil, cuando ejecuta /miid, entonces el bot le muestra su ID de Telegram.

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
| DEC-007 | El empleado solo consulta agenda y detalle y actualiza estados; no ve reportes ni crea reservas presenciales (mejora opcional futura). | BR-05 |
| DEC-010 | Un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un **enlace de inicio** que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram. No hay permisos granulares: el rol empleado es fijo (BR-05). | BR-19 |
| DEC-017 | Cualquier **empleado activo** del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance. | BR-05 |
| DEC-018 | Un usuario tiene **un solo rol por lavadero**. Un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial. El empleado obtiene su ID con el comando `/miid`. | BR-19 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-013-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Gestión de empleados. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Empleado desactivado con una sesión activa en el bot.
- **SUG-013-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Gestión de empleados. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A09 | RF-013-01 | AC-013-01, AC-013-02, AC-013-03, AC-013-04 | Vincular o desactivar empleados del lavadero por su ID de Telegram (el empleado lo obtiene con /miid) |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
