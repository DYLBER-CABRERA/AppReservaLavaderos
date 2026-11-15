# SPEC-006 — Historial del cliente

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Historial del cliente |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente consultar sus reservas y los servicios realizados.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Historial del cliente: el cliente consulta sus reservas y servicios realizados; las listas largas se paginan (BR-21).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-006-01** [HU-C08] Como cliente, quiero consultar el historial de sus reservas y servicios realizados, para revisar mis servicios pasados.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-006-01 | Rendimiento | La respuesta de la consulta del historial tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-01:** Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-C08:** el cliente solicita el historial → el sistema muestra la lista paginada

## 9. Flujos alternativos
- **HU-C08 (alternativo):** el cliente no tiene reservas previas → el sistema informa que no hay historial
- **HU-C08 (excepción):** error al recuperar el historial → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-C08:** el cliente no tiene reservas previas
- **HU-C08:** error al recuperar el historial

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-006-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-006-01** [HU-C08.CA-1] Dado el cliente solicita su historial, cuando la lista es larga, entonces se muestra paginada para respetar el límite de caracteres.
- **AC-006-02** [HU-C08.CA-2] Dado el cliente solicita su historial, cuando el sistema lo consulta, entonces se muestran únicamente sus propias reservas y nunca las de otro cliente.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

- SPEC-003 Creación de reserva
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
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-006-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Historial del cliente. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21).
- **SUG-006-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Historial del cliente. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C08 | RF-006-01 | AC-006-01, AC-006-02 | Consultar el historial de sus reservas y servicios realizados |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
