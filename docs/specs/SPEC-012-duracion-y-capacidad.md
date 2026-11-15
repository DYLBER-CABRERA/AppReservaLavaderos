# SPEC-012 — Duración y capacidad

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Duración y capacidad |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador definir la duración de cada servicio y el número de puestos del lavadero (único, igual en todas las franjas).

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Duración y capacidad: tiempo estimado por servicio y número de puestos del lavadero (un único número, igual en todas las franjas, BR-23). La franja base es de 30 minutos y un servicio ocupa `ceil(duración/30)` franjas consecutivas.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-012-01** [HU-A05] Como administrador, quiero definir la duración estimada de cada servicio, para gestionar la capacidad de atención.
- **RF-012-02** [HU-A06] Como administrador, quiero configurar el número de puestos del lavadero, para ajustar la capacidad operativa.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-012-01 | Rendimiento | La respuesta de la configuración de duración y capacidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-23:** La capacidad es un único número de puestos por lavadero, igual en todas las franjas. Reducirla no cancela reservas existentes: aplica a las nuevas reservas y se advierte al administrador de las franjas que quedan en sobrecupo.

## 8. Flujos principales
- **HU-A05:** el administrador ingresa la duración → el sistema guarda el valor
- **HU-A06:** el administrador ingresa el número de puestos → el sistema actualiza la capacidad

## 9. Flujos alternativos
- **HU-A05 (alternativo):** la duración no es múltiplo de 30 → el sistema guarda los minutos indicados y la reserva ocupa ceil(duración/30) franjas
- **HU-A05 (excepción):** error al guardar la duración → el sistema informa el error y permite reintentar
- **HU-A06 (alternativo):** la capacidad es reducida con reservas existentes → el sistema advierte sobre el sobrecupo
- **HU-A06 (excepción):** error al guardar la capacidad → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-A05:** la duración no es múltiplo de 30
- **HU-A05:** error al guardar la duración
- **HU-A06:** la capacidad es reducida con reservas existentes
- **HU-A06:** error al guardar la capacidad

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Reducción del número de puestos con reservas ya hechas: no se cancelan, aplica a nuevas reservas y se advierte al administrador de las franjas en sobrecupo (BR-23)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-012-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-012-01** [HU-A05.CA-1] Dado el administrador define la duración, cuando es un entero positivo, entonces se guarda y se usa para el cálculo de franjas.
- **AC-012-02** [HU-A05.CA-2] Dado el administrador ingresa una duración cero o negativa, cuando guarda, entonces se rechaza el valor.
- **AC-012-03** [HU-A06.CA-1] Dado el administrador reduce la capacidad, cuando existen reservas futuras, entonces se advierte de las franjas en sobrecupo sin cancelar reservas.
- **AC-012-04** [HU-A06.CA-2] Dado el administrador ingresa una capacidad cero, negativa o no entera, cuando guarda, entonces se rechaza y se pide un valor positivo.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

- SPEC-009 Configuración del establecimiento
- SPEC-010 Catálogo de servicios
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
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-015 | La capacidad es **un único número de puestos por lavadero**, igual en todas las franjas. Reducirla **no cancela** reservas existentes: aplica a nuevas reservas y el administrador recibe una advertencia con las franjas que quedan en sobrecupo. | BR-23 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-012-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Duración y capacidad. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Reducción del número de puestos con reservas ya hechas: no se cancelan, aplica a nuevas reservas y se advierte al administrador de las franjas en sobrecupo (BR-23).
- **SUG-012-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Duración y capacidad. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 009, 010, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A05 | RF-012-01 | AC-012-01, AC-012-02 | Definir la duración estimada de cada servicio |
| HU-A06 | RF-012-02 | AC-012-03, AC-012-04 | Configurar el número de puestos del lavadero |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
