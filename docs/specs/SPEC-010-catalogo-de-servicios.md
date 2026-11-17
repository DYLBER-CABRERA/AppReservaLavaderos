# SPEC-010 — Catálogo de servicios

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2 — pendiente de aprobación humana |
| Funcionalidad | Catálogo de servicios |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador crear, editar, desactivar y reactivar los servicios que ofrece el lavadero.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Catálogo de servicios: lavado básico, lavado especializado, limpieza interior, polichado u otros definidos por el establecimiento; crear (nombre, duración en minutos y descripción opcional), editar, desactivar y volver a activar. No hay eliminación de servicios (P10-06).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-010-01** [HU-A02] Como administrador, quiero gestionar el catálogo de servicios (crear, editar, desactivar), para mantener la oferta actualizada.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-010-01 | Rendimiento | La respuesta de la gestión del catálogo de servicios tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.

## 8. Flujos principales
- **HU-A02:** el administrador selecciona un servicio → el administrador realiza el cambio → el sistema guarda la actualización

## 9. Flujos alternativos
- **HU-A02 (alternativo):** el servicio tiene reservas futuras → el sistema desactiva el servicio para nuevas reservas pero mantiene las existentes
- **HU-A02 (excepción):** error al guardar el servicio → el sistema informa el error y permite reintentar
- **HU-A02 (alternativo, validación):** un dato inválido en la creación o edición (AC-010-03) → el sistema informa el motivo y repite el paso, sin guardar
- **HU-A02 (alternativo, reactivación):** el servicio está desactivado y el administrador lo activa → vuelve a ofrecerse para nuevas reservas (AC-010-05)

## 10. Casos límite
- **HU-A02:** el servicio tiene reservas futuras
- **HU-A02:** error al guardar el servicio

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Servicio o tipo de vehículo desactivado con reservas futuras: las reservas se atienden normalmente y deja de ofrecerse para nuevas (BR-03)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-010-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-010-01** [HU-A02.CA-1] Dado el servicio tiene reservas futuras, cuando se desactiva, entonces se mantiene el servicio para las reservas actuales y se oculta para nuevas.
- **AC-010-02** [HU-A02] (borrador) Dado un administrador del lavadero, cuando crea un servicio con nombre, duración en minutos y, opcionalmente, descripción, entonces el servicio queda guardado y activo en ese lavadero y se ofrece para nuevas reservas.
- **AC-010-03** [HU-A02] [DEC-021] (borrador) Dado el administrador crea o edita un servicio, cuando el nombre está vacío o supera 120 caracteres, la duración no es un entero, es menor o igual a 0 o supera 1440 minutos, o la descripción supera 1000 caracteres, entonces el sistema rechaza el dato informando el motivo, no guarda cambios y no avanza de paso (vuelve a pedir ese dato).
- **AC-010-04** [HU-A02] [P10-05] (borrador) Dado un servicio existente, cuando el administrador lo edita, entonces se reemplazan nombre, duración y descripción con los valores indicados (una descripción vacía la borra) y las reservas ya hechas no se modifican; el cambio de duración aplica solo a reservas nuevas.
- **AC-010-05** [HU-A02] [P10-04] [P10-06] (borrador) Dado un servicio del lavadero, cuando el administrador lo desactiva o lo activa, entonces el estado cambia, repetir la misma acción no produce error ni cambios adicionales (idempotente) y ambas acciones son reversibles; los servicios no se eliminan.
- **AC-010-06** [HU-A02] [BR-04] [BR-17] [P0-07] (borrador) Dado un usuario, cuando intenta listar, crear, editar, activar o desactivar servicios, entonces solo lo logra si es administrador activo del lavadero; un empleado, un cliente o un administrador de otro lavadero recibe acceso denegado o "no encontrado" y no ve ni modifica servicios ajenos.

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
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |
| DEC-021 | Decisión del estudiante (aprobación formal pendiente): la descripción de un servicio admite como máximo 1000 caracteres y la duración como máximo 1440 minutos (24 h), además del nombre de máximo 120 y la duración entera mayor que 0 (P10-03). | AC-010-03 |
| DEC-022 | Decisión del estudiante (aprobación formal pendiente): se permiten servicios con nombres repetidos dentro de un lavadero; no hay unicidad de nombre (P10-02). | AC-010-02, AC-010-04 |
| DEC-023 | Decisión del estudiante (aprobación formal pendiente): el nombre `-` es un nombre válido de servicio; solo en la descripción `-` significa "borrar" (P10-10). | AC-010-03, AC-010-04 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-010-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Catálogo de servicios. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Servicio o tipo de vehículo desactivado con reservas futuras: las reservas se atienden normalmente y deja de ofrecerse para nuevas (BR-03).
- **SUG-010-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Catálogo de servicios. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A02 | RF-010-01 | AC-010-01, AC-010-02, AC-010-03, AC-010-04, AC-010-05, AC-010-06 | Gestionar el catálogo de servicios (crear, editar, desactivar, activar) |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-16 | Añade AC-010-02..06 (crear, validación, editar, activar/desactivar, autorización y aislamiento) y alinea §3, §9 y §15 con lo implementado y probado; incorpora ActivarServicio (P10-04), sin eliminación (P10-06) y los límites y reglas de DEC-021, DEC-022 y DEC-023. AC-010-01 y RNF-010-01 sin cambios | Decisión del estudiante (DEC-021, DEC-022, DEC-023); aprobación formal pendiente |
