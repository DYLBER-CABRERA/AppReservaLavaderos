# SPEC-001 — Consulta de servicios y tarifas

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Consulta de servicios y tarifas |
| Actores | Cliente |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente consultar los servicios del lavadero con su precio y duración según el tipo de vehículo.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Consulta de servicios y tarifas: el cliente ve los servicios con su duración (que depende solo del servicio) y, al seleccionar el tipo de vehículo, el precio.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-001-01** [HU-C01] Como cliente, quiero consultar el catálogo de servicios del lavadero con su descripción, para conocer las opciones de cuidado disponibles.
- **RF-001-02** [HU-C02] Como cliente, quiero ver la duración de un servicio y su precio según el tipo de vehículo, para evaluar el costo y tiempo del servicio.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-001-01 | Rendimiento | La respuesta de la consulta de servicios y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## 8. Flujos principales
- **HU-C01:** el cliente solicita la lista de servicios → el sistema muestra el catálogo con nombres y descripciones
- **HU-C02:** el cliente selecciona un servicio → el cliente indica el tipo de vehículo → el sistema muestra la duración y el precio calculado

## 9. Flujos alternativos
- **HU-C01 (alternativo):** el lavadero no tiene servicios activos → el sistema informa que no hay servicios disponibles en este momento
- **HU-C01 (excepción):** error de conexión con el backend → el sistema informa el fallo y permite reintentar
- **HU-C02 (alternativo):** el par servicio y tipo de vehículo no tiene tarifa definida → el sistema indica que el servicio no está disponible para ese vehículo
- **HU-C02 (excepción):** error de comunicación con el backend → el sistema notifica el error y solicita reintentar

## 10. Casos límite
- **HU-C01:** el lavadero no tiene servicios activos
- **HU-C01:** error de conexión con el backend
- **HU-C02:** el par servicio y tipo de vehículo no tiene tarifa definida
- **HU-C02:** error de comunicación con el backend

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-001-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-001-01** [HU-C01.CA-1] Dado el cliente solicita el catálogo, cuando el sistema procesa la petición, entonces se despliega la lista de servicios con sus descripciones.
- **AC-001-02** [HU-C02.CA-1] Dado el cliente selecciona un servicio y tipo de vehículo con tarifa, cuando el sistema consulta la configuración, entonces se muestra la duración y el precio correspondiente.
- **AC-001-03** [HU-C02.CA-2] Dado el par servicio y tipo de vehículo no tiene tarifa, cuando el cliente intenta consultar, entonces el sistema informa que no es posible realizar la reserva.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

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
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-001-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Consulta de servicios y tarifas. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24).
- **SUG-001-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Consulta de servicios y tarifas. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 010, 011, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C01 | RF-001-01 | AC-001-01 | Consultar el catálogo de servicios del lavadero con su descripción |
| HU-C02 | RF-001-02 | AC-001-02, AC-001-03 | Ver la duración de un servicio y su precio según el tipo de vehículo |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
